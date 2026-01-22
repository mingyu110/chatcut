# =============================================================================
# Video Highlight System - Root Outputs
# =============================================================================

# -----------------------------------------------------------------------------
# VPC Outputs
# -----------------------------------------------------------------------------

output "vpc_id" {
  description = "ID of the VPC"
  value       = module.vpc.vpc_id
}

output "vpc_cidr" {
  description = "CIDR block of the VPC"
  value       = module.vpc.vpc_cidr
}

output "public_subnet_ids" {
  description = "IDs of the public subnets"
  value       = module.vpc.public_subnet_ids
}

output "private_subnet_ids" {
  description = "IDs of the private subnets"
  value       = module.vpc.private_subnet_ids
}

# -----------------------------------------------------------------------------
# DynamoDB Outputs
# -----------------------------------------------------------------------------

output "dynamodb_table_names" {
  description = "Map of all DynamoDB table names"
  value       = module.dynamodb.all_table_names_map
}

output "dynamodb_table_arns" {
  description = "Map of all DynamoDB table ARNs"
  value       = module.dynamodb.all_table_arns_map
}

output "videos_table_name" {
  description = "Name of the Videos table"
  value       = module.dynamodb.videos_table_name
}

output "highlight_tasks_table_name" {
  description = "Name of the HighlightTasks table"
  value       = module.dynamodb.highlight_tasks_table_name
}

output "tenants_table_name" {
  description = "Name of the Tenants table"
  value       = module.dynamodb.tenants_table_name
}

# -----------------------------------------------------------------------------
# S3 Outputs
# -----------------------------------------------------------------------------

output "s3_bucket_name" {
  description = "Name of the S3 bucket for video storage"
  value       = module.s3.bucket_name
}

output "s3_bucket_arn" {
  description = "ARN of the S3 bucket"
  value       = module.s3.bucket_arn
}

output "s3_bucket_domain_name" {
  description = "Domain name of the S3 bucket"
  value       = module.s3.bucket_domain_name
}

# -----------------------------------------------------------------------------
# IAM Outputs
# -----------------------------------------------------------------------------

output "lambda_execution_role_arn" {
  description = "ARN of the Lambda execution role"
  value       = module.iam.lambda_execution_role_arn
}

output "lambda_execution_role_name" {
  description = "Name of the Lambda execution role"
  value       = module.iam.lambda_execution_role_name
}

# -----------------------------------------------------------------------------
# Lambda Outputs
# -----------------------------------------------------------------------------

output "lambda_function_names" {
  description = "Map of all Lambda function names"
  value       = module.lambda.all_function_names_map
}

output "lambda_function_arns" {
  description = "Map of all Lambda function ARNs"
  value       = module.lambda.all_function_arns_map
}

output "highlight_handler_arn" {
  description = "ARN of the Highlight Handler Lambda function"
  value       = module.lambda.highlight_handler_function_arn
}

# -----------------------------------------------------------------------------
# ECR Outputs
# -----------------------------------------------------------------------------

output "ecr_repository_url" {
  description = "URL of the ECR repository"
  value       = module.ecr.repository_url
}

output "ecr_repository_arn" {
  description = "ARN of the ECR repository"
  value       = module.ecr.repository_arn
}

# -----------------------------------------------------------------------------
# Fargate Outputs
# -----------------------------------------------------------------------------

output "ecs_cluster_id" {
  description = "ID of the ECS cluster"
  value       = module.fargate.cluster_id
}

output "ecs_cluster_arn" {
  description = "ARN of the ECS cluster"
  value       = module.fargate.cluster_arn
}

output "ecs_service_name" {
  description = "Name of the ECS service"
  value       = module.fargate.service_name
}

output "fargate_log_group" {
  description = "Name of the Fargate CloudWatch log group"
  value       = module.fargate.log_group_name
}

# -----------------------------------------------------------------------------
# SQS Outputs
# -----------------------------------------------------------------------------

output "sqs_highlight_queue_url" {
  description = "URL of the highlight tasks FIFO queue"
  value       = module.sqs.highlight_queue_url
}

output "sqs_highlight_queue_arn" {
  description = "ARN of the highlight tasks FIFO queue"
  value       = module.sqs.highlight_queue_arn
}

output "sqs_all_queue_urls" {
  description = "Map of all SQS queue URLs by priority"
  value       = module.sqs.all_queue_urls
}

output "sqs_all_queue_arns" {
  description = "List of all SQS queue ARNs"
  value       = module.sqs.all_queue_arns
}

# -----------------------------------------------------------------------------
# Cognito Outputs
# -----------------------------------------------------------------------------

output "cognito_user_pool_id" {
  description = "Cognito User Pool ID"
  value       = module.cognito.user_pool_id
}

output "cognito_user_pool_arn" {
  description = "Cognito User Pool ARN"
  value       = module.cognito.user_pool_arn
}

output "cognito_client_id" {
  description = "Cognito App Client ID"
  value       = module.cognito.client_id
}

output "cognito_jwks_uri" {
  description = "JWKS URI for token verification"
  value       = module.cognito.jwks_uri
}

output "cognito_issuer" {
  description = "Token issuer URL"
  value       = module.cognito.issuer
}

# -----------------------------------------------------------------------------
# API Gateway Outputs
# -----------------------------------------------------------------------------

output "api_gateway_endpoint" {
  description = "API Gateway endpoint URL"
  value       = module.api_gateway.api_endpoint
}

output "api_gateway_id" {
  description = "API Gateway ID"
  value       = module.api_gateway.api_id
}

output "api_gateway_arn" {
  description = "API Gateway ARN"
  value       = module.api_gateway.api_arn
}

output "api_gateway_stage_name" {
  description = "API Gateway stage name"
  value       = module.api_gateway.stage_name
}

output "api_gateway_log_group" {
  description = "API Gateway CloudWatch log group name"
  value       = module.api_gateway.log_group_name
}

output "frontend_config" {
  description = "Configuration values for frontend application"
  value       = module.api_gateway.frontend_config
}

# -----------------------------------------------------------------------------
# CloudWatch Outputs
# -----------------------------------------------------------------------------

output "cloudwatch_log_groups" {
  description = "Map of CloudWatch log group names"
  value       = module.cloudwatch.log_group_names
}

output "cloudwatch_dashboard_name" {
  description = "Name of the CloudWatch dashboard"
  value       = module.cloudwatch.dashboard_name
}

# -----------------------------------------------------------------------------
# Deployment Commands
# -----------------------------------------------------------------------------

output "docker_build_command" {
  description = "Command to build and push Docker image"
  value       = <<-EOT
    # Build Docker image
    docker build -t ${module.ecr.repository_name} -f infrastructure/docker/highlight-worker/Dockerfile .

    # Login to ECR
    aws ecr get-login-password --region ${var.aws_region} | docker login --username AWS --password-stdin ${module.ecr.repository_url}

    # Tag and push
    docker tag ${module.ecr.repository_name}:latest ${module.ecr.repository_url}:latest
    docker push ${module.ecr.repository_url}:latest

    # Update ECS service
    aws ecs update-service --cluster ${module.fargate.cluster_id} --service ${module.fargate.service_name} --force-new-deployment
  EOT
}
