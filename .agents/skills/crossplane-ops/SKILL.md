---
name: crossplane-ops
description: "Validate, render, and safely operate Crossplane XRDs, Compositions, Claims, and Providers. Use when editing Crossplane YAML manifests, testing composition pipelines, or troubleshooting stuck claims and reconcilers."
---

# Crossplane Operations

Use this skill for safe authoring, local rendering, schema validation, and read-only troubleshooting of Crossplane resources.

## Safety Rules
- Never delete Claims, XRs, XRDs, Compositions, or ProviderConfigs without confirming cascading deletion of managed cloud resources.
- Never remove or patch away `metadata.finalizers` to force-delete a stuck resource; inspect controller logs and external cloud state first.
- Never commit connection secrets, provider credentials, or kubeconfig files to Git.

## Workflow
1. **Render & Validate Locally First:** Render compositions locally before touching a cluster (using `crossplane composition render` on Crossplane v2+ or `crossplane render` on earlier versions), and validate schemas/CEL rules with `crossplane resource validate` (or `crossplane beta validate`).
2. **Dry-Run Against Cluster:** Run `kubectl apply --dry-run=server -o yaml -f <manifest>` and review `kubectl diff` before applying changes.
3. **Trace & Diagnose:** When a Claim or XR is not `Ready` or `Synced`, inspect conditions and events first, or trace ownership/relationships with `crossplane beta trace` before making any live changes.
