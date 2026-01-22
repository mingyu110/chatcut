# =============================================================================
# Fargate Module - Variables
# =============================================================================

variable "name_prefix" {
  description = "Prefix for resource names"
  type        = string
}

variable "environment" {
  description = "Environment name"
  type        = string
}

# -----------------------------------------------------------------------------
# Network Configuration
# -----------------------------------------------------------------------------

variable "vpc_id" {
  description = "VPC ID for the Fargate tasks"
  type        = string
}

variable "subnet_ids" {
  description = "Subnet IDs for the Fargate tasks"
  type        = list(string)
}

variable "assign_public_ip" {
  description = "Assign public IP to Fargate tasks"
  type        = bool
  default     = true
}

# -----------------------------------------------------------------------------
# Task Configuration
# -----------------------------------------------------------------------------

variable "container_image" {
  description = "Docker image URL for the container"
  type        = string
}

variable "task_cpu" {
  description = "CPU units for the task (256, 512, 1024, 2048, 4096)"
  type        = number
  default     = 1024
}

variable "task_memory" {
  description = "Memory (MB) for the task"
  type        = number
  default     = 2048
}

# -----------------------------------------------------------------------------
# Service Configuration
# -----------------------------------------------------------------------------

variable "desired_count" {
  description = "Desired number of tasks"
  type        = number
  default     = 1
}

variable "min_capacity" {
  description = "Minimum number of tasks for auto-scaling (keep at 1 for instant response)"
  type        = number
  default     = 1
}

variable "max_capacity" {
  description = "Maximum number of tasks for auto-scaling"
  type        = number
  default     = 10
}

# -----------------------------------------------------------------------------
# SQS Configuration
# -----------------------------------------------------------------------------

variable "sqs_queue_url" {
  description = "URL of the SQS queue"
  type        = string
}

variable "sqs_queue_arn" {
  description = "ARN of the SQS queue"
  type        = string
}

variable "sqs_queue_name" {
  description = "Name of the SQS queue (for CloudWatch metrics)"
  type        = string
}

# -----------------------------------------------------------------------------
# DynamoDB Configuration
# -----------------------------------------------------------------------------

variable "dynamodb_table_arns" {
  description = "ARNs of DynamoDB tables to access"
  type        = list(string)
}

variable "videos_table_name" {
  description = "Name of the Videos DynamoDB table"
  type        = string
}

variable "highlight_tasks_table_name" {
  description = "Name of the HighlightTasks DynamoDB table"
  type        = string
}

# -----------------------------------------------------------------------------
# S3 Configuration
# -----------------------------------------------------------------------------

variable "s3_bucket_arn" {
  description = "ARN of the S3 bucket"
  type        = string
}

# -----------------------------------------------------------------------------
# Logging Configuration
# -----------------------------------------------------------------------------

variable "log_retention_days" {
  description = "CloudWatch log retention in days"
  type        = number
  default     = 30
}

# -----------------------------------------------------------------------------
# Render Task Configuration
# -----------------------------------------------------------------------------

variable "render_container_image" {
  description = "Docker image URL for the render container"
  type        = string
  default     = ""
}

variable "render_task_cpu" {
  description = "CPU units for the render task (256, 512, 1024, 2048, 4096)"
  type        = number
  default     = 4096
}

variable "render_task_memory" {
  description = "Memory (MB) for the render task"
  type        = number
  default     = 8192
}

variable "render_jobs_table_name" {
  description = "Name of the RenderJobs DynamoDB table"
  type        = string
  default     = "RenderJobs"
}

variable "render_jobs_table_arn" {
  description = "ARN of the RenderJobs DynamoDB table"
  type        = string
  default     = ""
}
