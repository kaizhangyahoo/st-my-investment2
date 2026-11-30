---
name: logs
description: "Manual only: fetch and filter pod logs for a specific service and environment when invoked with /logs [service] [env]."
---

# Fetch & Filter Pod Logs

Inspect recent pod logs for a service in a target environment to diagnose errors or verify behavior.

## Usage
`/logs [service] [env]`

## Steps
1. **Locate Matching Pods:** Run `kubectl get pods -n <env> -l app=<service>` (or match by pod name prefix) to identify running or recently restarted pods.
2. **Fetch Logs:** Retrieve recent logs (`kubectl logs -n <env> -l app=<service> --tail=200 --timestamps`), and include `--previous` if a container recently restarted.
3. **Filter & Summarize:** Highlight error stack traces, HTTP 5xx responses, startup failures, or readiness probe timeouts without exposing secrets or tokens in the summary.
