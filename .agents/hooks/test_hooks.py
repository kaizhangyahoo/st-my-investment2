#!/usr/bin/env python3
"""Tests for Antigravity safety hooks in .agents/hooks/."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parent
AGENTS_DIR = HOOKS_DIR.parent
PRE_GUARD = HOOKS_DIR / "infra_pre_guard.py"
POST_HINT = HOOKS_DIR / "infra_post_hint.py"
HOOKS_JSON = AGENTS_DIR / "hooks.json"


def run_pre_guard(command: str) -> dict:
    payload = {
        "hookEventName": "PreToolUse",
        "cwd": str(AGENTS_DIR.parent),
        "toolCall": {
            "id": "toolu_test",
            "name": "run_command",
            "args": {"CommandLine": command},
        },
    }
    proc = subprocess.run(
        [sys.executable, str(PRE_GUARD)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=str(AGENTS_DIR),
        check=True,
    )
    return json.loads(proc.stdout)


def run_post_hint(path: str, tool_name: str = "edit_file") -> tuple[dict, str]:
    payload = {
        "hookEventName": "PostToolUse",
        "cwd": str(AGENTS_DIR.parent),
        "toolCall": {
            "id": "toolu_test",
            "name": tool_name,
            "args": {"Path": path},
        },
    }
    proc = subprocess.run(
        [sys.executable, str(POST_HINT)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=str(AGENTS_DIR),
        check=True,
    )
    return json.loads(proc.stdout), proc.stderr


class TestHooksConfig(unittest.TestCase):
    def test_hooks_json_valid(self):
        data = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
        self.assertIn("infra-safety-guard", data)
        guard = data["infra-safety-guard"]
        self.assertIn("PreToolUse", guard)
        self.assertIn("PostToolUse", guard)
        self.assertEqual(guard["PreToolUse"][0]["matcher"], "run_command")
        self.assertEqual(guard["PostToolUse"][0]["matcher"], "write_file|edit_file")


class TestInfraPreGuard(unittest.TestCase):
    def test_blocks_terraform_destroy_prod(self):
        for cmd in (
            "terraform destroy -var-file=prod.tfvars",
            "TF_WORKSPACE=production terraform destroy",
            "terraform apply -destroy -var-file=production.tfvars",
        ):
            res = run_pre_guard(cmd)
            self.assertEqual(res["decision"], "deny", cmd)

    def test_asks_terraform_destroy_dev(self):
        for cmd in (
            "terraform destroy -var-file=dev.tfvars",
            "TF_WORKSPACE=dev terraform destroy",
            "terraform apply -destroy -var-file=test.tfvars",
        ):
            res = run_pre_guard(cmd)
            self.assertEqual(res["decision"], "ask", cmd)

    def test_asks_terraform_destroy_ambiguous(self):
        # No workspace qualifier — still ask (don't silently allow)
        for cmd in ("terraform destroy", "terraform apply -auto-approve -destroy"):
            res = run_pre_guard(cmd)
            self.assertEqual(res["decision"], "ask", cmd)

    def test_blocks_rm_rf_infra_dirs(self):
        for cmd in (
            "rm -rf terraform/",
            "rm -r -f .terraform",
            "rm --recursive --force crossplane",
            "sudo rm -fr k8s/prod",
        ):
            res = run_pre_guard(cmd)
            self.assertEqual(res["decision"], "deny", cmd)

    def test_allows_rm_rf_non_infra_dir(self):
        res = run_pre_guard("rm -rf dist/")
        self.assertEqual(res["decision"], "allow")

    def test_blocks_secret_commits(self):
        for cmd in (
            "git add .env",
            "git add backend/.env.prod",
            "git add certs/server.pem",
            "git commit -m 'add' credentials.json",
        ):
            res = run_pre_guard(cmd)
            self.assertEqual(res["decision"], "deny", cmd)

    def test_allows_normal_git_commands(self):
        for cmd in ("git status", "git add README.md", "git commit -m 'docs'"):
            res = run_pre_guard(cmd)
            self.assertEqual(res["decision"], "allow", cmd)

    def test_blocks_finalizer_removal_and_force_delete(self):
        for cmd in (
            "kubectl patch claim my-db -p '{\"metadata\":{\"finalizers\":null}}'",
            "kubectl delete claim my-db --force --grace-period=0",
            "kubectl delete claim my-db -n dev --force --grace-period=0",
            "kubectl delete xr my-xr",
            "kubectl delete claim my-db -n prod",
            "kubectl delete providerconfig default",
            "kubectl delete composition vpc-aws",
            "kubectl delete pod --all",
            "kubectl delete svc -l app=demo",
            "kubectl delete pod foo -n crossplane-system",
            "kubectl delete ns prod",
        ):
            res = run_pre_guard(cmd)
            self.assertEqual(res["decision"], "deny", cmd)

    def test_asks_crossplane_claim_delete_in_dev(self):
        for cmd in (
            "kubectl delete claim my-db -n dev",
            "kubectl delete xr my-xr --namespace=staging",
        ):
            res = run_pre_guard(cmd)
            self.assertEqual(res["decision"], "ask", cmd)

    def test_asks_before_kubectl_apply_or_replace_without_dry_run(self):
        for cmd in ("kubectl apply -f manifest.yaml", "kubectl replace -f manifest.yaml"):
            res = run_pre_guard(cmd)
            self.assertEqual(res["decision"], "ask", cmd)
            self.assertIn("--dry-run=server", res["reason"])

    def test_allows_kubectl_apply_or_replace_with_dry_run(self):
        for cmd in (
            "kubectl apply --dry-run=server -f manifest.yaml",
            "kubectl replace --dry-run=client -f manifest.yaml",
        ):
            res = run_pre_guard(cmd)
            self.assertEqual(res["decision"], "allow", cmd)

    def test_asks_terraform_apply_without_plan(self):
        res = run_pre_guard("terraform apply")
        self.assertEqual(res["decision"], "ask")
        self.assertIn("tfplan", res["reason"])

    def test_allows_terraform_apply_with_saved_plan(self):
        for cmd in ("terraform apply tfplan", "terraform apply prod.tfplan"):
            res = run_pre_guard(cmd)
            self.assertEqual(res["decision"], "allow", cmd)


class TestInfraPostHint(unittest.TestCase):
    def test_terraform_file_suggests_terraform_validate(self):
        out, err = run_post_hint("terraform/main.tf")
        self.assertEqual(out, {})
        self.assertIn("terraform validate", err)

    def test_crossplane_composition_suggests_dry_run_and_render(self):
        out, err = run_post_hint("crossplane/compositions/vpc.yaml")
        self.assertEqual(out, {})
        self.assertIn("kubectl apply --dry-run=server", err)
        self.assertIn("crossplane render", err)

    def test_crossplane_claim_suggests_dry_run_and_render(self):
        out, err = run_post_hint("claims/postgres-claim.yml", tool_name="write_file")
        self.assertEqual(out, {})
        self.assertIn("kubectl apply --dry-run=server", err)
        self.assertIn("crossplane render", err)

    def test_crossplane_provider_suggests_dry_run(self):
        out, err = run_post_hint("providers/aws-provider.yaml")
        self.assertEqual(out, {})
        self.assertIn("kubectl apply --dry-run=server", err)
        self.assertIn("crossplane render", err)

    def test_non_infra_file_produces_no_hint(self):
        out, err = run_post_hint("backend/app/main.py")
        self.assertEqual(out, {})
        self.assertEqual(err, "")


if __name__ == "__main__":
    unittest.main()
