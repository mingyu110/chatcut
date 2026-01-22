# =============================================================================
# Cognito Module - User Authentication for Multi-Tenant System
# =============================================================================

# -----------------------------------------------------------------------------
# Cognito User Pool - Main user directory
# -----------------------------------------------------------------------------

resource "aws_cognito_user_pool" "main" {
  name = "${var.project_name}-user-pool"

  # Username configuration
  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]

  # Password policy
  password_policy {
    minimum_length                   = 8
    require_lowercase                = true
    require_numbers                  = true
    require_symbols                  = true
    require_uppercase                = true
    temporary_password_validity_days = 7
  }

  # MFA configuration (optional, can be enabled later)
  mfa_configuration = var.mfa_configuration

  # Account recovery
  account_recovery_setting {
    recovery_mechanism {
      name     = "verified_email"
      priority = 1
    }
  }

  # Email configuration
  email_configuration {
    email_sending_account = "COGNITO_DEFAULT"
  }

  # Schema - Custom attributes for multi-tenant support
  schema {
    name                     = "tenant_id"
    attribute_data_type      = "String"
    developer_only_attribute = false
    mutable                  = true
    required                 = false

    string_attribute_constraints {
      min_length = 1
      max_length = 256
    }
  }

  schema {
    name                     = "tier"
    attribute_data_type      = "String"
    developer_only_attribute = false
    mutable                  = true
    required                 = false

    string_attribute_constraints {
      min_length = 1
      max_length = 50
    }
  }

  schema {
    name                     = "role"
    attribute_data_type      = "String"
    developer_only_attribute = false
    mutable                  = true
    required                 = false

    string_attribute_constraints {
      min_length = 1
      max_length = 50
    }
  }

  # User pool add-ons
  user_pool_add_ons {
    advanced_security_mode = var.advanced_security_mode
  }

  # Verification message template
  verification_message_template {
    default_email_option = "CONFIRM_WITH_CODE"
    email_subject        = "${var.project_name} - Verify your email"
    email_message        = "Your verification code is {####}"
  }

  # Admin create user config
  admin_create_user_config {
    allow_admin_create_user_only = false

    invite_message_template {
      email_subject = "${var.project_name} - Your temporary password"
      email_message = "Your username is {username} and temporary password is {####}"
      sms_message   = "Your username is {username} and temporary password is {####}"
    }
  }

  # Device configuration
  device_configuration {
    challenge_required_on_new_device      = false
    device_only_remembered_on_user_prompt = true
  }

  tags = var.tags
}

# -----------------------------------------------------------------------------
# Cognito User Pool Client - Application client
# -----------------------------------------------------------------------------

resource "aws_cognito_user_pool_client" "main" {
  name         = "${var.project_name}-app-client"
  user_pool_id = aws_cognito_user_pool.main.id

  # Token configuration
  access_token_validity  = var.access_token_validity_hours
  id_token_validity      = var.id_token_validity_hours
  refresh_token_validity = var.refresh_token_validity_days

  token_validity_units {
    access_token  = "hours"
    id_token      = "hours"
    refresh_token = "days"
  }

  # Auth flows
  explicit_auth_flows = [
    "ALLOW_USER_PASSWORD_AUTH",
    "ALLOW_REFRESH_TOKEN_AUTH",
    "ALLOW_USER_SRP_AUTH",
  ]

  # Security settings
  prevent_user_existence_errors = "ENABLED"
  generate_secret               = false

  # Read/Write attributes
  read_attributes = [
    "email",
    "email_verified",
    "custom:tenant_id",
    "custom:tier",
    "custom:role",
  ]

  write_attributes = [
    "email",
    "custom:tenant_id",
    "custom:tier",
    "custom:role",
  ]

  # Callback URLs (for OAuth flows if needed)
  callback_urls = var.callback_urls
  logout_urls   = var.logout_urls

  # OAuth settings
  allowed_oauth_flows                  = var.enable_oauth ? ["code", "implicit"] : []
  allowed_oauth_flows_user_pool_client = var.enable_oauth
  allowed_oauth_scopes                 = var.enable_oauth ? ["email", "openid", "profile"] : []
  supported_identity_providers         = ["COGNITO"]
}

# -----------------------------------------------------------------------------
# Cognito User Pool Domain - For hosted UI (optional)
# -----------------------------------------------------------------------------

resource "aws_cognito_user_pool_domain" "main" {
  count        = var.create_domain ? 1 : 0
  domain       = var.domain_prefix != "" ? var.domain_prefix : var.project_name
  user_pool_id = aws_cognito_user_pool.main.id
}

# -----------------------------------------------------------------------------
# Cognito User Groups - For role-based access control
# -----------------------------------------------------------------------------

resource "aws_cognito_user_group" "admin" {
  name         = "admin"
  user_pool_id = aws_cognito_user_pool.main.id
  description  = "Administrator users with full access"
  precedence   = 1
}

resource "aws_cognito_user_group" "user" {
  name         = "user"
  user_pool_id = aws_cognito_user_pool.main.id
  description  = "Regular users with standard access"
  precedence   = 10
}

# -----------------------------------------------------------------------------
# Lambda Triggers (optional) - For custom authentication logic
# -----------------------------------------------------------------------------

# Pre-signup trigger - Auto-confirm users or validate tenant
resource "aws_lambda_permission" "cognito_pre_signup" {
  count         = var.pre_signup_lambda_arn != "" ? 1 : 0
  statement_id  = "AllowCognitoPreSignup"
  action        = "lambda:InvokeFunction"
  function_name = var.pre_signup_lambda_arn
  principal     = "cognito-idp.amazonaws.com"
  source_arn    = aws_cognito_user_pool.main.arn
}

# Post-confirmation trigger - Create tenant record in DynamoDB
resource "aws_lambda_permission" "cognito_post_confirmation" {
  count         = var.post_confirmation_lambda_arn != "" ? 1 : 0
  statement_id  = "AllowCognitoPostConfirmation"
  action        = "lambda:InvokeFunction"
  function_name = var.post_confirmation_lambda_arn
  principal     = "cognito-idp.amazonaws.com"
  source_arn    = aws_cognito_user_pool.main.arn
}
