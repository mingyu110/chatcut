# =============================================================================
# Lambda Module - Function Definitions
# =============================================================================

data "aws_region" "current" {}

# -----------------------------------------------------------------------------
# Upload Handler Lambda Function
# -----------------------------------------------------------------------------

resource "aws_lambda_function" "upload_handler" {
  function_name = "${var.name_prefix}-upload-handler"
  description   = "Upload handler for POST /api/v1/videos/upload"

  runtime       = "python3.11"
  handler       = "src.api.upload_handler.lambda_handler"
  architectures = ["arm64"]

  timeout     = 30
  memory_size = 256

  role = var.lambda_execution_role_arn

  environment {
    variables = {
      VIDEOS_TABLE_NAME    = var.videos_table_name
      TENANTS_TABLE_NAME   = var.tenants_table_name
      VIDEO_BUCKET_NAME    = var.s3_bucket_name
      COGNITO_USER_POOL_ID = var.cognito_user_pool_id
      COGNITO_CLIENT_ID    = var.cognito_client_id
      ENVIRONMENT          = var.environment
    }
  }

  filename         = var.lambda_deployment_package
  source_code_hash = var.lambda_source_code_hash != "" ? var.lambda_source_code_hash : null

  tags = {
    Name     = "${var.name_prefix}-upload-handler"
    Function = "upload-handler"
  }
}

# -----------------------------------------------------------------------------
# Render Handler Lambda Function
# -----------------------------------------------------------------------------

resource "aws_lambda_function" "render_handler" {
  function_name = "${var.name_prefix}-render-handler"
  description   = "Render handler for Remotion Lambda highlight rendering"

  runtime       = "python3.11"
  handler       = "src.api.render_highlight_handler.lambda_handler"
  architectures = ["arm64"]

  timeout     = 60
  memory_size = 512

  role = var.lambda_execution_role_arn

  environment {
    variables = {
      VIDEOS_TABLE_NAME      = var.videos_table_name
      SCENES_TABLE_NAME      = var.scenes_table_name
      RENDER_JOBS_TABLE_NAME = var.render_jobs_table_name
      TENANTS_TABLE_NAME     = var.tenants_table_name
      REMOTION_FUNCTION_NAME = var.remotion_function_name
      REMOTION_SERVE_URL     = var.remotion_serve_url
      COGNITO_USER_POOL_ID   = var.cognito_user_pool_id
      COGNITO_CLIENT_ID      = var.cognito_client_id
      ENVIRONMENT            = var.environment
    }
  }

  filename         = var.lambda_deployment_package
  source_code_hash = var.lambda_source_code_hash != "" ? var.lambda_source_code_hash : null

  tags = {
    Name     = "${var.name_prefix}-render-handler"
    Function = "render-handler"
  }
}

# -----------------------------------------------------------------------------
# Status Handler Lambda Function (Video CRUD operations)
# -----------------------------------------------------------------------------

resource "aws_lambda_function" "status_handler" {
  function_name = "${var.name_prefix}-status-handler"
  description   = "Video handler for GET /videos, GET /videos/{id}, DELETE /videos/{id}"

  runtime       = "python3.11"
  handler       = "src.api.video_handler.lambda_handler"
  architectures = ["arm64"]

  timeout     = 30
  memory_size = 256

  role = var.lambda_execution_role_arn

  environment {
    variables = {
      VIDEOS_TABLE_NAME    = var.videos_table_name
      VIDEO_BUCKET_NAME    = var.s3_bucket_name
      TENANTS_TABLE_NAME   = var.tenants_table_name
      COGNITO_USER_POOL_ID = var.cognito_user_pool_id
      COGNITO_CLIENT_ID    = var.cognito_client_id
      ENVIRONMENT          = var.environment
    }
  }

  filename         = var.lambda_deployment_package
  source_code_hash = var.lambda_source_code_hash != "" ? var.lambda_source_code_hash : null

  tags = {
    Name     = "${var.name_prefix}-status-handler"
    Function = "video-handler"
  }
}

# -----------------------------------------------------------------------------
# Highlight Handler Lambda Function
# -----------------------------------------------------------------------------

resource "aws_lambda_function" "highlight_handler" {
  function_name = "${var.name_prefix}-highlight-handler"
  description   = "Highlight handler for POST /api/v1/videos/{video_id}/generate-highlights"

  runtime       = "python3.11"
  handler       = "src.api.highlight_handler.lambda_handler"
  architectures = ["arm64"]

  timeout     = 30    # Quick response - just submits to SQS
  memory_size = 256   # Minimal memory for task submission

  role = var.lambda_execution_role_arn

  environment {
    variables = {
      VIDEOS_TABLE_NAME          = var.videos_table_name
      HIGHLIGHT_TASKS_TABLE_NAME = var.highlight_tasks_table_name
      TENANTS_TABLE_NAME         = var.tenants_table_name
      SQS_HIGHLIGHT_QUEUE_URL    = var.sqs_highlight_queue_url
      COGNITO_USER_POOL_ID       = var.cognito_user_pool_id
      COGNITO_CLIENT_ID          = var.cognito_client_id
      ENVIRONMENT                = var.environment
    }
  }

  filename         = var.lambda_deployment_package
  source_code_hash = var.lambda_source_code_hash != "" ? var.lambda_source_code_hash : null

  tags = {
    Name     = "${var.name_prefix}-highlight-handler"
    Function = "highlight-handler"
  }
}
