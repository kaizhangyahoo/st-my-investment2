---
trigger: glob
globs: "docs/**/*.md"
description: "Conventions for project and infrastructure documentation"
---

# Documentation Conventions

- Keep architecture diagrams, runbooks, and environment tables aligned with actual Terraform, Kubernetes, and Crossplane definitions.
- Use verified command names, flags, and file paths; mark any environment-specific placeholders clearly (e.g., `<env>`, `<service>`).
- Never include live credentials, tokens, account secrets, or private endpoints in documentation examples.
- Structure documents with clear headings, concise tables, and working relative links to referenced files.
