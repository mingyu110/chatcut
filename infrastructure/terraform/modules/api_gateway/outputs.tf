# =============================================================================
# API Gateway Module - Outputs
# =============================================================================

output "api_id" {
  description = "ID of the HTTP API"
  value       = aws_apigatewayv2_api.main.id
}

output "api_endpoint" {
  description = "HTTP API endpoint URL"
  value       = aws_apigatewayv2_api.main.api_endpoint
}

output "api_arn" {
  description = "ARN of the HTTP API"
  value       = aws_apigatewayv2_api.main.arn
}

output "api_execution_arn" {
  description = "Execution ARN of the HTTP API"
  value       = aws_apigatewayv2_api.main.execution_arn
}

output "stage_id" {
  description = "ID of the default stage"
  value       = aws_apigatewayv2_stage.default.id
}

output "stage_name" {
  description = "Name of the default stage"
  value       = aws_apigatewayv2_stage.default.name
}

output "authorizer_id" {
  description = "ID of the JWT authorizer"
  value       = aws_apigatewayv2_authorizer.cognito.id
}

output "log_group_name" {
  description = "Name of the CloudWatch log group"
  value       = aws_cloudwatch_log_group.api_gateway.name
}

output "log_group_arn" {
  description = "ARN of the CloudWatch log group"
  value       = aws_cloudwatch_log_group.api_gateway.arn
}

# Convenience outputs for frontend configuration
output "frontend_config" {
  description = "Configuration values for frontend application"
  value = {
    api_base_url   = aws_apigatewayv2_api.main.api_endpoint
    api_version    = "v1"
    full_api_url   = "${aws_apigatewayv2_api.main.api_endpoint}/api/v1"
  }
}
