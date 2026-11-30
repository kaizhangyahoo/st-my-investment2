---
trigger: glob
globs: "terraform/**/*.tf, **/*.tf"
description: "Conventions and safety rules for Terraform configurations and modules"
---

# Terraform Conventions

- Pin Terraform CLI and provider version constraints explicitly using `required_version` and `required_providers`.
- Document all `variable` and `output` blocks with clear `description` strings, and add `validation` rules for environment or enum inputs.
- Never hardcode secrets, API keys, or credentials in `.tf` or `.tfvars` files; source secrets from Secret Manager / KMS or environment variables.
- Run `terraform fmt -check` and `terraform validate` after editing `.tf` files, and always generate and review a saved plan (`terraform plan -out=tfplan`) before running `terraform apply`.
- Never run `terraform destroy` or `terraform apply -destroy` automatically without explicit human review outside the agent run.
