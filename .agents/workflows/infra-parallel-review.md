---
description: "Run read-only infrastructure reviewers in parallel across Terraform, Crossplane, Kubernetes, security, cost, and pipelines."
---

# Parallel Infrastructure Review Workflow

Run a read-only, non-mutating review pass across the current git changes or specified target directory.

## Steps
1. **Identify Changed Scope:** Inspect git status/diff or the target path to determine which files were added or modified (`.tf`, Crossplane/Kubernetes `.yaml`/`.yml`, `.github/workflows/*.yml`, or docs).
2. **Launch Applicable Reviewers in Parallel:** Delegate read-only reviews concurrently to the matching subagents without editing files or applying state:
   - `terraform-reviewer` for Terraform modules and variables
   - `crossplane-reviewer` for Crossplane XRDs, Compositions, Claims, and Providers
   - `k8s-validator` for Kubernetes manifests and dry-run/schema checks
   - `security-auditor` for IAM, secrets, network exposure, and cross-IaC security
   - `cost-reviewer` for AWS compute, database, networking, and storage cost impacts
   - `pipeline-reviewer` for CI/CD workflow security and validation gates
   - `doc-reviewer` when documentation files under `docs/` or `README` are changed
3. **Synthesize Findings:** Consolidate results into a single summary ordered by severity (**Critical**, **Warning**, **Suggestion**), deduplicating overlapping points while preserving file paths and recommended fixes.
