---
name: rollback
description: "Manual only: roll back a deployment to a previous revision for a service and environment with confirmation when invoked with /rollback [service] [env]."
---

# Rollback Deployment

Safely roll back a Kubernetes deployment to its previous healthy revision after inspecting rollout history.

## Usage
`/rollback [service] [env]`

## Steps
1. **Inspect Rollout History:** Run `kubectl rollout history -n <env> deployment/<service>` and check the current replica sets and pod health.
2. **Confirm Target Revision:** Show the current vs. target revision details and obtain explicit user confirmation before mutating cluster state.
3. **Execute & Verify Rollback:** Run `kubectl rollout undo -n <env> deployment/<service>` (or `--to-revision=<rev>`), monitor `kubectl rollout status -n <env> deployment/<service>`, and verify health with `/smoke-test [env]`.

## Safety Rules
- Never run `kubectl delete` on deployments, namespaces, or Crossplane resources during a rollback.
