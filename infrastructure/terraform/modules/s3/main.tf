# =============================================================================
# S3 Module - Video Storage Bucket
# =============================================================================

resource "aws_s3_bucket" "video_storage" {
  bucket        = "${var.bucket_prefix}-${lower(var.environment)}-${var.account_id}"
  force_destroy = var.force_destroy

  tags = {
    Name = "${var.bucket_prefix}-${lower(var.environment)}"
  }
}

# Versioning
resource "aws_s3_bucket_versioning" "video_storage" {
  bucket = aws_s3_bucket.video_storage.id
  versioning_configuration {
    status = "Enabled"
  }
}

# Encryption
resource "aws_s3_bucket_server_side_encryption_configuration" "video_storage" {
  bucket = aws_s3_bucket.video_storage.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = var.kms_key_arn != null ? "aws:kms" : "AES256"
      kms_master_key_id = var.kms_key_arn
    }
    bucket_key_enabled = true
  }
}

# Block Public Access
resource "aws_s3_bucket_public_access_block" "video_storage" {
  bucket = aws_s3_bucket.video_storage.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Lifecycle Rules
resource "aws_s3_bucket_lifecycle_configuration" "video_storage" {
  bucket = aws_s3_bucket.video_storage.id

  rule {
    id     = "transition-videos-to-ia"
    status = "Enabled"

    filter {
      prefix = "videos/"
    }

    transition {
      days          = 30
      storage_class = "STANDARD_IA"
    }

    transition {
      days          = 90
      storage_class = "GLACIER"
    }
  }

  rule {
    id     = "delete-old-keyframes"
    status = "Enabled"

    filter {
      prefix = "keyframes/"
    }

    expiration {
      days = 90
    }
  }

  rule {
    id     = "cleanup-incomplete-uploads"
    status = "Enabled"

    filter {
      prefix = ""
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

# CORS Configuration (for direct uploads)
resource "aws_s3_bucket_cors_configuration" "video_storage" {
  bucket = aws_s3_bucket.video_storage.id

  cors_rule {
    allowed_headers = ["*"]
    allowed_methods = ["GET", "PUT", "POST"]
    allowed_origins = ["*"]  # Restrict in production
    expose_headers  = ["ETag"]
    max_age_seconds = 3000
  }
}

# S3 Event Notification Configuration
# Triggers Pre-Analysis Trigger Lambda when videos are uploaded
resource "aws_s3_bucket_notification" "video_upload_notification" {
  count  = var.pre_analysis_trigger_lambda_arn != "" ? 1 : 0
  bucket = aws_s3_bucket.video_storage.id

  lambda_function {
    lambda_function_arn = var.pre_analysis_trigger_lambda_arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "videos/"
    filter_suffix       = ".mp4"
  }

  lambda_function {
    lambda_function_arn = var.pre_analysis_trigger_lambda_arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "videos/"
    filter_suffix       = ".mov"
  }

  lambda_function {
    lambda_function_arn = var.pre_analysis_trigger_lambda_arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "videos/"
    filter_suffix       = ".avi"
  }

  lambda_function {
    lambda_function_arn = var.pre_analysis_trigger_lambda_arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "videos/"
    filter_suffix       = ".mkv"
  }
}
