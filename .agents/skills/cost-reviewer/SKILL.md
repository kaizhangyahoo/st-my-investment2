---
name: cost-reviewer
description: "Estimate and optimize AWS costs across Terraform, Kubernetes, and Crossplane infrastructure. Use when reviewing instance sizing, NAT or data transfer egress, storage lifecycle rules, or invoking /cost-reviewer."
---

# AWS Cost & Optimization Reviewer

Review infrastructure configurations for AWS cost drivers and optimization opportunities without provisioning or modifying resources.

## When to Use
- Reviewing Terraform, Kubernetes, or Crossplane changes for AWS compute, database, networking, or storage cost impact.
- Running `/cost-reviewer` before scaling up environments or adding cloud resources.

## Steps
1. **Review Compute and Database Sizing:** Check EC2, RDS, and EKS node sizing, always-on non-production resources, autoscaling or Spot suitability, and provisioned IOPS.
2. **Inspect Networking and Egress:** Identify NAT Gateway usage, cross-AZ or cross-region traffic patterns, and load balancer or endpoint choices that drive transfer fees.
3. **Check Storage and Retention:** Review S3, EBS, and container registry retention, lifecycle transition or expiration rules, and orphaned or idle resources.

## Gotchas
- Do not run commands that create, modify, or destroy billable cloud resources during a cost review.
- Group findings by impact (**High Impact**, **Medium Impact**, **Suggestion**) with exact file paths and concrete optimizations.
