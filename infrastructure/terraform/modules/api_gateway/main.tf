# =============================================================================
# API Gateway Module - Main Configuration
# =============================================================================
# Creates an HTTP API (API Gateway v2) with JWT authorization using Cognito.
# =============================================================================

# -----------------------------------------------------------------------------
# HTTP API
# -----------------------------------------------------------------------------

resource "aws_apigatewayv2_api" "main" {
  name          = "${var.name_prefix}-api-${lower(var.environment)}"
  protocol_type = "HTTP"
  description   = "HTTP API for Video Pre-Analysis System"

  cors_configuration {
    allow_origins     = var.cors_allowed_origins
    allow_methods     = ["GET", "POST", "PUT", "DELETE", "OPTIONS"]
    allow_headers     = ["Content-Type", "Authorization", "X-Request-Id", "X-Amz-Date", "X-Api-Key"]
    expose_headers    = ["X-Request-Id"]
    max_age           = 86400
    allow_credentials = false
  }

  tags = {
    Name        = "${var.name_prefix}-api"
    Environment = var.environment
  }
}

# -----------------------------------------------------------------------------
# CloudWatch Log Group for API Gateway
# -----------------------------------------------------------------------------

resource "aws_cloudwatch_log_group" "api_gateway" {
  name              = "/aws/apigateway/${aws_apigatewayv2_api.main.name}"
  retention_in_days = var.log_retention_days

  tags = {
    Name        = "${var.name_prefix}-api-logs"
    Environment = var.environment
  }
}

# -----------------------------------------------------------------------------
# API Stage
# -----------------------------------------------------------------------------

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.main.id
  name        = "$default"
  auto_deploy = true

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api_gateway.arn
    format = jsonencode({
      requestId         = "$context.requestId"
      ip                = "$context.identity.sourceIp"
      requestTime       = "$context.requestTime"
      httpMethod        = "$context.httpMethod"
      routeKey          = "$context.routeKey"
      status            = "$context.status"
      responseLength    = "$context.responseLength"
      integrationLatency = "$context.integrationLatency"
      errorMessage      = "$context.error.message"
    })
  }

  default_route_settings {
    throttling_burst_limit = var.throttling_burst_limit
    throttling_rate_limit  = var.throttling_rate_limit
  }

  tags = {
    Name        = "${var.name_prefix}-api-stage"
    Environment = var.environment
  }
}

# -----------------------------------------------------------------------------
# JWT Authorizer (Cognito)
# -----------------------------------------------------------------------------

resource "aws_apigatewayv2_authorizer" "cognito" {
  api_id           = aws_apigatewayv2_api.main.id
  authorizer_type  = "JWT"
  identity_sources = ["$request.header.Authorization"]
  name             = "${var.name_prefix}-cognito-authorizer"

  jwt_configuration {
    audience = [var.cognito_client_id]
    issuer   = var.cognito_issuer
  }
}

# -----------------------------------------------------------------------------
# Lambda Integrations
# -----------------------------------------------------------------------------

# Upload Handler Integration
resource "aws_apigatewayv2_integration" "upload_handler" {
  api_id                 = aws_apigatewayv2_api.main.id
  integration_type       = "AWS_PROXY"
  integration_uri        = var.upload_handler_invoke_arn
  integration_method     = "POST"
  payload_format_version = "2.0"
}

# Render Handler Integration
resource "aws_apigatewayv2_integration" "render_handler" {
  api_id                 = aws_apigatewayv2_api.main.id
  integration_type       = "AWS_PROXY"
  integration_uri        = var.render_handler_invoke_arn
  integration_method     = "POST"
  payload_format_version = "2.0"
}

# Status Handler Integration
resource "aws_apigatewayv2_integration" "status_handler" {
  api_id                 = aws_apigatewayv2_api.main.id
  integration_type       = "AWS_PROXY"
  integration_uri        = var.status_handler_invoke_arn
  integration_method     = "POST"
  payload_format_version = "2.0"
}

# Highlight Handler Integration
resource "aws_apigatewayv2_integration" "highlight_handler" {
  api_id                 = aws_apigatewayv2_api.main.id
  integration_type       = "AWS_PROXY"
  integration_uri        = var.highlight_handler_invoke_arn
  integration_method     = "POST"
  payload_format_version = "2.0"
}

# -----------------------------------------------------------------------------
# Routes - Videos (matching frontend expectations)
# -----------------------------------------------------------------------------

