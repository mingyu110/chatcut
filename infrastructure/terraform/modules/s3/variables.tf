# =============================================================================
# S3 Module - Variables
# =============================================================================

variable "environment" {
  description = "Environment name"
  type        = string
}

variable "bucket_prefix" {
  description = "Prefix for bucket name"
  type        = string
}

variable "account_id" {
  description = "AWS Account ID"
  type        = string
}

variable "force_destroy" {
  description = "Allow destruction of bucket with objects"
  type        = bool
  default     = false
}

variable "kms_key_arn" {
  description = "ARN of KMS key for encryption"
  type        = string
  default     = null
}

variable "pre_analysis_trigger_lambda_arn" {
  description = "ARN of the Pre-Analysis Trigger Lambda function for S3 event notifications"
  type        = string
  default     = ""
}
