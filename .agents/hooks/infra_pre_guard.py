#!/usr/bin/env python3
"""PreToolUse safety guard hook for Terraform, Crossplane/kubectl, rm -rf, and secret commits."""

import json
import re
import subprocess
import sys

CROSSPLANE_KINDS = (
    r"(?:"
    r"claim(?:s)?|xrd(?:s)?|xr(?:s)?|composite(?:s)?|"
    r"composition(?:s)?|environmentconfig(?:s)?|"
    r"providerconfig(?:s)?|provider(?:s)?|managed(?:s)?|"
    r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:crossplane\.io|upbound\.io)"
    r")"
)

INFRA_NAMESPACES = (
    r"(?:crossplane-system|upbound-system|infra|infrastructure|platform|prod|production)"
)


def allow():
    print(json.dumps({"decision": "allow"}))
    sys.exit(0)


def deny(reason: str):
    print(json.dumps({"decision": "deny", "reason": reason}))
    sys.exit(0)


def ask(reason: str):
    print(json.dumps({"decision": "ask", "reason": reason}))
    sys.exit(0)


def has_recursive_force_rm(cmd: str) -> bool:
    """Detect rm with both recursive and force flags targeting infrastructure directories."""
    for m in re.finditer(r"(?:^|[;&|]\s*|\$\()\s*(?:sudo\s+)?rm\b([^\n;&|)]*)", cmd):
        flags_and_args = m.group(1)
        tokens = flags_and_args.split()
        has_r = "--recursive" in tokens
        has_f = "--force" in tokens
        for tok in tokens:
            if tok.startswith("-") and not tok.startswith("--"):
                if "r" in tok or "R" in tok:
                    has_r = True
                if "f" in tok:
                    has_f = True
        if has_r and has_f:
            infra_dirs = (
                r"(?:^|[\s/\"'])"
                r"(?:\.terraform|terraform|infra|infrastructure|k8s|kubernetes|helm|packer|ansible|tfstate|crossplane)"
                r"(?:$|[\s/\"'])"
            )
            if re.search(infra_dirs, flags_and_args, re.IGNORECASE):
                return True
    return False


def commits_secrets(cmd: str, cwd: str | None = None) -> tuple[bool, str]:
    """Detect git add/commit commands referencing secret files or staged secret content."""
    if not re.search(r"\bgit\s+(commit|add)\b", cmd):
        return False, ""

    secret_file_re = re.compile(
        r"(^|[\s/\"'])(\.env(\.[A-Za-z0-9_-]+)?|id_rsa|id_ed25519|id_ecdsa|credentials\.json|service[-_]?account.*\.json|secrets?\.[A-Za-z0-9]+|[^/\s\"']+\.(pem|key|p12|pfx|jks|keystore))($|[\s/\"'])",
        re.IGNORECASE,
    )
    if secret_file_re.search(cmd):
        return True, "Command references a secret or credential file (.env, private key, or key material)."

    if re.search(r"\bgit\s+commit\b", cmd):
        try:
            staged_files = subprocess.check_output(
                ["git", "diff", "--cached", "--name-only"],
                text=True,
                stderr=subprocess.DEVNULL,
                cwd=cwd,
            )
            for fname in staged_files.splitlines():
                if secret_file_re.search(fname):
                    return True, f"Staged file '{fname}' matches a secret/credential pattern."

            staged_diff = subprocess.check_output(
                ["git", "diff", "--cached", "-U0"],
                text=True,
                stderr=subprocess.DEVNULL,
                cwd=cwd,
            )
            secret_content_patterns = [
                r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----",
                r"\b(AKIA|ASIA)[0-9A-Z]{16}\b",
                r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b",
                r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b",
                r"(?i)\b(api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|password)\s*[:=]\s*['\"][^'\"]{8,}['\"]",
            ]
            for line in staged_diff.splitlines():
                if line.startswith("+") and not line.startswith("+++"):
                    for pat in secret_content_patterns:
                        if re.search(pat, line[1:]):
                            return True, "Staged diff appears to contain a private key, token, or credential."
        except Exception:
            pass

    return False, ""


