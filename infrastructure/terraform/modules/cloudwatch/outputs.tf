# =============================================================================
# CloudWatch Module - Outputs
# =============================================================================

output "log_group_names" {
  description = "Map of Lambda function names to log group names"
  value = {
    for fn, lg in aws_cloudwatch_log_group.lambda_logs : fn => lg.name
  }
}

output "log_group_arns" {
  description = "Map of Lambda function names to log group ARNs"
  value = {
    for fn, lg in aws_cloudwatch_log_group.lambda_logs : fn => lg.arn
  }
}

output "dashboard_name" {
  description = "Name of the CloudWatch dashboard"
  value       = aws_cloudwatch_dashboard.main.dashboard_name
}

output "dashboard_arn" {
  description = "ARN of the CloudWatch dashboard"
  value       = aws_cloudwatch_dashboard.main.dashboard_arn
}

output "lambda_error_alarm_arns" {
  description = "Map of Lambda error alarm ARNs"
  value = {
    for fn, alarm in aws_cloudwatch_metric_alarm.lambda_errors : fn => alarm.arn
  }
}

output "dynamodb_throttling_alarm_arns" {
  description = "Map of DynamoDB throttling alarm ARNs"
  value = {
    for table, alarm in aws_cloudwatch_metric_alarm.dynamodb_throttling : table => alarm.arn
  }
}
