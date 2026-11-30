#!/usr/bin/env python3
"""PostToolUse informational hook for Terraform (.tf) and Crossplane/infra (.yaml/.yml) edits."""

import json
import os
import re
import sys

CROSSPLANE_PATH_RE = re.compile(
    r"(?:^|[/\\])(?:crossplane|claims|xrs|xrds|compositions|providers)(?:[/\\]|$)",
    re.IGNORECASE,
)

COMPOSITION_OR_XR_PATH_RE = re.compile(
    r"(?:composition|xrd|claim|\bxr\b)",
    re.IGNORECASE,
)

CROSSPLANE_CONTENT_RE = re.compile(
    r"(?:apiextensions\.crossplane\.io|pkg\.crossplane\.io|crossplane\.io|upbound\.io|"
    r"^\s*kind:\s*(?:Composition|CompositeResourceDefinition|ProviderConfig|EnvironmentConfig)\b)",
    re.IGNORECASE | re.MULTILINE,
)

COMPOSITION_OR_XR_CONTENT_RE = re.compile(
    r"(?:^\s*kind:\s*(?:Composition|CompositeResourceDefinition)\b|compositeTypeRef|claimNames)",
    re.IGNORECASE | re.MULTILINE,
)


def extract_target_path(data: dict) -> str:
    tool_call = data.get("toolCall") or data.get("tool_call") or {}
    args = tool_call.get("args") or data.get("args") or data.get("tool_input") or {}
    for key in ("Path", "path", "TargetFile", "file_path", "filename"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def read_file_head(path: str, cwd: str | None = None, max_bytes: int = 8192) -> str:
    resolved = path if os.path.isabs(path) or not cwd else os.path.join(cwd, path)
    try:
        with open(resolved, "r", encoding="utf-8", errors="replace") as f:
            return f.read(max_bytes)
    except OSError:
        return ""


def build_hint(path: str, cwd: str | None = None) -> str:
    lower = path.lower()

    if lower.endswith(".tf"):
        return (
            f"[infra-hint] Edited Terraform file '{path}'. "
            "Run 'terraform validate' (and 'terraform fmt -check') to verify syntax and configuration."
        )

    if lower.endswith((".yaml", ".yml")):
        in_crossplane_path = bool(CROSSPLANE_PATH_RE.search(path))
        content = read_file_head(path, cwd=cwd)
        has_crossplane_content = bool(CROSSPLANE_CONTENT_RE.search(content)) if content else False

        if not (in_crossplane_path or has_crossplane_content):
            return ""

        hints = [
            f"[infra-hint] Edited Crossplane/infra YAML '{path}'. "
            f"Validate the YAML and verify with 'kubectl apply --dry-run=server -f {path}'."
        ]

        looks_like_comp_or_xr = bool(
            COMPOSITION_OR_XR_PATH_RE.search(path)
            or (content and COMPOSITION_OR_XR_CONTENT_RE.search(content))
            or re.search(r"(?:^|[/\\])(?:claims|xrs|xrds|compositions)(?:[/\\]|$)", path, re.IGNORECASE)
        )
        if looks_like_comp_or_xr:
            hints.append(
                "Run 'crossplane render <xr.yaml> <composition.yaml> <functions.yaml>' "
                "(with your XRD/composition/function/input manifests) to verify rendered resources locally before applying."
            )
        else:
            hints.append(
                "If testing compositions locally, run 'crossplane render' before applying."
            )

        return " ".join(hints)

    return ""


def main():
    raw = sys.stdin.read()
    try:
        data = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        print("{}")
        sys.exit(0)

    path = extract_target_path(data)
    cwd = data.get("cwd") or None

    if path:
        hint = build_hint(path, cwd=cwd)
        if hint:
            print(hint, file=sys.stderr)

    print("{}")
    sys.exit(0)


if __name__ == "__main__":
    main()
