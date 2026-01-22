# =============================================================================
# Video Highlight System - Root Variables
# =============================================================================

# -----------------------------------------------------------------------------
# General Configuration
# -----------------------------------------------------------------------------

variable "aws_region" {
  description = "AWS region for all resources"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Environment name (Development, Staging, Production)"
  type        = string
  default     = "Production"

  validation {
    condition     = contains(["Development", "Staging", "Production"], var.environment)
    error_message = "Environment must be Development, Staging, or Production."
  }
}

variable "name_prefix" {
  description = "Prefix for resource names"
  type        = string
  default     = "video-highlight"
}

variable "table_prefix" {
  description = "Prefix for DynamoDB table names"
  type        = string
  default     = ""
}

variable "bucket_prefix" {
  description = "Prefix for S3 bucket name"
  type        = string
  default     = "video-preanalysis"
}

# -----------------------------------------------------------------------------
# Security Configuration
# -----------------------------------------------------------------------------

variable "kms_key_arn" {
  description = "ARN of KMS key for encryption (optional, uses AWS managed key if not provided)"
  type        = string
  default     = null
}

# -----------------------------------------------------------------------------
# S3 Configuration
# -----------------------------------------------------------------------------

variable "s3_force_destroy" {
  description = "Allow destruction of S3 bucket with objects (use with caution)"
  type        = bool
  default     = false
}

# -----------------------------------------------------------------------------
# Lambda Configuration
# -----------------------------------------------------------------------------

variable "lambda_deployment_package" {
  description = "Path to the Lambda deployment package (ZIP file)"
  type        = string
  default     = "lambda_placeholder.zip"
}

variable "lambda_source_code_hash" {
  description = "Base64-encoded SHA256 hash of the Lambda deployment package"
  type        = string
  default     = ""
}

variable "remotion_function_name" {
  description = "Name of the Remotion Lambda function for video rendering"
  type        = string
  default     = "remotion-render-4-0-405-mem3008mb-disk2048mb-900sec"
}

# -----------------------------------------------------------------------------
# CloudWatch Configuration
# -----------------------------------------------------------------------------

variable "enable_cloudwatch_alarms" {
  description = "Enable CloudWatch alarms for monitoring"
  type        = bool
  default     = true
}

variable "alarm_sns_topic_arn" {
  description = "SNS topic ARN for CloudWatch alarm notifications"
  type        = string
  default     = ""
}

# -----------------------------------------------------------------------------
# SQS Configuration
# -----------------------------------------------------------------------------

variable "sqs_queue_prefix" {
  description = "Prefix for SQS queue names"
  type        = string
  default     = "chatcut"
}

variable "sqs_visibility_timeout" {
  description = "Visibility timeout for SQS messages in seconds (should match Lambda timeout)"
  type        = number
  default     = 900  # 15 minutes
}

variable "sqs_message_retention" {
  description = "Message retention period for main queues in seconds"
  type        = number
  default     = 86400  # 24 hours
}

variable "sqs_dlq_message_retention" {
  description = "Message retention period for dead letter queue in seconds"
  type        = number
  default     = 1209600  # 14 days
}

variable "sqs_max_receive_count" {
  description = "Maximum number of receives before moving message to DLQ"
  type        = number
  default     = 3
}

# -----------------------------------------------------------------------------
# Cognito Configuration
# -----------------------------------------------------------------------------

variable "cognito_access_token_validity_hours" {
  description = "Access token validity in hours"
  type        = number
  default     = 1
}

variable "cognito_id_token_validity_hours" {
  description = "ID token validity in hours"
  type        = number
  default     = 1
}

variable "cognito_refresh_token_validity_days" {
  description = "Refresh token validity in days"
  type        = number
  default     = 30
}

variable "cognito_mfa_configuration" {
  description = "MFA configuration: OFF, ON, or OPTIONAL"
  type        = string
  default     = "OFF"
}

variable "cognito_advanced_security_mode" {
  description = "Advanced security mode: OFF, AUDIT, or ENFORCED"
  type        = string
  default     = "OFF"
}

