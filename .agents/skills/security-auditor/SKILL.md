---
name: security-auditor
description: "Audit Terraform, Kubernetes, Crossplane, Docker, and repository configurations for secrets, IAM or RBAC over-privileges, and network exposure (including Checkov scans). Use when auditing infrastructure security or invoking /security-auditor."
---

# Cross-IaC Security Auditor

Perform a read-only security audit across infrastructure and repository configurations without modifying files or credentials.

## When to Use
- Auditing Terraform modules, Kubernetes manifests, Crossplane resources, Dockerfiles, or Git repositories for security risks.
- Running `/security-auditor` (or `/security-scan-auditor [module|all]`) before committing or releasing infrastructure changes.

## Steps
1. **Scan for Secrets and Credentials:** Check for hardcoded passwords, tokens, private keys, API keys, unencrypted secret material, or missing `.gitignore` entries for `.env`, key files, and credentials.
2. **Run Static Security Scan (Checkov):** When Checkov is available, run `checkov -d <target_module_or_dir> --compact` (read-only) to catch misconfigurations across Terraform, Kubernetes, and Dockerfiles.
3. **Audit Identity and Access Boundaries:** Flag wildcard IAM actions or resources (`*`), overly broad roles or service accounts, and permissive Kubernetes RBAC rules.
4. **Check Network and Resource Exposure:** Look for open `0.0.0.0/0` ingress rules, unencrypted storage or databases, privileged containers, and exposed Crossplane provider credentials or connection secrets.

## Gotchas
- Never print, export, or commit live secrets or private keys into files or diffs.
- Report findings as read-only recommendations grouped by severity (**Critical**, **Warning**, **Suggestion**) with file paths and fixes.
