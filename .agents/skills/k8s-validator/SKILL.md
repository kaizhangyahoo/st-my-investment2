---
name: k8s-validator
description: "Validate Kubernetes and Crossplane YAML manifests using dry-run checks, schema review, and reconciliation safety checks. Use when reviewing Kubernetes manifests, Crossplane claims or compositions, or invoking /k8s-validator."
---

# Kubernetes & Crossplane Validator

Run a read-only validation pass on Kubernetes and Crossplane YAML manifests without mutating cluster state.

## When to Use
- Reviewing Kubernetes manifests, Helm values, or Crossplane XRDs, Compositions, Claims, and ProviderConfigs.
- Running `/k8s-validator` before applying or merging manifest changes.

## Steps
1. **Check Schema and API Structure:** Verify `apiVersion`, `kind`, `metadata.namespace` on namespaced resources, labels/selectors, and deprecated API fields.
2. **Check Workload and Reconciliation Safety:** Inspect container resource `requests` and `limits`, readiness/liveness probes, pinned image tags, and Crossplane finalizer or connection-secret configuration.
3. **Run Safe Dry-Run Checks:** When requested and safe, run read-only validation commands such as `kubectl apply --dry-run=server -o yaml -f <path>`, `kubectl diff -f <path>`, or composition render checks rather than mutating cluster state.

## Gotchas
- Never run `kubectl apply` without `--dry-run`, `kubectl delete`, or `kubectl patch` during validation.
- Keep `metadata.finalizers` intact on Crossplane resources instead of stripping them to force-delete stuck objects.
