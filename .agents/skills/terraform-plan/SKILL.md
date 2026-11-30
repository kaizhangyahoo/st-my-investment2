---
name: terraform-plan
description: "Manual only: run terraform init, validate, and save an execution plan for an environment when invoked with /terraform-plan [env]."
---

# Terraform Plan

Initialize Terraform and generate a reviewable saved plan file without applying changes.

## Usage
`/terraform-plan [env]`

## Steps
1. **Verify Environment & Directory:** Confirm the target Terraform directory (e.g., `terraform/` or environment workspace/tfvars for `[env]`).
2. **Format & Validate:** Run `terraform fmt -check -diff` and `terraform init` (with `-backend-config` if applicable), followed by `terraform validate`.
3. **Generate Saved Plan:** Run `terraform plan -out=tfplan` (passing `-var-file=<env>.tfvars` if an environment is specified) and summarize additions, changes, and especially any resource replacements or destructions.

## Safety Rules
- Never run `terraform apply` or `terraform destroy` from this skill.
- Never commit `tfplan`, `.terraform/`, or `.tfstate` files to Git.
