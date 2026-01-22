# =============================================================================
# SQS Module - Task Queue Infrastructure
# =============================================================================
# This module creates SQS FIFO queues for the multi-tenant task queue system.
# Queues are organized by priority level: high, standard, and low.
# =============================================================================

# -----------------------------------------------------------------------------
# Dead Letter Queue (shared by all priority queues)
# -----------------------------------------------------------------------------

resource "aws_sqs_queue" "tasks_dlq" {
  name                        = "${var.name_prefix}-tasks-dlq.fifo"
  fifo_queue                  = true
  content_based_deduplication = var.content_based_deduplication
  
  # DLQ has longer retention for investigation
  message_retention_seconds = var.dlq_message_retention_seconds
  
  # Encryption
  sqs_managed_sse_enabled = var.kms_key_arn == null ? true : null
  kms_master_key_id       = var.kms_key_arn

  tags = {
    Name        = "${var.name_prefix}-tasks-dlq"
    Environment = var.environment
    Purpose     = "Dead letter queue for failed tasks"
  }
}

# -----------------------------------------------------------------------------
# High Priority Queue
# For Enterprise and Premium tier tenants
# -----------------------------------------------------------------------------

resource "aws_sqs_queue" "tasks_high" {
  name                        = "${var.name_prefix}-tasks-high.fifo"
  fifo_queue                  = true
  content_based_deduplication = var.content_based_deduplication
  
  # Queue configuration
  visibility_timeout_seconds = var.visibility_timeout_seconds
  message_retention_seconds  = var.message_retention_seconds
  
  # Dead letter queue configuration
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.tasks_dlq.arn
    maxReceiveCount     = var.max_receive_count
  })
  
  # Encryption
  sqs_managed_sse_enabled = var.kms_key_arn == null ? true : null
  kms_master_key_id       = var.kms_key_arn

  tags = {
    Name        = "${var.name_prefix}-tasks-high"
    Environment = var.environment
    Priority    = "high"
    Purpose     = "High priority task queue for Enterprise/Premium tenants"
  }
}

# -----------------------------------------------------------------------------
# Standard Priority Queue
# For Basic tier tenants
# -----------------------------------------------------------------------------

resource "aws_sqs_queue" "tasks_standard" {
  name                        = "${var.name_prefix}-tasks-standard.fifo"
  fifo_queue                  = true
  content_based_deduplication = var.content_based_deduplication
  
  # Queue configuration
  visibility_timeout_seconds = var.visibility_timeout_seconds
  message_retention_seconds  = var.message_retention_seconds
  
  # Dead letter queue configuration
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.tasks_dlq.arn
    maxReceiveCount     = var.max_receive_count
  })
  
  # Encryption
  sqs_managed_sse_enabled = var.kms_key_arn == null ? true : null
  kms_master_key_id       = var.kms_key_arn

  tags = {
    Name        = "${var.name_prefix}-tasks-standard"
    Environment = var.environment
    Priority    = "standard"
    Purpose     = "Standard priority task queue for Basic tenants"
  }
}

# -----------------------------------------------------------------------------
# Low Priority Queue
# For Free tier tenants
# -----------------------------------------------------------------------------

resource "aws_sqs_queue" "tasks_low" {
  name                        = "${var.name_prefix}-tasks-low.fifo"
  fifo_queue                  = true
  content_based_deduplication = var.content_based_deduplication
  
  # Queue configuration
  visibility_timeout_seconds = var.visibility_timeout_seconds
  message_retention_seconds  = var.message_retention_seconds
  
  # Dead letter queue configuration
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.tasks_dlq.arn
    maxReceiveCount     = var.max_receive_count
  })
  
  # Encryption
  sqs_managed_sse_enabled = var.kms_key_arn == null ? true : null
  kms_master_key_id       = var.kms_key_arn

  tags = {
    Name        = "${var.name_prefix}-tasks-low"
    Environment = var.environment
    Priority    = "low"
    Purpose     = "Low priority task queue for Free tenants"
  }
}

# -----------------------------------------------------------------------------
# DLQ Redrive Allow Policy
# Allows the main queues to send messages to the DLQ
# -----------------------------------------------------------------------------

resource "aws_sqs_queue_redrive_allow_policy" "tasks_dlq_allow" {
  queue_url = aws_sqs_queue.tasks_dlq.id

  redrive_allow_policy = jsonencode({
    redrivePermission = "byQueue"
    sourceQueueArns = [
      aws_sqs_queue.tasks_high.arn,
      aws_sqs_queue.tasks_standard.arn,
      aws_sqs_queue.tasks_low.arn
    ]
  })
}

# Allow highlight tasks queue to use DLQ (applied after queue creation)
resource "aws_sqs_queue_redrive_allow_policy" "highlight_dlq_allow" {
  queue_url = aws_sqs_queue.tasks_dlq.id

  redrive_allow_policy = jsonencode({
    redrivePermission = "byQueue"
    sourceQueueArns = [
      aws_sqs_queue.tasks_high.arn,
      aws_sqs_queue.tasks_standard.arn,
      aws_sqs_queue.tasks_low.arn,
      aws_sqs_queue.highlight_tasks.arn
    ]
  })

  depends_on = [aws_sqs_queue.highlight_tasks]
}

# -----------------------------------------------------------------------------
# Highlight Tasks Queue
# For Nova VLM video highlight analysis tasks
# -----------------------------------------------------------------------------

resource "aws_sqs_queue" "highlight_tasks" {
  name                        = "${var.name_prefix}-highlight-tasks.fifo"
  fifo_queue                  = true
  content_based_deduplication = var.content_based_deduplication

  # Longer visibility timeout for video analysis (1 hour)
  visibility_timeout_seconds = 3600
  message_retention_seconds  = var.message_retention_seconds

  # Encryption
  sqs_managed_sse_enabled = var.kms_key_arn == null ? true : null
  kms_master_key_id       = var.kms_key_arn

  tags = {
    Name        = "${var.name_prefix}-highlight-tasks"
    Environment = var.environment
    Purpose     = "Queue for Nova VLM highlight analysis tasks"
  }
}

# Add redrive policy to highlight_tasks after DLQ allow policy is updated
resource "aws_sqs_queue_redrive_policy" "highlight_tasks" {
  queue_url = aws_sqs_queue.highlight_tasks.id
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.tasks_dlq.arn
    maxReceiveCount     = 3
  })

  depends_on = [aws_sqs_queue_redrive_allow_policy.highlight_dlq_allow]
}
