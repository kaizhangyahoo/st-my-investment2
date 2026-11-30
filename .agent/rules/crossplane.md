---
trigger: glob
globs: "**/crossplane/**/*.yaml, **/crossplane/**/*.yml, **/*claim*.yaml, **/*xrd*.yaml, **/*composition*.yaml"
description: "Conventions and safety rules for Crossplane XRDs, Compositions, Claims, and Providers"
---

# Crossplane Conventions

- Separate XRDs, Compositions, Functions/EnvironmentConfigs, and Claims cleanly by concern.
- Never delete Claims, XRs, XRDs, Compositions, or ProviderConfigs without verifying cascading cloud resource deletion, and never strip `metadata.finalizers` to force-delete stuck resources.
- Preview composition output locally with `crossplane render` and validate manifests against the cluster with `kubectl apply --dry-run=server`.
- Never commit connection secrets, provider credentials, or kubeconfig data to Git.
