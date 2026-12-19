variable "aws_region" {
  description = "AWS region for the persistent Phase 0 base stack."
  type        = string
  default     = "eu-north-1"
}

variable "cluster_name" {
  description = "Name of the dev EKS cluster that this base stack supports."
  type        = string
  default     = "portfolio-dev"
}

variable "domain_name" {
  description = "Optional root domain name for Route 53 and ACM TLS (KAN-81). Leave empty to skip DNS/TLS resources."
  type        = string
  default     = ""
}

variable "ecr_repositories" {
  description = "List of Amazon ECR repository names to create in the base stack (KAN-82)."
  type        = list(string)
  default     = ["portfolio-backend", "portfolio-gateway"]
}
