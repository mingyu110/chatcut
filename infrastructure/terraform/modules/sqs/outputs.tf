# =============================================================================
# SQS Module - Outputs
# =============================================================================

# -----------------------------------------------------------------------------
# High Priority Queue Outputs
# -----------------------------------------------------------------------------

output "high_priority_queue_url" {
  description = "URL of the high priority FIFO queue"
  value       = aws_sqs_queue.tasks_high.url
}

output "high_priority_queue_arn" {
  description = "ARN of the high priority FIFO queue"
  value       = aws_sqs_queue.tasks_high.arn
}

output "high_priority_queue_name" {
  description = "Name of the high priority FIFO queue"
  value       = aws_sqs_queue.tasks_high.name
}

# -----------------------------------------------------------------------------
# Standard Priority Queue Outputs
# -----------------------------------------------------------------------------

output "standard_priority_queue_url" {
  description = "URL of the standard priority FIFO queue"
  value       = aws_sqs_queue.tasks_standard.url
}

output "standard_priority_queue_arn" {
  description = "ARN of the standard priority FIFO queue"
  value       = aws_sqs_queue.tasks_standard.arn
}

output "standard_priority_queue_name" {
  description = "Name of the standard priority FIFO queue"
  value       = aws_sqs_queue.tasks_standard.name
}

# -----------------------------------------------------------------------------
# Low Priority Queue Outputs
# -----------------------------------------------------------------------------

output "low_priority_queue_url" {
  description = "URL of the low priority FIFO queue"
  value       = aws_sqs_queue.tasks_low.url
}

output "low_priority_queue_arn" {
  description = "ARN of the low priority FIFO queue"
  value       = aws_sqs_queue.tasks_low.arn
}

output "low_priority_queue_name" {
  description = "Name of the low priority FIFO queue"
  value       = aws_sqs_queue.tasks_low.name
}

# -----------------------------------------------------------------------------
# Dead Letter Queue Outputs
# -----------------------------------------------------------------------------

output "dlq_url" {
  description = "URL of the dead letter queue"
  value       = aws_sqs_queue.tasks_dlq.url
}

output "dlq_arn" {
  description = "ARN of the dead letter queue"
  value       = aws_sqs_queue.tasks_dlq.arn
}

output "dlq_name" {
  description = "Name of the dead letter queue"
  value       = aws_sqs_queue.tasks_dlq.name
}

# -----------------------------------------------------------------------------
# Highlight Tasks Queue Outputs
# -----------------------------------------------------------------------------

output "highlight_queue_url" {
  description = "URL of the highlight tasks FIFO queue"
  value       = aws_sqs_queue.highlight_tasks.url
}

output "highlight_queue_arn" {
  description = "ARN of the highlight tasks FIFO queue"
  value       = aws_sqs_queue.highlight_tasks.arn
}

output "highlight_queue_name" {
  description = "Name of the highlight tasks FIFO queue"
  value       = aws_sqs_queue.highlight_tasks.name
}

# -----------------------------------------------------------------------------
# Aggregate Outputs
# -----------------------------------------------------------------------------

output "all_queue_arns" {
  description = "List of all queue ARNs"
  value = [
    aws_sqs_queue.tasks_high.arn,
    aws_sqs_queue.tasks_standard.arn,
    aws_sqs_queue.tasks_low.arn,
    aws_sqs_queue.tasks_dlq.arn,
    aws_sqs_queue.highlight_tasks.arn
  ]
}

output "all_queue_urls" {
  description = "Map of queue priority to URL"
  value = {
    high      = aws_sqs_queue.tasks_high.url
    standard  = aws_sqs_queue.tasks_standard.url
    low       = aws_sqs_queue.tasks_low.url
    dlq       = aws_sqs_queue.tasks_dlq.url
    highlight = aws_sqs_queue.highlight_tasks.url
  }
}

output "all_queue_names" {
  description = "Map of queue priority to name"
  value = {
    high      = aws_sqs_queue.tasks_high.name
    standard  = aws_sqs_queue.tasks_standard.name
    low       = aws_sqs_queue.tasks_low.name
    dlq       = aws_sqs_queue.tasks_dlq.name
    highlight = aws_sqs_queue.highlight_tasks.name
  }
}

output "queue_prefix" {
  description = "Queue name prefix used for all queues"
  value       = "${var.name_prefix}-tasks"
}
