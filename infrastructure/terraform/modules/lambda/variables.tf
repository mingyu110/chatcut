# =============================================================================
# Lambda Module - Variables
# =============================================================================

variable "environment" {
  description = "Environment name"
  type        = string
}

variable "name_prefix" {
  description = "Prefix for resource names"
  type        = string
}

variable "lambda_execution_role_arn" {
  description = "ARN of the Lambda execution role"
  type        = string
}

# DynamoDB Table Names
variable "videos_table_name" {
  description = "Name of the Videos table"
  type        = string
}

variable "scenes_table_name" {
  description = "Name of the Scenes table"
  type        = string
}

variable "query_templates_table_name" {
  description = "Name of the QueryTemplates table"
  type        = string
}

variable "render_jobs_table_name" {
  description = "Name of the RenderJobs table"
  type        = string
}

variable "tenants_table_name" {
  description = "Name of the Tenants table"
  type        = string
}

variable "tenant_usage_table_name" {
  description = "Name of the TenantUsage table"
  type        = string
}

variable "task_queue_table_name" {
  description = "Name of the TaskQueue table"
  type        = string
}

variable "highlight_tasks_table_name" {
  description = "Name of the HighlightTasks table"
  type        = string
}

# S3 Configuration
variable "s3_bucket_name" {
  description = "Name of the S3 bucket"
  type        = string
}

# Lambda Configuration
variable "lambda_deployment_package" {
  description = "Path to the Lambda deployment package"
  type        = string
  default     = "lambda_placeholder.zip"
}

variable "lambda_source_code_hash" {
  description = "Base64-encoded SHA256 hash of the deployment package"
  type        = string
  default     = ""
}

variable "remotion_function_name" {
  description = "Name of the Remotion Lambda function"
  type        = string
  default     = "remotion-render-4-0-405-mem3008mb-disk2048mb-900sec"
}

variable "remotion_serve_url" {
  description = "URL of the Remotion site"
  type        = string
  default     = "https://remotionlambda-useast1-ut56s6bsgo.s3.us-east-1.amazonaws.com/sites/chatcut/index.html"
}

variable "sqs_queue_prefix" {
  description = "Prefix for SQS queue names"
  type        = string
  default     = "chatcut-tasks"
}

variable "sqs_high_queue_url" {
  description = "URL of the high priority SQS queue"
  type        = string
}

variable "sqs_standard_queue_url" {
  description = "URL of the standard priority SQS queue"
  type        = string
}

variable "sqs_low_queue_url" {
  description = "URL of the low priority SQS queue"
  type        = string
}

variable "sqs_highlight_queue_url" {
  description = "URL of the highlight tasks SQS queue"
  type        = string
}

# Cognito Configuration
variable "cognito_user_pool_id" {
  description = "Cognito User Pool ID for authentication"
  type        = string
}

variable "cognito_client_id" {
  description = "Cognito Client ID for authentication"
  type        = string
}
