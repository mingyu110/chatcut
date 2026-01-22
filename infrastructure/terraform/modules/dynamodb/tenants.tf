# =============================================================================
# DynamoDB Module - Multi-Tenant Tables
# =============================================================================

# -----------------------------------------------------------------------------
# Tenants Table - Stores tenant information and configuration
# -----------------------------------------------------------------------------

resource "aws_dynamodb_table" "tenants" {
  name           = "${var.table_prefix}Tenants"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "tenant_id"
  stream_enabled = true
  stream_view_type = "NEW_AND_OLD_IMAGES"

  attribute {
    name = "tenant_id"
    type = "S"
  }

  attribute {
    name = "tier"
    type = "S"
  }

  attribute {
    name = "created_at"
    type = "S"
  }

  global_secondary_index {
    name            = "tier-created_at-index"
    hash_key        = "tier"
    range_key       = "created_at"
    projection_type = "ALL"
  }

  point_in_time_recovery {
    enabled = true
  }

  dynamic "server_side_encryption" {
    for_each = var.kms_key_arn != null ? [1] : []
    content {
      enabled     = true
      kms_key_arn = var.kms_key_arn
    }
  }

  tags = {
    Name = "${var.table_prefix}Tenants"
  }
}

# -----------------------------------------------------------------------------
# TenantUsage Table - Stores tenant daily usage statistics
# -----------------------------------------------------------------------------

resource "aws_dynamodb_table" "tenant_usage" {
  name           = "${var.table_prefix}TenantUsage"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "tenant_id"
  range_key      = "date"
  stream_enabled = true
  stream_view_type = "NEW_AND_OLD_IMAGES"

  attribute {
    name = "tenant_id"
    type = "S"
  }

  attribute {
    name = "date"
    type = "S"
  }

  # TTL configuration for 90 days retention
  ttl {
    attribute_name = "ttl"
    enabled        = true
  }

  point_in_time_recovery {
    enabled = true
  }

  dynamic "server_side_encryption" {
    for_each = var.kms_key_arn != null ? [1] : []
    content {
      enabled     = true
      kms_key_arn = var.kms_key_arn
    }
  }

  tags = {
    Name = "${var.table_prefix}TenantUsage"
  }
}

# -----------------------------------------------------------------------------
# TaskQueue Table - Stores task queue information
# Schema per design document:
#   - task_id (PK): Task unique identifier
#   - tenant_id: Tenant ID for multi-tenant isolation
#   - user_id: User ID who created the task
#   - task_type: Type of task (pre_analysis, render)
#   - resource_id: Associated resource ID (video_id, etc.)
#   - status: Task status (queued, processing, completed, failed)
#   - priority: Task priority (high, standard, low)
#   - progress: Progress percentage (0-100)
#   - retry_count: Number of retry attempts
#   - last_error: Last error message
#   - result: Task result data (Map)
#   - queued_at: Time when task was queued
#   - started_at: Time when task started processing
#   - completed_at: Time when task completed
#   - ttl: TTL timestamp for automatic deletion (7 days)
# -----------------------------------------------------------------------------

resource "aws_dynamodb_table" "task_queue" {
  name           = "${var.table_prefix}TaskQueue"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "task_id"
  stream_enabled = true
  stream_view_type = "NEW_AND_OLD_IMAGES"

  attribute {
    name = "task_id"
    type = "S"
  }

  attribute {
    name = "tenant_id"
    type = "S"
  }

  attribute {
    name = "status"
    type = "S"
  }

  attribute {
    name = "queued_at"
    type = "S"
  }

  attribute {
    name = "resource_id"
    type = "S"
  }

  # GSI: Query tasks by tenant, sorted by queue time
  global_secondary_index {
    name            = "tenant_id-queued_at-index"
    hash_key        = "tenant_id"
    range_key       = "queued_at"
    projection_type = "ALL"
  }

  # GSI: Query tasks by status, sorted by queue time
  global_secondary_index {
    name            = "status-queued_at-index"
    hash_key        = "status"
    range_key       = "queued_at"
    projection_type = "ALL"
  }

  # GSI: Query tasks by resource ID (e.g., find all tasks for a video)
  global_secondary_index {
    name            = "resource_id-index"
    hash_key        = "resource_id"
    projection_type = "ALL"
  }

  # TTL configuration for 7 days retention
  ttl {
    attribute_name = "ttl"
    enabled        = true
  }

  point_in_time_recovery {
    enabled = true
  }

  dynamic "server_side_encryption" {
    for_each = var.kms_key_arn != null ? [1] : []
    content {
      enabled     = true
      kms_key_arn = var.kms_key_arn
    }
  }

  tags = {
    Name = "${var.table_prefix}TaskQueue"
  }
}
