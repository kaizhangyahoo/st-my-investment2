variable "aws_region" {
  description = "AWS region for the ephemeral EKS stack."
  type        = string
  default     = "eu-north-1"
}

variable "cluster_name" {
  description = "Name of the ephemeral dev EKS cluster."
  type        = string
  default     = "portfolio-dev"
}

variable "kubernetes_version" {
  description = "Kubernetes version for the EKS cluster."
  type        = string
  default     = "1.31"
}

variable "allowed_cidr" {
  description = "Your public IP in /32 CIDR notation allowed to reach the EKS public API endpoint (e.g. 203.0.113.10/32)."
  type        = string

  validation {
    condition     = can(cidrnetmask(var.allowed_cidr)) && endswith(var.allowed_cidr, "/32")
    error_message = "allowed_cidr must be a valid single-host /32 IPv4 CIDR block (e.g. 203.0.113.10/32)."
  }
}

variable "vpc_cidr" {
  description = "CIDR block for the ephemeral EKS VPC."
  type        = string
  default     = "10.0.0.0/16"
}

variable "node_instance_type" {
  description = "EC2 instance type for the EKS managed node group."
  type        = string
  default     = "t3.medium"
}

variable "node_desired_size" {
  description = "Desired number of worker nodes in the EKS managed node group."
  type        = number
  default     = 2
}

variable "node_min_size" {
  description = "Minimum number of worker nodes in the EKS managed node group."
  type        = number
  default     = 1
}

variable "node_max_size" {
  description = "Maximum number of worker nodes in the EKS managed node group."
  type        = number
  default     = 2
}

variable "admin_principal_arn" {
  description = "Optional IAM user or role ARN granted cluster-admin access via EKS Access Entry. Leave empty to use the current AWS caller identity."
  type        = string
  default     = ""
}

variable "log_retention_days" {
  description = "Retention period in days for the EKS control plane CloudWatch log group."
  type        = number
  default     = 7
}