def check_crossplane_guardrails(cmd: str) -> tuple[str, str]:
    """Return ('deny'|'ask'|'allow', reason) for kubectl/Crossplane commands."""
    if not re.search(r"(?:^|[;&|]\s*|\$\()\s*kubectl\b", cmd):
        return "allow", ""

    # 1. Block removing finalizers or zero-grace-period force deletion on Crossplane/infra resources
    finalizer_patterns = [
        r"metadata\.finalizers",
        r"\"finalizers\"\s*:\s*(?:null|\[\s*\])",
        r"'finalizers'\s*:\s*(?:None|\[\s*\])",
        r"finalizers\s*=\s*null",
    ]
    if any(re.search(p, cmd) for p in finalizer_patterns):
        return (
            "deny",
            "Blocked removing or modifying finalizers via kubectl. Clearing finalizers can orphan external cloud resources and break Crossplane reconciliation.",
        )

    has_force = bool(re.search(r"\B--force\b", cmd))
    has_zero_grace = bool(re.search(r"\B--grace-period(?:=|\s+)0\b", cmd))
    if has_force and has_zero_grace and re.search(CROSSPLANE_KINDS, cmd, re.IGNORECASE):
        return (
            "deny",
            "Blocked '--force --grace-period=0' on Crossplane resources. Force deletion can leave orphaned external cloud resources behind.",
        )

    # 2. Block dangerous kubectl delete commands on Crossplane resources, bulk selectors, or infra namespaces
    if re.search(r"\bkubectl\s+delete\b", cmd):
        is_dev_ns = bool(
            re.search(
                r"(?:^|\s)(?:-n\s+|--namespace(?:=|\s+))(?:dev|development|test|staging)(?:\s|$)",
                cmd,
                re.IGNORECASE,
            )
        )
        is_platform_xp_kind = bool(
            re.search(
                r"\b(?:xrd(?:s)?|composition(?:s)?|environmentconfig(?:s)?|providerconfig(?:s)?|provider(?:s)?)\b",
                cmd,
                re.IGNORECASE,
            )
        )
        is_ephemeral_xp_kind = bool(
            re.search(r"\b(?:claim(?:s)?|xr(?:s)?|composite(?:s)?)\b", cmd, re.IGNORECASE)
        )

        if is_platform_xp_kind:
            return (
                "deny",
                "Blocked 'kubectl delete' on platform Crossplane resources (XRDs, Compositions, EnvironmentConfigs, ProviderConfigs, or Providers).",
            )
        if re.search(r"(?:\B--all\b|\B-l\b|\B--selector\b)", cmd):
            return (
                "deny",
                "Blocked bulk 'kubectl delete' using '--all' or label selectors. Delete specific named resources manually after review.",
            )
        if re.search(rf"(?:^|\s)(?:-n\s+|--namespace(?:=|\s+)){INFRA_NAMESPACES}(?:\s|$)", cmd, re.IGNORECASE) or re.search(
            rf"\bkubectl\s+delete\s+(?:ns|namespace)\s+{INFRA_NAMESPACES}\b", cmd, re.IGNORECASE
        ):
            return (
                "deny",
                "Blocked 'kubectl delete' targeting a Crossplane or infrastructure namespace.",
            )
        if is_ephemeral_xp_kind:
            if is_dev_ns:
                return (
                    "ask",
                    "Confirm: 'kubectl delete' on a Crossplane Claim/XR in a dev/test namespace will cascade-delete its backing cloud resources. Proceed only for intentional cost-saving teardown.",
                )
            return (
                "deny",
                "Blocked 'kubectl delete' on Crossplane Claim/XR outside an explicit dev/test namespace (pass '-n dev' for dev teardown).",
            )
        if re.search(rf"\b{CROSSPLANE_KINDS}\b", cmd, re.IGNORECASE):
            return (
                "deny",
                "Blocked 'kubectl delete' on Crossplane resources. Deleting them can cascade-delete live cloud infrastructure.",
            )

    # 3. Warn / ask before kubectl apply or kubectl replace (unless explicitly a dry-run)
    if re.search(r"\bkubectl\s+(?:apply|replace)\b", cmd):
        is_dry_run = bool(re.search(r"\B--dry-run(?:=(?:client|server))?\b", cmd))
        if not is_dry_run:
            return (
                "ask",
                "Warning: 'kubectl apply/replace' is running without '--dry-run'. "
                "Verify first with 'kubectl apply --dry-run=server -o yaml' and review the manifest diff.",
            )

    return "allow", ""


