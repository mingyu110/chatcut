# =============================================================================
# Lambda Module - Outputs
# =============================================================================

output "upload_handler_function_name" {
  description = "Name of the Upload Handler Lambda function"
  value       = aws_lambda_function.upload_handler.function_name
}

output "upload_handler_function_arn" {
  description = "ARN of the Upload Handler Lambda function"
  value       = aws_lambda_function.upload_handler.arn
}

output "render_handler_function_name" {
  description = "Name of the Render Handler Lambda function"
  value       = aws_lambda_function.render_handler.function_name
}

output "render_handler_function_arn" {
  description = "ARN of the Render Handler Lambda function"
  value       = aws_lambda_function.render_handler.arn
}

output "status_handler_function_name" {
  description = "Name of the Status Handler Lambda function"
  value       = aws_lambda_function.status_handler.function_name
}

output "status_handler_function_arn" {
  description = "ARN of the Status Handler Lambda function"
  value       = aws_lambda_function.status_handler.arn
}

output "highlight_handler_function_name" {
  description = "Name of the Highlight Handler Lambda function"
  value       = aws_lambda_function.highlight_handler.function_name
}

output "highlight_handler_function_arn" {
  description = "ARN of the Highlight Handler Lambda function"
  value       = aws_lambda_function.highlight_handler.arn
}

output "highlight_handler_invoke_arn" {
  description = "Invoke ARN of the Highlight Handler Lambda function"
  value       = aws_lambda_function.highlight_handler.invoke_arn
}

output "all_function_names" {
  description = "List of all Lambda function names"
  value = [
    aws_lambda_function.upload_handler.function_name,
    aws_lambda_function.render_handler.function_name,
    aws_lambda_function.status_handler.function_name,
    aws_lambda_function.highlight_handler.function_name
  ]
}

output "all_function_names_map" {
  description = "Map of all Lambda function names"
  value = {
    upload_handler    = aws_lambda_function.upload_handler.function_name
    render_handler    = aws_lambda_function.render_handler.function_name
    status_handler    = aws_lambda_function.status_handler.function_name
    highlight_handler = aws_lambda_function.highlight_handler.function_name
  }
}

output "all_function_arns_map" {
  description = "Map of all Lambda function ARNs"
  value = {
    upload_handler    = aws_lambda_function.upload_handler.arn
    render_handler    = aws_lambda_function.render_handler.arn
    status_handler    = aws_lambda_function.status_handler.arn
    highlight_handler = aws_lambda_function.highlight_handler.arn
  }
}

# -----------------------------------------------------------------------------
# Invoke ARNs (required for API Gateway integration)
# -----------------------------------------------------------------------------

output "upload_handler_invoke_arn" {
  description = "Invoke ARN of the Upload Handler Lambda function"
  value       = aws_lambda_function.upload_handler.invoke_arn
}

output "render_handler_invoke_arn" {
  description = "Invoke ARN of the Render Handler Lambda function"
  value       = aws_lambda_function.render_handler.invoke_arn
}

output "status_handler_invoke_arn" {
  description = "Invoke ARN of the Status Handler Lambda function"
  value       = aws_lambda_function.status_handler.invoke_arn
}

# For API Gateway compatibility (query_handler is removed but may be referenced)
output "query_handler_invoke_arn" {
  description = "Invoke ARN placeholder (query handler removed)"
  value       = ""
}

output "query_handler_function_name" {
  description = "Function name placeholder (query handler removed)"
  value       = ""
}

output "all_invoke_arns_map" {
  description = "Map of all Lambda invoke ARNs for API Gateway integration"
  value = {
    upload_handler    = aws_lambda_function.upload_handler.invoke_arn
    render_handler    = aws_lambda_function.render_handler.invoke_arn
    status_handler    = aws_lambda_function.status_handler.invoke_arn
    highlight_handler = aws_lambda_function.highlight_handler.invoke_arn
  }
}
