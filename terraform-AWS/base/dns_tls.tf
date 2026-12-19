locals {
  enable_dns_tls = var.domain_name != ""
}

resource "aws_route53_zone" "main" {
  count = local.enable_dns_tls ? 1 : 0
  name  = var.domain_name
}

resource "aws_acm_certificate" "alb" {
  count                     = local.enable_dns_tls ? 1 : 0
  domain_name               = var.domain_name
  subject_alternative_names = ["*.${var.domain_name}"]
  validation_method         = "DNS"

  lifecycle {
    create_before_destroy = true
  }
}

# Group by resource_record_name so apex and wildcard SANs sharing one CNAME
# produce a single Route 53 validation record.
resource "aws_route53_record" "acm_validation" {
  for_each = local.enable_dns_tls ? {
    for dvo in aws_acm_certificate.alb[0].domain_validation_options :
    dvo.resource_record_name => dvo...
  } : {}

  allow_overwrite = true
  name            = each.value[0].resource_record_name
  records         = [each.value[0].resource_record_value]
  ttl             = 60
  type            = each.value[0].resource_record_type
  zone_id         = aws_route53_zone.main[0].zone_id
}

resource "aws_acm_certificate_validation" "alb" {
  count                   = local.enable_dns_tls ? 1 : 0
  certificate_arn         = aws_acm_certificate.alb[0].arn
  validation_record_fqdns = [for record in aws_route53_record.acm_validation : record.fqdn]
}
