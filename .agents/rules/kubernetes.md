---
trigger: glob
globs: "k8s/**/*.yaml, k8s/**/*.yml, **/k8s/**/*.yaml, **/k8s/**/*.yml"
description: "Conventions for Kubernetes manifests and workloads"
---

# Kubernetes Conventions

- Explicitly set `namespace` on namespaced resources and define resource `requests`/`limits` where appropriate.
- Avoid `latest` image tags in production manifests; prefer immutable digests or pinned versions.
- Validate changes with `kubectl apply --dry-run=server` or `kubectl diff` before applying.
