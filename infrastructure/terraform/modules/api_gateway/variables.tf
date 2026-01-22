# =============================================================================
# API Gateway Module - Variables
# =============================================================================

# -----------------------------------------------------------------------------
# General Configuration
# -----------------------------------------------------------------------------

variable "name_prefix" {
  description = "Prefix for resource names"
  type        = string
}

variable "environment" {
  description = "Environment name (Development, Staging, Production)"
  type        = string
}

# -----------------------------------------------------------------------------
# Cognito Configuration
# -----------------------------------------------------------------------------

variable "cognito_user_pool_id" {
  description = "Cognito User Pool ID for JWT authorization"
  type        = string
}

variable "cognito_client_id" {
  description = "Cognito App Client ID for JWT authorization"
  type        = string
}

variable "cognito_issuer" {
  description = "Cognito token issuer URL"
  type        = string
}

# -----------------------------------------------------------------------------
# Lambda Function ARNs (for integration)
# -----------------------------------------------------------------------------

variable "upload_handler_invoke_arn" {
  description = "Invoke ARN of the Upload Handler Lambda function"
  type        = string
}

variable "upload_handler_function_name" {
  description = "Name of the Upload Handler Lambda function"
  type        = string
}

variable "render_handler_invoke_arn" {
  description = "Invoke ARN of the Render Handler Lambda function"
  type        = string
}

variable "render_handler_function_name" {
  description = "Name of the Render Handler Lambda function"
  type        = string
}

variable "status_handler_invoke_arn" {
  description = "Invoke ARN of the Status Handler Lambda function"
  type        = string
}

variable "status_handler_function_name" {
  description = "Name of the Status Handler Lambda function"
  type        = string
}

variable "highlight_handler_invoke_arn" {
  description = "Invoke ARN of the Highlight Handler Lambda function"
  type        = string
}

variable "highlight_handler_function_name" {
  description = "Name of the Highlight Handler Lambda function"
  type        = string
}

# -----------------------------------------------------------------------------
# CORS Configuration
# -----------------------------------------------------------------------------

variable "cors_allowed_origins" {
  description = "List of allowed origins for CORS"
  type        = list(string)
  default     = ["http://localhost:3000", "http://localhost:5173", "http://127.0.0.1:5173"]
}

# -----------------------------------------------------------------------------
# Throttling Configuration
# -----------------------------------------------------------------------------

variable "throttling_burst_limit" {
  description = "Throttling burst limit for API Gateway"
  type        = number
  default     = 1000
}

variable "throttling_rate_limit" {
  description = "Throttling rate limit for API Gateway (requests per second)"
  type        = number
  default     = 500
}

# -----------------------------------------------------------------------------
# Logging Configuration
# -----------------------------------------------------------------------------

variable "log_retention_days" {
  description = "Number of days to retain API Gateway logs"
  type        = number
  default     = 30
}
