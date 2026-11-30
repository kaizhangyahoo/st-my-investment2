---
name: smoke-test
description: "Manual only: run read-only health and readiness checks across all deployed services in an environment when invoked with /smoke-test [env]."
---

# Smoke Test Services

Verify pod readiness, service endpoints, and HTTP health endpoints across an environment without mutating cluster state.

## Usage
`/smoke-test [env]`

## Steps
1. **Check Workload Status:** Run `kubectl get pods,svc,ingress -n <env>` and inspect any pods not in `Running`/`Ready` state via `kubectl describe pod`.
2. **Probe Health Endpoints:** Check service `/health` or `/ready` endpoints (via ingress URL or read-only `kubectl port-forward` / `curl` check) and verify HTTP `200` responses.
3. **Check Recent Error Events:** Run `kubectl get events -n <env> --sort-by=.lastTimestamp` to surface `Warning` events (OOMKilled, ImagePullBackOff, CrashLoopBackOff, failed probes) and summarize pass/fail per service.
