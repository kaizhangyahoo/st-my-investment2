---
name: terraform-apply
description: "Manual only: apply a previously saved Terraform plan file with explicit user confirmation when invoked with /terraform-apply [env]."
---

# Terraform Apply

Apply a pre-generated, reviewed Terraform plan file safely.

## Usage
`/terraform-apply [env]`

## Steps
1. **Verify Saved Plan Exists:** Confirm a saved plan file (e.g., `tfplan` or `<env>.tfplan`) exists in the target Terraform directory. If missing, stop and run `/terraform-plan [env]` first.
2. **Inspect & Confirm:** Run `terraform show tfplan` (summarizing creates, updates, and destroys) and obtain explicit user confirmation before executing `terraform apply`.
3. **Apply Plan File:** Execute `terraform apply tfplan` (never `-auto-approve` on unreviewed changes) and report the resulting outputs and state status.

## Safety Rules
- Never run `terraform apply` without a saved plan file.
- Never pass `-destroy` or run `terraform destroy`.
