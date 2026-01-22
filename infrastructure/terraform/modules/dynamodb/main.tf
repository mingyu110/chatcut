# =============================================================================
# DynamoDB Module - Main Configuration
# =============================================================================

# -----------------------------------------------------------------------------
# Videos Table - Stores video metadata and pre-analysis status
# -----------------------------------------------------------------------------

resource "aws_dynamodb_table" "videos" {
  name           = "${var.table_prefix}Videos"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "video_id"
  stream_enabled = true
  stream_view_type = "NEW_AND_OLD_IMAGES"

  attribute {
    name = "video_id"
    type = "S"
  }

  attribute {
    name = "status"
    type = "S"
  }

  attribute {
    name = "upload_time"
    type = "S"
  }

  attribute {
    name = "tenant_id"
    type = "S"
  }

  global_secondary_index {
    name            = "status-upload_time-index"
    hash_key        = "status"
    range_key       = "upload_time"
    projection_type = "ALL"
  }

  global_secondary_index {
    name            = "tenant_id-upload_time-index"
    hash_key        = "tenant_id"
    range_key       = "upload_time"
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
    Name = "${var.table_prefix}Videos"
  }
}

# -----------------------------------------------------------------------------
# Scenes Table - Stores scene index with detailed features
# -----------------------------------------------------------------------------

resource "aws_dynamodb_table" "scenes" {
  name           = "${var.table_prefix}Scenes"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "scene_id"
  stream_enabled = true
  stream_view_type = "NEW_AND_OLD_IMAGES"

  attribute {
    name = "scene_id"
    type = "S"
  }

  attribute {
    name = "video_id"
    type = "S"
  }

  attribute {
    name = "start_time"
    type = "N"
  }

  attribute {
    name = "tenant_id"
    type = "S"
  }

  global_secondary_index {
    name            = "video_id-start_time-index"
    hash_key        = "video_id"
    range_key       = "start_time"
    projection_type = "ALL"
  }

  global_secondary_index {
    name            = "tenant_id-video_id-index"
    hash_key        = "tenant_id"
    range_key       = "video_id"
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
    Name = "${var.table_prefix}Scenes"
  }
}

# -----------------------------------------------------------------------------
# QueryTemplates Table - Stores user-defined query templates
# -----------------------------------------------------------------------------

resource "aws_dynamodb_table" "query_templates" {
  name           = "${var.table_prefix}QueryTemplates"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "template_id"
  stream_enabled = true
  stream_view_type = "NEW_AND_OLD_IMAGES"

  attribute {
    name = "template_id"
    type = "S"
  }

  attribute {
    name = "user_id"
    type = "S"
  }

  attribute {
    name = "created_at"
    type = "S"
  }

  global_secondary_index {
    name            = "user_id-created_at-index"
    hash_key        = "user_id"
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
    Name = "${var.table_prefix}QueryTemplates"
  }
}

# -----------------------------------------------------------------------------
# RenderJobs Table - Stores render task information
# -----------------------------------------------------------------------------

resource "aws_dynamodb_table" "render_jobs" {
  name           = "${var.table_prefix}RenderJobs"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "job_id"
  stream_enabled = true
  stream_view_type = "NEW_AND_OLD_IMAGES"

  attribute {
    name = "job_id"
    type = "S"
  }

  attribute {
    name = "video_id"
    type = "S"
  }

  attribute {
    name = "status"
    type = "S"
  }

  attribute {
    name = "created_at"
    type = "S"
  }

  attribute {
    name = "tenant_id"
    type = "S"
  }

  global_secondary_index {
    name            = "video_id-created_at-index"
    hash_key        = "video_id"
    range_key       = "created_at"
    projection_type = "ALL"
  }

  global_secondary_index {
    name            = "status-created_at-index"
    hash_key        = "status"
    range_key       = "created_at"
    projection_type = "ALL"
  }

  global_secondary_index {
    name            = "tenant_id-created_at-index"
    hash_key        = "tenant_id"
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
    Name = "${var.table_prefix}RenderJobs"
  }
}


# -----------------------------------------------------------------------------
# ConcurrentCounters Table - Stores atomic concurrent task counters
# Schema per design document:
#   - tenant_id (PK): Tenant ID or 'global' for global counters
#   - task_type (SK): Task type ('pre_analysis', 'render', 'all')
#   - count: Current concurrent task count (Number)
#   - updated_at: Last update timestamp
# -----------------------------------------------------------------------------

resource "aws_dynamodb_table" "concurrent_counters" {
  name           = "${var.table_prefix}ConcurrentCounters"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "tenant_id"
  range_key      = "task_type"
  stream_enabled = true
  stream_view_type = "NEW_AND_OLD_IMAGES"

  attribute {
    name = "tenant_id"
    type = "S"
  }

  attribute {
    name = "task_type"
    type = "S"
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
    Name = "${var.table_prefix}ConcurrentCounters"
  }
}

# -----------------------------------------------------------------------------
# HighlightTasks Table - Stores highlight analysis task status and progress
# -----------------------------------------------------------------------------

resource "aws_dynamodb_table" "highlight_tasks" {
  name           = "${var.table_prefix}HighlightTasks"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "task_id"
  stream_enabled = true
  stream_view_type = "NEW_AND_OLD_IMAGES"

  attribute {
    name = "task_id"
    type = "S"
  }

  attribute {
    name = "video_id"
    type = "S"
  }

  attribute {
    name = "created_at"
    type = "S"
  }

  attribute {
    name = "status"
    type = "S"
  }

  global_secondary_index {
    name            = "video_id-created_at-index"
    hash_key        = "video_id"
    range_key       = "created_at"
    projection_type = "ALL"
  }

  global_secondary_index {
    name            = "status-created_at-index"
    hash_key        = "status"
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

  ttl {
    attribute_name = "ttl"
    enabled        = true
  }

  tags = {
    Name = "${var.table_prefix}HighlightTasks"
  }
}
