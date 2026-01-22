# =============================================================================
# DynamoDB Module - Outputs
# =============================================================================

# -----------------------------------------------------------------------------
# Individual Table Outputs
# -----------------------------------------------------------------------------

output "videos_table_name" {
  description = "Name of the Videos table"
  value       = aws_dynamodb_table.videos.name
}

output "videos_table_arn" {
  description = "ARN of the Videos table"
  value       = aws_dynamodb_table.videos.arn
}

output "scenes_table_name" {
  description = "Name of the Scenes table"
  value       = aws_dynamodb_table.scenes.name
}

output "scenes_table_arn" {
  description = "ARN of the Scenes table"
  value       = aws_dynamodb_table.scenes.arn
}

output "query_templates_table_name" {
  description = "Name of the QueryTemplates table"
  value       = aws_dynamodb_table.query_templates.name
}

output "query_templates_table_arn" {
  description = "ARN of the QueryTemplates table"
  value       = aws_dynamodb_table.query_templates.arn
}

output "render_jobs_table_name" {
  description = "Name of the RenderJobs table"
  value       = aws_dynamodb_table.render_jobs.name
}

output "render_jobs_table_arn" {
  description = "ARN of the RenderJobs table"
  value       = aws_dynamodb_table.render_jobs.arn
}

output "tenants_table_name" {
  description = "Name of the Tenants table"
  value       = aws_dynamodb_table.tenants.name
}

output "tenants_table_arn" {
  description = "ARN of the Tenants table"
  value       = aws_dynamodb_table.tenants.arn
}

output "tenant_usage_table_name" {
  description = "Name of the TenantUsage table"
  value       = aws_dynamodb_table.tenant_usage.name
}

output "tenant_usage_table_arn" {
  description = "ARN of the TenantUsage table"
  value       = aws_dynamodb_table.tenant_usage.arn
}

output "task_queue_table_name" {
  description = "Name of the TaskQueue table"
  value       = aws_dynamodb_table.task_queue.name
}

output "task_queue_table_arn" {
  description = "ARN of the TaskQueue table"
  value       = aws_dynamodb_table.task_queue.arn
}

output "concurrent_counters_table_name" {
  description = "Name of the ConcurrentCounters table"
  value       = aws_dynamodb_table.concurrent_counters.name
}

output "concurrent_counters_table_arn" {
  description = "ARN of the ConcurrentCounters table"
  value       = aws_dynamodb_table.concurrent_counters.arn
}

output "highlight_tasks_table_name" {
  description = "Name of the HighlightTasks table"
  value       = aws_dynamodb_table.highlight_tasks.name
}

output "highlight_tasks_table_arn" {
  description = "ARN of the HighlightTasks table"
  value       = aws_dynamodb_table.highlight_tasks.arn
}

# -----------------------------------------------------------------------------
# Aggregated Outputs
# -----------------------------------------------------------------------------

output "all_table_names" {
  description = "List of all table names"
  value = [
    aws_dynamodb_table.videos.name,
    aws_dynamodb_table.scenes.name,
    aws_dynamodb_table.query_templates.name,
    aws_dynamodb_table.render_jobs.name,
    aws_dynamodb_table.tenants.name,
    aws_dynamodb_table.tenant_usage.name,
    aws_dynamodb_table.task_queue.name,
    aws_dynamodb_table.concurrent_counters.name,
    aws_dynamodb_table.highlight_tasks.name
  ]
}

output "all_table_names_map" {
  description = "Map of all table names"
  value = {
    videos              = aws_dynamodb_table.videos.name
    scenes              = aws_dynamodb_table.scenes.name
    query_templates     = aws_dynamodb_table.query_templates.name
    render_jobs         = aws_dynamodb_table.render_jobs.name
    tenants             = aws_dynamodb_table.tenants.name
    tenant_usage        = aws_dynamodb_table.tenant_usage.name
    task_queue          = aws_dynamodb_table.task_queue.name
    concurrent_counters = aws_dynamodb_table.concurrent_counters.name
    highlight_tasks     = aws_dynamodb_table.highlight_tasks.name
  }
}

output "all_table_arns" {
  description = "List of all table ARNs"
  value = [
    aws_dynamodb_table.videos.arn,
    aws_dynamodb_table.scenes.arn,
    aws_dynamodb_table.query_templates.arn,
    aws_dynamodb_table.render_jobs.arn,
    aws_dynamodb_table.tenants.arn,
    aws_dynamodb_table.tenant_usage.arn,
    aws_dynamodb_table.task_queue.arn,
    aws_dynamodb_table.concurrent_counters.arn,
    aws_dynamodb_table.highlight_tasks.arn
  ]
}

output "all_table_arns_map" {
  description = "Map of all table ARNs"
  value = {
    videos              = aws_dynamodb_table.videos.arn
    scenes              = aws_dynamodb_table.scenes.arn
    query_templates     = aws_dynamodb_table.query_templates.arn
    render_jobs         = aws_dynamodb_table.render_jobs.arn
    tenants             = aws_dynamodb_table.tenants.arn
    tenant_usage        = aws_dynamodb_table.tenant_usage.arn
    task_queue          = aws_dynamodb_table.task_queue.arn
    concurrent_counters = aws_dynamodb_table.concurrent_counters.arn
    highlight_tasks     = aws_dynamodb_table.highlight_tasks.arn
  }
}
