---
name: deploy-dev
description: "Manual only: deploy one or all services to the dev namespace with dry-run verification when invoked with /deploy-dev [service|all]."
---

# Deploy to Dev

Deploy the specified service (or all services) to the `dev` Kubernetes namespace after server-side dry-run and diff checks.

## Usage
`/deploy-dev [service|all]`

## Steps
1. **Verify Context & Scope:** Confirm the active `kubectl` context targets the non-production/dev cluster and identify the target manifest(s) for `[service|all]`.
2. **Dry-Run & Diff:** Run `kubectl apply --dry-run=server -n dev -f <manifest>` and `kubectl diff -n dev -f <manifest>` to inspect changes before mutating state.
3. **Apply & Verify Rollout:** Apply the manifests to `dev`, watch rollout status (`kubectl rollout status -n dev deployment/<service>`), and run `/smoke-test dev`.

## Safety Rules
- Never target `prod` or `production` namespaces from this skill.
- Never delete Crossplane Claims, XRs, or ProviderConfigs automatically.
