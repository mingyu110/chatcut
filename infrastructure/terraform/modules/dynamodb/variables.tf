# =============================================================================
# DynamoDB Module - Variables
# =============================================================================

variable "environment" {
  description = "Environment name"
  type        = string
}

variable "table_prefix" {
  description = "Prefix for table names"
  type        = string
  default     = ""
}

variable "kms_key_arn" {
  description = "ARN of KMS key for encryption"
  type        = string
  default     = null
}
