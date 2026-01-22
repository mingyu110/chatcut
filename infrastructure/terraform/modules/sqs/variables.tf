# =============================================================================
# SQS Module - Variables
# =============================================================================

variable "environment" {
  description = "Environment name (Development, Staging, Production)"
  type        = string
}

variable "name_prefix" {
  description = "Prefix for resource names"
  type        = string
  default     = "chatcut"
}

variable "kms_key_arn" {
  description = "ARN of KMS key for encryption (optional)"
  type        = string
  default     = null
}

# -----------------------------------------------------------------------------
# Queue Configuration
# -----------------------------------------------------------------------------

variable "visibility_timeout_seconds" {
  description = "Visibility timeout for messages (should match Lambda timeout)"
  type        = number
  default     = 900  # 15 minutes - matches Lambda max timeout
}

variable "message_retention_seconds" {
  description = "Message retention period in seconds"
  type        = number
  default     = 86400  # 24 hours
}

variable "dlq_message_retention_seconds" {
  description = "Dead letter queue message retention period in seconds"
  type        = number
  default     = 1209600  # 14 days
}

variable "max_receive_count" {
  description = "Maximum number of receives before moving to DLQ"
  type        = number
  default     = 3
}

variable "content_based_deduplication" {
  description = "Enable content-based deduplication for FIFO queues"
  type        = bool
  default     = true
}
