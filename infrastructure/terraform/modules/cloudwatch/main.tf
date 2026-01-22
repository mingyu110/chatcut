# =============================================================================
# CloudWatch Module - Logging, Metrics, and Alarms
# =============================================================================

# -----------------------------------------------------------------------------
# Log Groups for Lambda Functions
# -----------------------------------------------------------------------------

resource "aws_cloudwatch_log_group" "lambda_logs" {
  for_each = toset(var.lambda_function_names)

  name              = "/aws/lambda/${each.value}"
  retention_in_days = var.log_retention_days

  tags = {
    Name     = each.value
    Function = each.value
  }
}

# -----------------------------------------------------------------------------
# CloudWatch Dashboard
# -----------------------------------------------------------------------------

resource "aws_cloudwatch_dashboard" "main" {
  dashboard_name = "${var.name_prefix}-dashboard-${lower(var.environment)}"

  dashboard_body = jsonencode({
    widgets = concat(
      # Lambda Metrics
      [
        {
          type   = "metric"
          x      = 0
          y      = 0
          width  = 12
          height = 6
          properties = {
            title  = "Lambda Invocations"
            region = data.aws_region.current.name
            metrics = [
              for fn in var.lambda_function_names : [
                "AWS/Lambda", "Invocations",
                "FunctionName", fn,
                { stat = "Sum", period = 300 }
              ]
            ]
          }
        },
        {
          type   = "metric"
          x      = 12
          y      = 0
          width  = 12
          height = 6
          properties = {
            title  = "Lambda Errors"
            region = data.aws_region.current.name
            metrics = [
              for fn in var.lambda_function_names : [
                "AWS/Lambda", "Errors",
                "FunctionName", fn,
                { stat = "Sum", period = 300 }
              ]
            ]
          }
        },
        {
          type   = "metric"
          x      = 0
          y      = 6
          width  = 12
          height = 6
          properties = {
            title  = "Lambda Duration"
            region = data.aws_region.current.name
            metrics = [
              for fn in var.lambda_function_names : [
                "AWS/Lambda", "Duration",
                "FunctionName", fn,
                { stat = "Average", period = 300 }
              ]
            ]
          }
        }
      ],
      # DynamoDB Metrics
      [
        {
          type   = "metric"
          x      = 12
          y      = 6
          width  = 12
          height = 6
          properties = {
            title  = "DynamoDB Consumed Read Capacity"
            region = data.aws_region.current.name
            metrics = [
              for table in var.dynamodb_table_names : [
                "AWS/DynamoDB", "ConsumedReadCapacityUnits",
                "TableName", table,
                { stat = "Sum", period = 300 }
              ]
            ]
          }
        },
        {
          type   = "metric"
          x      = 0
          y      = 12
          width  = 12
          height = 6
          properties = {
            title  = "DynamoDB Consumed Write Capacity"
            region = data.aws_region.current.name
            metrics = [
              for table in var.dynamodb_table_names : [
                "AWS/DynamoDB", "ConsumedWriteCapacityUnits",
                "TableName", table,
                { stat = "Sum", period = 300 }
              ]
            ]
          }
        }
      ]
    )
  })
}

data "aws_region" "current" {}

# -----------------------------------------------------------------------------
# CloudWatch Alarms
# -----------------------------------------------------------------------------

# Lambda Error Alarms
resource "aws_cloudwatch_metric_alarm" "lambda_errors" {
  for_each = var.enable_alarms ? toset(var.lambda_function_names) : []

  alarm_name          = "${each.value}-errors"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "Errors"
  namespace           = "AWS/Lambda"
  period              = 300
  statistic           = "Sum"
  threshold           = 5
  alarm_description   = "Lambda function ${each.value} error rate is too high"
  treat_missing_data  = "notBreaching"

  dimensions = {
    FunctionName = each.value
  }

  alarm_actions = var.alarm_sns_topic_arn != "" ? [var.alarm_sns_topic_arn] : []
  ok_actions    = var.alarm_sns_topic_arn != "" ? [var.alarm_sns_topic_arn] : []

  tags = {
    Name     = "${each.value}-errors"
    Function = each.value
  }
}

# DynamoDB Throttling Alarms
resource "aws_cloudwatch_metric_alarm" "dynamodb_throttling" {
  for_each = var.enable_alarms ? toset(var.dynamodb_table_names) : []

  alarm_name          = "${each.value}-throttling"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "ThrottledRequests"
  namespace           = "AWS/DynamoDB"
  period              = 60
  statistic           = "Sum"
  threshold           = 10
  alarm_description   = "DynamoDB table ${each.value} is being throttled"
  treat_missing_data  = "notBreaching"

  dimensions = {
    TableName = each.value
  }

  alarm_actions = var.alarm_sns_topic_arn != "" ? [var.alarm_sns_topic_arn] : []
  ok_actions    = var.alarm_sns_topic_arn != "" ? [var.alarm_sns_topic_arn] : []

  tags = {
    Name  = "${each.value}-throttling"
    Table = each.value
  }
}
