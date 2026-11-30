---
trigger: glob
globs: ".github/workflows/**/*.yml, .github/workflows/**/*.yaml"
description: "Conventions for GitHub Actions CI/CD workflows"
---

# Pipeline Conventions

- Pin third-party actions to commit SHAs or release tags, and restrict `permissions:` to least privilege.
- Keep secrets in repository/environment secrets or OIDC federation—never hardcode credentials or tokens.
- Run linting and validation steps in CI before deployment jobs.
