---
name: pipeline-reviewer
description: "Review CI/CD workflows for action pinning, least-privilege permissions, validation gates, secret handling, and caching. Use when auditing GitHub Actions or CI/CD pipelines, or invoking /pipeline-reviewer."
---

# CI/CD Pipeline Reviewer

Inspect CI/CD workflow definitions for security, reliability, and maintainability without triggering builds or modifying repository state.

## When to Use
- Reviewing `.github/workflows` or other CI/CD pipeline definitions.
- Running `/pipeline-reviewer` after adding or modifying build, lint, test, or deploy workflows.

## Steps
1. **Audit Pipeline Security:** Check commit-SHA or version pinning on actions, least-privilege `permissions:`, fork/PR trigger safety (`pull_request_target`), and OIDC authentication over static secrets.
2. **Verify Validation and Safety Gates:** Confirm lint, test, `terraform fmt` / `validate`, and manifest dry-run checks run prior to deployment steps, with timeouts set.
3. **Check Caching and Script Hygiene:** Look for dependency/cache opportunities, reusable workflow or composite action reuse, and `set -euo pipefail` in shell steps.

## Gotchas
- Never trigger workflow runs, deployments, or repository edits during a pipeline review.
- Group findings by severity (**Critical**, **Warning**, **Suggestion**) with workflow file paths, job or step names, and fixes.