variable "cognito_enable_oauth" {
  description = "Enable OAuth flows for Cognito"
  type        = bool
  default     = false
}

variable "cognito_callback_urls" {
  description = "Callback URLs for OAuth"
  type        = list(string)
  default     = ["http://localhost:3000/callback"]
}

variable "cognito_logout_urls" {
  description = "Logout URLs for OAuth"
  type        = list(string)
  default     = ["http://localhost:3000/logout"]
}

variable "cognito_create_domain" {
  description = "Create Cognito domain for hosted UI"
  type        = bool
  default     = false
}

variable "cognito_domain_prefix" {
  description = "Domain prefix for Cognito hosted UI"
  type        = string
  default     = ""
}

variable "cognito_pre_signup_lambda_arn" {
  description = "ARN of Lambda function for pre-signup trigger"
  type        = string
  default     = ""
}

variable "cognito_post_confirmation_lambda_arn" {
  description = "ARN of Lambda function for post-confirmation trigger"
  type        = string
  default     = ""
}

# -----------------------------------------------------------------------------
# API Gateway Configuration
# -----------------------------------------------------------------------------

variable "api_gateway_cors_allowed_origins" {
  description = "List of allowed origins for CORS"
  type        = list(string)
  default     = [
    "http://localhost:3000",
    "http://localhost:5173",
    "http://localhost:5174",
    "http://localhost:5175",
    "http://localhost:5176",
    "http://localhost:5177",
    "http://localhost:5178",
    "http://localhost:8080",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
    "http://127.0.0.1:5175",
    "http://127.0.0.1:5176",
    "http://127.0.0.1:5177",
    "http://127.0.0.1:5178",
    "http://127.0.0.1:8080"
  ]
}

variable "api_gateway_throttling_burst_limit" {
  description = "Throttling burst limit for API Gateway"
  type        = number
  default     = 1000
}

variable "api_gateway_throttling_rate_limit" {
  description = "Throttling rate limit for API Gateway (requests per second)"
  type        = number
  default     = 500
}

variable "api_gateway_log_retention_days" {
  description = "Number of days to retain API Gateway logs"
  type        = number
  default     = 30
}

# -----------------------------------------------------------------------------
# VPC Configuration
# -----------------------------------------------------------------------------

variable "vpc_cidr" {
  description = "CIDR block for the VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "az_count" {
  description = "Number of availability zones to use"
  type        = number
  default     = 2
}

variable "enable_nat_gateway" {
  description = "Enable NAT Gateway for private subnets (required for Fargate in private subnets)"
  type        = bool
  default     = true
}

variable "single_nat_gateway" {
  description = "Use a single NAT Gateway for all AZs (cost saving for non-production)"
  type        = bool
  default     = true
}

variable "enable_vpc_endpoints" {
  description = "Enable VPC endpoints for AWS services (S3, DynamoDB, ECR, etc.)"
  type        = bool
  default     = true
}

# -----------------------------------------------------------------------------
# Fargate Configuration
# -----------------------------------------------------------------------------

variable "fargate_use_public_subnets" {
  description = "Run Fargate tasks in public subnets (simpler setup, no NAT required)"
  type        = bool
  default     = true
}

variable "fargate_container_image" {
  description = "Docker image for the Fargate container (leave empty to use ECR)"
  type        = string
  default     = ""
}

variable "fargate_task_cpu" {
  description = "CPU units for Fargate task (256, 512, 1024, 2048, 4096)"
  type        = number
  default     = 1024
}

variable "fargate_task_memory" {
  description = "Memory (MB) for Fargate task"
  type        = number
  default     = 2048
}

variable "fargate_desired_count" {
  description = "Desired number of Fargate tasks"
  type        = number
  default     = 1
}

variable "fargate_min_capacity" {
  description = "Minimum number of Fargate tasks for auto-scaling (keep at 1 for instant task processing)"
  type        = number
  default     = 1
}

variable "fargate_max_capacity" {
  description = "Maximum number of Fargate tasks for auto-scaling"
  type        = number
  default     = 10
}

variable "fargate_log_retention_days" {
  description = "Number of days to retain Fargate logs"
  type        = number
  default     = 30
}
