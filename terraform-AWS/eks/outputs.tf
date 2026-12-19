output "cluster_name" {
  description = "Name of the ephemeral EKS cluster."
  value       = aws_eks_cluster.main.name
}

output "cluster_endpoint" {
  description = "HTTPS endpoint for the EKS Kubernetes API server."
  value       = aws_eks_cluster.main.endpoint
}

output "cluster_version" {
  description = "Kubernetes version of the EKS cluster."
  value       = aws_eks_cluster.main.version
}

output "vpc_id" {
  description = "ID of the ephemeral EKS VPC."
  value       = aws_vpc.main.id
}

output "public_subnet_ids" {
  description = "IDs of the two public subnets in the ephemeral EKS VPC."
  value       = aws_subnet.public[*].id
}

# Pass-through outputs from the persistent base stack.
output "crossplane_provider_role_arn" {
  description = "ARN of the Crossplane provider IAM role from the base stack."
  value       = data.terraform_remote_state.base.outputs.crossplane_provider_role_arn
}

output "ecr_repository_urls" {
  description = "Map of ECR repository names to URLs from the base stack."
  value       = data.terraform_remote_state.base.outputs.ecr_repository_urls
}

output "route53_zone_id" {
  description = "Route 53 hosted zone ID from the base stack (null when disabled)."
  value       = try(data.terraform_remote_state.base.outputs.route53_zone_id, null)
}

output "acm_certificate_arn" {
  description = "ACM certificate ARN from the base stack (null when disabled)."
  value       = try(data.terraform_remote_state.base.outputs.acm_certificate_arn, null)
}
