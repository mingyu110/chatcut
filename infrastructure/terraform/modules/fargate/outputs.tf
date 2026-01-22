# =============================================================================
# Fargate Module - Outputs
# =============================================================================

output "cluster_id" {
  description = "ID of the ECS cluster"
  value       = aws_ecs_cluster.main.id
}

output "cluster_arn" {
  description = "ARN of the ECS cluster"
  value       = aws_ecs_cluster.main.arn
}

output "service_name" {
  description = "Name of the ECS service"
  value       = aws_ecs_service.highlight_worker.name
}

output "service_id" {
  description = "ID of the ECS service"
  value       = aws_ecs_service.highlight_worker.id
}

output "task_definition_arn" {
  description = "ARN of the task definition"
  value       = aws_ecs_task_definition.highlight_worker.arn
}

output "task_role_arn" {
  description = "ARN of the task IAM role"
  value       = aws_iam_role.ecs_task.arn
}

output "security_group_id" {
  description = "ID of the security group"
  value       = aws_security_group.highlight_worker.id
}

output "log_group_name" {
  description = "Name of the CloudWatch log group"
  value       = aws_cloudwatch_log_group.highlight_worker.name
}

# -----------------------------------------------------------------------------
# Render Task Outputs
# -----------------------------------------------------------------------------

output "render_task_definition_arn" {
  description = "ARN of the render task definition"
  value       = var.render_container_image != "" ? aws_ecs_task_definition.render_task[0].arn : ""
}

output "render_task_definition_family" {
  description = "Family name of the render task definition"
  value       = var.render_container_image != "" ? aws_ecs_task_definition.render_task[0].family : ""
}

output "render_security_group_id" {
  description = "ID of the render task security group"
  value       = var.render_container_image != "" ? aws_security_group.render_task[0].id : ""
}

output "cluster_name" {
  description = "Name of the ECS cluster"
  value       = aws_ecs_cluster.main.name
}
