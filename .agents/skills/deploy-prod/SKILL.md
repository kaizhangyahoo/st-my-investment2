---
name: deploy-prod
description: "Manual only: deploy one or all services to production with dry-run diff, rollout checks, and explicit confirmation when invoked with /deploy-prod [service|all]."
---

# Deploy to Production

Deploy the specified service (or all services) to production with strict preflight validation and explicit confirmation.

## Usage
`/deploy-prod [service|all]`

## Steps
1. **Preflight Gates:** Confirm the target `kubectl` context, verify image tags are pinned (not `latest`), and run `/k8s-validator` + `/security-auditor` on the manifests being deployed.
2. **Server Dry-Run & Diff:** Run `kubectl apply --dry-run=server -n prod -f <manifest>` and `kubectl diff -n prod -f <manifest>`, presenting the full diff to the user.
3. **Confirm & Apply:** Require explicit user confirmation before running `kubectl apply -n prod -f <manifest>`.
4. **Verify Rollout & Health:** Monitor `kubectl rollout status -n prod deployment/<service>`, run `/smoke-test prod`, and be ready to run `/rollback <service> prod` if health checks fail.

## Safety Rules
- Never run `kubectl apply` to production without explicit confirmation after showing the diff.
- Never force-delete pods or strip Crossplane `metadata.finalizers`.
