output "crossplane_provider_role_arn" {
  description = "ARN of the Crossplane provider IAM role assumed via EKS Pod Identity."
  value       = aws_iam_role.crossplane_provider.arn
}

output "ecr_repository_urls" {
  description = "Map of ECR repository name to repository URL."
  value       = { for name, repo in aws_ecr_repository.app : name => repo.repository_url }
}

output "route53_zone_id" {
  description = "Route 53 hosted zone ID (null when domain_name is empty)."
  value       = local.enable_dns_tls ? aws_route53_zone.main[0].zone_id : null
}

output "route53_name_servers" {
  description = "Route 53 name servers for delegating the domain at your registrar (empty when disabled)."
  value       = local.enable_dns_tls ? aws_route53_zone.main[0].name_servers : []
}

output "acm_certificate_arn" {
  description = "Validated ACM certificate ARN for the ALB HTTPS listener (null when domain_name is empty)."
  value       = local.enable_dns_tls ? aws_acm_certificate_validation.alb[0].certificate_arn : null
}