def main():
    raw = sys.stdin.read()
    try:
        data = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        allow()

    tool_call = data.get("toolCall") or data.get("tool_call") or {}
    args = tool_call.get("args") or data.get("args") or data.get("tool_input") or {}
    cmd = args.get("CommandLine") or args.get("command") or ""
    cwd = data.get("cwd") or None

    if not cmd:
        allow()

    # 1. Terraform destroy: allow with confirmation for dev/test, hard-block for prod
    is_destroy = bool(
        re.search(r"\bterraform\s+destroy\b", cmd)
        or re.search(r"\bterraform\s+apply\b[^\n]*\B-destroy\b", cmd)
    )
    if is_destroy:
        # Detect whether a dev/test workspace or var-file is explicitly named
        is_dev = bool(re.search(
            r"(?:-var-file\s*=?\s*['\"]?(?:dev|development|test|staging)[^'\"\s]*['\"]?"
            r"|workspace\s+select\s+(?:dev|development|test|staging)"
            r"|\benv(?:ironment)?\s*=\s*(?:dev|development|test|staging)"
            r"|TF_WORKSPACE\s*=\s*(?:dev|development|test|staging))",
            cmd, re.IGNORECASE,
        ))
        is_prod = bool(re.search(
            r"(?:-var-file\s*=?\s*['\"]?(?:prod|production|live)[^'\"\s]*['\"]?"
            r"|workspace\s+select\s+(?:prod|production|live)"
            r"|\benv(?:ironment)?\s*=\s*(?:prod|production|live)"
            r"|TF_WORKSPACE\s*=\s*(?:prod|production|live))",
            cmd, re.IGNORECASE,
        ))
        if is_prod:
            deny(
                "Blocked 'terraform destroy' targeting a production environment. "
                "Production teardown requires manual review outside automated agent runs."
            )
        elif is_dev:
            ask(
                "Confirm: 'terraform destroy' will permanently delete the dev/test infrastructure. "
                "Proceed only if you intend to tear down this environment for cost savings."
            )
        else:
            # Ambiguous workspace — ask for confirmation either way
            ask(
                "Warning: 'terraform destroy' will permanently delete infrastructure. "
                "If this targets a dev/test environment (cost-saving teardown), confirm to proceed. "
                "If this targets production, cancel immediately."
            )

    # 2. Block rm -rf on infrastructure directories
    if has_recursive_force_rm(cmd):
        deny("Blocked recursive forced deletion on an infrastructure directory. Remove targeted resources explicitly after verification.")

    # 3. Block committing secrets
    leaking, leak_reason = commits_secrets(cmd, cwd=cwd)
    if leaking:
        deny(f"Blocked potential secret commit: {leak_reason} Move secrets to a secret manager or .gitignore first.")

    # 4. Crossplane / kubectl safety checks
    xp_decision, xp_reason = check_crossplane_guardrails(cmd)
    if xp_decision == "deny":
        deny(xp_reason)
    if xp_decision == "ask":
        ask(xp_reason)

    # 5. Warn / require confirmation on terraform apply without a saved plan file
    if re.search(r"(?:^|[;&|]\s*)terraform\s+apply\b", cmd):
        has_saved_plan = bool(re.search(r"\b[A-Za-z0-9_./-]+\.(?:tfplan|plan)\b|\btfplan\b", cmd))
        if not has_saved_plan:
            ask(
                "Warning: 'terraform apply' is running without a saved plan file. "
                "Generate one first with 'terraform plan -out=tfplan' and review the diff before applying."
            )

    allow()


if __name__ == "__main__":
    main()
