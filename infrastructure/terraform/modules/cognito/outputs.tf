# =============================================================================
# Cognito Module - Outputs
# =============================================================================

output "user_pool_id" {
  description = "Cognito User Pool ID"
  value       = aws_cognito_user_pool.main.id
}

output "user_pool_arn" {
  description = "Cognito User Pool ARN"
  value       = aws_cognito_user_pool.main.arn
}

output "user_pool_endpoint" {
  description = "Cognito User Pool endpoint"
  value       = aws_cognito_user_pool.main.endpoint
}

output "client_id" {
  description = "Cognito App Client ID"
  value       = aws_cognito_user_pool_client.main.id
}

output "domain" {
  description = "Cognito domain (if created)"
  value       = var.create_domain ? aws_cognito_user_pool_domain.main[0].domain : null
}

output "hosted_ui_url" {
  description = "Cognito hosted UI URL (if domain created)"
  value       = var.create_domain ? "https://${aws_cognito_user_pool_domain.main[0].domain}.auth.${data.aws_region.current.name}.amazoncognito.com" : null
}

output "jwks_uri" {
  description = "JWKS URI for token verification"
  value       = "https://cognito-idp.${data.aws_region.current.name}.amazonaws.com/${aws_cognito_user_pool.main.id}/.well-known/jwks.json"
}

output "issuer" {
  description = "Token issuer URL"
  value       = "https://cognito-idp.${data.aws_region.current.name}.amazonaws.com/${aws_cognito_user_pool.main.id}"
}

output "admin_group_name" {
  description = "Admin user group name"
  value       = aws_cognito_user_group.admin.name
}

output "user_group_name" {
  description = "Regular user group name"
  value       = aws_cognito_user_group.user.name
}

# Data source for current region
data "aws_region" "current" {}
