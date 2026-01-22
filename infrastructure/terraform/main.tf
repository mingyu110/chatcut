# =============================================================================
# Video Highlight System - Main Terraform Configuration
# =============================================================================
# This is the root module that orchestrates all infrastructure components
# using a modular approach for better maintainability and reusability.
# =============================================================================

terraform {
  required_version = ">= 1.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Uncomment and configure for remote state management
  # backend "s3" {
  #   bucket         = "your-terraform-state-bucket"
  #   key            = "video-highlight/terraform.tfstate"
  #   region         = "us-east-1"
  #   encrypt        = true
  #   dynamodb_table = "terraform-state-lock"
  # }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "VideoHighlight"
      Environment = var.environment
      ManagedBy   = "Terraform"
    }
  }
}

# =============================================================================
# Data Sources
# =============================================================================

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# =============================================================================
# Modules
# =============================================================================

# -----------------------------------------------------------------------------
# VPC Module - Network Infrastructure
# -----------------------------------------------------------------------------

module "vpc" {
  source = "./modules/vpc"

  name_prefix          = var.name_prefix
  environment          = var.environment
  aws_region           = var.aws_region
  vpc_cidr             = var.vpc_cidr
  az_count             = var.az_count
  enable_nat_gateway   = var.enable_nat_gateway
  single_nat_gateway   = var.single_nat_gateway
  enable_vpc_endpoints = var.enable_vpc_endpoints
}

# -----------------------------------------------------------------------------
# DynamoDB Tables Module
# -----------------------------------------------------------------------------

module "dynamodb" {
  source = "./modules/dynamodb"

  environment  = var.environment
  table_prefix = var.table_prefix
  kms_key_arn  = var.kms_key_arn
}

# -----------------------------------------------------------------------------
# S3 Storage Module
# -----------------------------------------------------------------------------

module "s3" {
  source = "./modules/s3"

  environment   = var.environment
  bucket_prefix = var.bucket_prefix
  account_id    = data.aws_caller_identity.current.account_id
  force_destroy = var.s3_force_destroy

  # No S3 event notification needed for highlight system
  pre_analysis_trigger_lambda_arn = ""
}

# -----------------------------------------------------------------------------
# SQS Task Queue Module
# -----------------------------------------------------------------------------

module "sqs" {
  source = "./modules/sqs"

  environment = var.environment
  name_prefix = var.sqs_queue_prefix
  kms_key_arn = var.kms_key_arn

  # Queue Configuration
  visibility_timeout_seconds    = var.sqs_visibility_timeout
  message_retention_seconds     = var.sqs_message_retention
  dlq_message_retention_seconds = var.sqs_dlq_message_retention
  max_receive_count             = var.sqs_max_receive_count
}

# -----------------------------------------------------------------------------
# Cognito Authentication Module
# -----------------------------------------------------------------------------

module "cognito" {
  source = "./modules/cognito"

  project_name = var.name_prefix

  # Token Configuration
  access_token_validity_hours = var.cognito_access_token_validity_hours
  id_token_validity_hours     = var.cognito_id_token_validity_hours
  refresh_token_validity_days = var.cognito_refresh_token_validity_days

  # Security Configuration
  mfa_configuration      = var.cognito_mfa_configuration
  advanced_security_mode = var.cognito_advanced_security_mode

  # OAuth Configuration (optional)
  enable_oauth  = var.cognito_enable_oauth
  callback_urls = var.cognito_callback_urls
  logout_urls   = var.cognito_logout_urls

  # Domain Configuration (optional)
  create_domain = var.cognito_create_domain
  domain_prefix = var.cognito_domain_prefix

  # Lambda Triggers (optional)
  pre_signup_lambda_arn        = var.cognito_pre_signup_lambda_arn
  post_confirmation_lambda_arn = var.cognito_post_confirmation_lambda_arn

  tags = {
    Environment = var.environment
    Project     = "VideoHighlight"
  }
}

# -----------------------------------------------------------------------------
# IAM Module
# -----------------------------------------------------------------------------

module "iam" {
  source = "./modules/iam"

  environment            = var.environment
  name_prefix            = var.name_prefix
  s3_bucket_arn          = module.s3.bucket_arn
  dynamodb_table_arns    = module.dynamodb.all_table_arns
  aws_region             = var.aws_region
  remotion_function_name = var.remotion_function_name
}

# -----------------------------------------------------------------------------
# Lambda Functions Module
# -----------------------------------------------------------------------------

module "lambda" {
  source = "./modules/lambda"

  environment               = var.environment
  name_prefix               = var.name_prefix
  lambda_execution_role_arn = module.iam.lambda_execution_role_arn

  # DynamoDB Table Names
  videos_table_name          = module.dynamodb.videos_table_name
  scenes_table_name          = module.dynamodb.scenes_table_name
  query_templates_table_name = module.dynamodb.query_templates_table_name
  render_jobs_table_name     = module.dynamodb.render_jobs_table_name
  tenants_table_name         = module.dynamodb.tenants_table_name
  tenant_usage_table_name    = module.dynamodb.tenant_usage_table_name
  task_queue_table_name      = module.dynamodb.task_queue_table_name
  highlight_tasks_table_name = module.dynamodb.highlight_tasks_table_name

  # S3 Configuration
  s3_bucket_name = module.s3.bucket_name