# GET /videos - List all videos
resource "aws_apigatewayv2_route" "list_videos" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "GET /videos"
  target             = "integrations/${aws_apigatewayv2_integration.status_handler.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# POST /videos/upload-url - Get presigned upload URL
resource "aws_apigatewayv2_route" "upload_url" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "POST /videos/upload-url"
  target             = "integrations/${aws_apigatewayv2_integration.upload_handler.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# GET /videos/{videoId} - Get video details and status
resource "aws_apigatewayv2_route" "get_video" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "GET /videos/{videoId}"
  target             = "integrations/${aws_apigatewayv2_integration.status_handler.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# DELETE /videos/{videoId} - Delete a video
resource "aws_apigatewayv2_route" "delete_video" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "DELETE /videos/{videoId}"
  target             = "integrations/${aws_apigatewayv2_integration.status_handler.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# POST /videos/{videoId}/confirm - Confirm video upload
resource "aws_apigatewayv2_route" "confirm_upload" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "POST /videos/{videoId}/confirm"
  target             = "integrations/${aws_apigatewayv2_integration.upload_handler.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# POST /videos/{videoId}/render - Create render task
resource "aws_apigatewayv2_route" "create_render_task" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "POST /videos/{videoId}/render"
  target             = "integrations/${aws_apigatewayv2_integration.render_handler.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# GET /videos/{videoId}/render/{taskId} - Get render task status
resource "aws_apigatewayv2_route" "get_render_task" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "GET /videos/{videoId}/render/{taskId}"
  target             = "integrations/${aws_apigatewayv2_integration.render_handler.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# POST /videos/{videoId}/render/{taskId}/cancel - Cancel render task
resource "aws_apigatewayv2_route" "cancel_render_task" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "POST /videos/{videoId}/render/{taskId}/cancel"
  target             = "integrations/${aws_apigatewayv2_integration.render_handler.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# POST /videos/{videoId}/generate-highlights - Generate highlight video
resource "aws_apigatewayv2_route" "generate_highlights" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "POST /videos/{videoId}/generate-highlights"
  target             = "integrations/${aws_apigatewayv2_integration.highlight_handler.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# GET /videos/{videoId}/highlight-status - Get highlight generation status
resource "aws_apigatewayv2_route" "highlight_status" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "GET /videos/{videoId}/highlight-status"
  target             = "integrations/${aws_apigatewayv2_integration.highlight_handler.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# POST /videos/{videoId}/render-highlights - Trigger Remotion Lambda render
resource "aws_apigatewayv2_route" "render_highlights" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "POST /videos/{videoId}/render-highlights"
  target             = "integrations/${aws_apigatewayv2_integration.render_handler.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# GET /videos/{videoId}/render-status - Get render progress
resource "aws_apigatewayv2_route" "render_status" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "GET /videos/{videoId}/render-status"
  target             = "integrations/${aws_apigatewayv2_integration.render_handler.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# GET /videos/{videoId}/download-highlight - Download highlight video
resource "aws_apigatewayv2_route" "download_highlight" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "GET /videos/{videoId}/download-highlight"
  target             = "integrations/${aws_apigatewayv2_integration.render_handler.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# -----------------------------------------------------------------------------
# Routes - Health Check (No Auth)
# -----------------------------------------------------------------------------

# Health check integration (returns 200 directly)
resource "aws_apigatewayv2_integration" "health_check" {
  api_id           = aws_apigatewayv2_api.main.id
  integration_type = "HTTP_PROXY"
  integration_uri  = "https://httpstat.us/200"
  integration_method = "GET"
  payload_format_version = "1.0"
}

# GET /health - Health check (no auth required)
resource "aws_apigatewayv2_route" "health" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "GET /health"
  target             = "integrations/${aws_apigatewayv2_integration.health_check.id}"
  authorization_type = "NONE"
}

# -----------------------------------------------------------------------------
# Lambda Permissions - Allow API Gateway to invoke Lambda functions
# -----------------------------------------------------------------------------

resource "aws_lambda_permission" "upload_handler" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = var.upload_handler_function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.main.execution_arn}/*/*"
}

resource "aws_lambda_permission" "render_handler" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = var.render_handler_function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.main.execution_arn}/*/*"
}

resource "aws_lambda_permission" "status_handler" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = var.status_handler_function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.main.execution_arn}/*/*"
}

resource "aws_lambda_permission" "highlight_handler" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = var.highlight_handler_function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.main.execution_arn}/*/*"
}