  # SQS Configuration
  sqs_queue_prefix        = module.sqs.queue_prefix
  sqs_high_queue_url      = module.sqs.high_priority_queue_url
  sqs_standard_queue_url  = module.sqs.standard_priority_queue_url
  sqs_low_queue_url       = module.sqs.low_priority_queue_url
  sqs_highlight_queue_url = module.sqs.highlight_queue_url

  # Lambda Configuration
  lambda_deployment_package = var.lambda_deployment_package
  lambda_source_code_hash   = var.lambda_source_code_hash
  remotion_function_name    = var.remotion_function_name

  # Cognito Configuration for Lambda authentication
  cognito_user_pool_id = module.cognito.user_pool_id
  cognito_client_id    = module.cognito.client_id

  depends_on = [module.iam, module.dynamodb, module.sqs, module.cognito]
}

# -----------------------------------------------------------------------------
# ECR Module - Container Registry
# -----------------------------------------------------------------------------

module "ecr" {
  source = "./modules/ecr"

  name_prefix = var.name_prefix
  environment = var.environment
}

# -----------------------------------------------------------------------------
# Fargate Module - Highlight Worker Service
# -----------------------------------------------------------------------------

module "fargate" {
  source = "./modules/fargate"

  name_prefix = var.name_prefix
  environment = var.environment

  # Network Configuration
  vpc_id           = module.vpc.vpc_id
  subnet_ids       = var.fargate_use_public_subnets ? module.vpc.public_subnet_ids : module.vpc.private_subnet_ids
  assign_public_ip = var.fargate_use_public_subnets

  # Container Configuration
  container_image = var.fargate_container_image != "" ? var.fargate_container_image : "${module.ecr.repository_url}:latest"
  task_cpu        = var.fargate_task_cpu
  task_memory     = var.fargate_task_memory

  # Service Configuration
  desired_count = var.fargate_desired_count
  min_capacity  = var.fargate_min_capacity
  max_capacity  = var.fargate_max_capacity

  # SQS Configuration
  sqs_queue_url  = module.sqs.highlight_queue_url
  sqs_queue_arn  = module.sqs.highlight_queue_arn
  sqs_queue_name = module.sqs.highlight_queue_name

  # DynamoDB Configuration
  dynamodb_table_arns = [
    module.dynamodb.videos_table_arn,
    module.dynamodb.highlight_tasks_table_arn,
    module.dynamodb.tenants_table_arn
  ]
  videos_table_name          = module.dynamodb.videos_table_name
  highlight_tasks_table_name = module.dynamodb.highlight_tasks_table_name

  # S3 Configuration
  s3_bucket_arn = module.s3.bucket_arn

  # Logging Configuration
  log_retention_days = var.fargate_log_retention_days

  # Render Task Configuration
  render_container_image = "947472889616.dkr.ecr.us-east-1.amazonaws.com/chatcut-remotion-render:latest"
  render_task_cpu        = 4096
  render_task_memory     = 8192
  render_jobs_table_name = module.dynamodb.render_jobs_table_name
  render_jobs_table_arn  = module.dynamodb.render_jobs_table_arn

  depends_on = [module.vpc, module.ecr, module.sqs, module.dynamodb]
}

# -----------------------------------------------------------------------------
# API Gateway Module
# -----------------------------------------------------------------------------

module "api_gateway" {
  source = "./modules/api_gateway"

  name_prefix = var.name_prefix
  environment = var.environment

  # Cognito Configuration
  cognito_user_pool_id = module.cognito.user_pool_id
  cognito_client_id    = module.cognito.client_id
  cognito_issuer       = module.cognito.issuer

  # Lambda Function Configuration
  upload_handler_invoke_arn       = module.lambda.upload_handler_invoke_arn
  upload_handler_function_name    = module.lambda.upload_handler_function_name
  render_handler_invoke_arn       = module.lambda.render_handler_invoke_arn
  render_handler_function_name    = module.lambda.render_handler_function_name
  status_handler_invoke_arn       = module.lambda.status_handler_invoke_arn
  status_handler_function_name    = module.lambda.status_handler_function_name
  highlight_handler_invoke_arn    = module.lambda.highlight_handler_invoke_arn
  highlight_handler_function_name = module.lambda.highlight_handler_function_name

  # CORS Configuration
  cors_allowed_origins = var.api_gateway_cors_allowed_origins

  # Throttling Configuration
  throttling_burst_limit = var.api_gateway_throttling_burst_limit
  throttling_rate_limit  = var.api_gateway_throttling_rate_limit

  # Logging Configuration
  log_retention_days = var.api_gateway_log_retention_days

  depends_on = [module.lambda, module.cognito]
}

# -----------------------------------------------------------------------------
# CloudWatch Module
# -----------------------------------------------------------------------------

module "cloudwatch" {
  source = "./modules/cloudwatch"

  environment = var.environment
  name_prefix = var.name_prefix

  # Lambda Function Names for Log Groups
  lambda_function_names = module.lambda.all_function_names

  # DynamoDB Table Names for Alarms
  dynamodb_table_names = module.dynamodb.all_table_names

  # Alarm Configuration
  enable_alarms       = var.enable_cloudwatch_alarms
  alarm_sns_topic_arn = var.alarm_sns_topic_arn

  depends_on = [module.lambda, module.dynamodb]
}
