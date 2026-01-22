# =============================================================================
# Fargate Module - ECS Service for Highlight Worker
# =============================================================================

data "aws_region" "current" {}
data "aws_caller_identity" "current" {}

# -----------------------------------------------------------------------------
# ECS Cluster
# -----------------------------------------------------------------------------

resource "aws_ecs_cluster" "main" {
  name = "${var.name_prefix}-cluster"

  setting {
    name  = "containerInsights"
    value = "enabled"
  }

  tags = {
    Name        = "${var.name_prefix}-cluster"
    Environment = var.environment
  }
}

resource "aws_ecs_cluster_capacity_providers" "main" {
  cluster_name = aws_ecs_cluster.main.name

  capacity_providers = ["FARGATE", "FARGATE_SPOT"]

  default_capacity_provider_strategy {
    base              = 1
    weight            = 100
    capacity_provider = "FARGATE"
  }
}

# -----------------------------------------------------------------------------
# CloudWatch Log Group
# -----------------------------------------------------------------------------

resource "aws_cloudwatch_log_group" "highlight_worker" {
  name              = "/ecs/${var.name_prefix}-highlight-worker"
  retention_in_days = var.log_retention_days

  tags = {
    Name        = "${var.name_prefix}-highlight-worker-logs"
    Environment = var.environment
  }
}

# -----------------------------------------------------------------------------
# IAM Role for ECS Task Execution
# -----------------------------------------------------------------------------

resource "aws_iam_role" "ecs_task_execution" {
  name = "${var.name_prefix}-ecs-task-execution"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "ecs-tasks.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Name        = "${var.name_prefix}-ecs-task-execution"
    Environment = var.environment
  }
}

resource "aws_iam_role_policy_attachment" "ecs_task_execution" {
  role       = aws_iam_role.ecs_task_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# -----------------------------------------------------------------------------
# IAM Role for ECS Task
# -----------------------------------------------------------------------------

resource "aws_iam_role" "ecs_task" {
  name = "${var.name_prefix}-ecs-task"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "ecs-tasks.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Name        = "${var.name_prefix}-ecs-task"
    Environment = var.environment
  }
}

# Policy for SQS access
resource "aws_iam_role_policy" "ecs_task_sqs" {
  name = "${var.name_prefix}-ecs-task-sqs"
  role = aws_iam_role.ecs_task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "sqs:ReceiveMessage",
          "sqs:DeleteMessage",
          "sqs:ChangeMessageVisibility",
          "sqs:GetQueueAttributes"
        ]
        Resource = var.sqs_queue_arn
      }
    ]
  })
}

# Policy for DynamoDB access
resource "aws_iam_role_policy" "ecs_task_dynamodb" {
  name = "${var.name_prefix}-ecs-task-dynamodb"
  role = aws_iam_role.ecs_task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem",
          "dynamodb:Query"
        ]
        Resource = var.dynamodb_table_arns
      }
    ]
  })
}

# Policy for S3 access
resource "aws_iam_role_policy" "ecs_task_s3" {
  name = "${var.name_prefix}-ecs-task-s3"
  role = aws_iam_role.ecs_task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:HeadObject"
        ]
        Resource = "${var.s3_bucket_arn}/*"
      }
    ]
  })
}

# Policy for Bedrock access
resource "aws_iam_role_policy" "ecs_task_bedrock" {
  name = "${var.name_prefix}-ecs-task-bedrock"
  role = aws_iam_role.ecs_task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "bedrock:InvokeModel",
          "bedrock:Converse"
        ]
        Resource = "*"
      }
    ]
  })
}

# -----------------------------------------------------------------------------
# ECS Task Definition
# -----------------------------------------------------------------------------

resource "aws_ecs_task_definition" "highlight_worker" {
  family                   = "${var.name_prefix}-highlight-worker"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = var.task_cpu
  memory                   = var.task_memory
  execution_role_arn       = aws_iam_role.ecs_task_execution.arn
  task_role_arn            = aws_iam_role.ecs_task.arn

  # Use ARM64 architecture (matches Docker image built on Mac M1/M2)
  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "ARM64"
  }

  container_definitions = jsonencode([
    {
      name  = "highlight-worker"
      image = var.container_image

      essential = true

      environment = [
        {
          name  = "SQS_HIGHLIGHT_QUEUE_URL"
          value = var.sqs_queue_url
        },
        {
          name  = "VIDEOS_TABLE_NAME"
          value = var.videos_table_name
        },
        {
          name  = "HIGHLIGHT_TASKS_TABLE_NAME"
          value = var.highlight_tasks_table_name
        },
        {
          name  = "AWS_REGION"
          value = data.aws_region.current.name
        },
        {
          name  = "POLL_INTERVAL"
          value = "5"
        },
        {
          name  = "VISIBILITY_TIMEOUT"
          value = "3600"
        }
      ]

      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.highlight_worker.name
          "awslogs-region"        = data.aws_region.current.name
          "awslogs-stream-prefix" = "ecs"
        }
      }

      healthCheck = {
        command     = ["CMD-SHELL", "pgrep -f highlight_worker || exit 1"]
        interval    = 30
        timeout     = 10
        retries     = 3
        startPeriod = 10
      }
    }
  ])

  tags = {
    Name        = "${var.name_prefix}-highlight-worker"
    Environment = var.environment
  }
}

# -----------------------------------------------------------------------------
# ECS Service
# -----------------------------------------------------------------------------

resource "aws_ecs_service" "highlight_worker" {
  name            = "${var.name_prefix}-highlight-worker"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.highlight_worker.arn
  desired_count   = var.desired_count
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = var.subnet_ids
    security_groups  = [aws_security_group.highlight_worker.id]
    assign_public_ip = var.assign_public_ip
  }

  deployment_maximum_percent         = 200
  deployment_minimum_healthy_percent = 100

  # Enable deployment circuit breaker
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  tags = {
    Name        = "${var.name_prefix}-highlight-worker"
    Environment = var.environment
  }

  lifecycle {
    ignore_changes = [desired_count]  # Allow auto-scaling to manage
  }
}

# -----------------------------------------------------------------------------
# Security Group
# -----------------------------------------------------------------------------

resource "aws_security_group" "highlight_worker" {
  name        = "${var.name_prefix}-highlight-worker-sg"
  description = "Security group for Highlight Worker Fargate tasks"
  vpc_id      = var.vpc_id

  # Outbound: Allow all (needed for SQS, DynamoDB, S3, Bedrock)
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name        = "${var.name_prefix}-highlight-worker-sg"
    Environment = var.environment
  }
}

# -----------------------------------------------------------------------------
# Auto Scaling
# -----------------------------------------------------------------------------

resource "aws_appautoscaling_target" "highlight_worker" {
  max_capacity       = var.max_capacity
  min_capacity       = var.min_capacity
  resource_id        = "service/${aws_ecs_cluster.main.name}/${aws_ecs_service.highlight_worker.name}"
  scalable_dimension = "ecs:service:DesiredCount"
  service_namespace  = "ecs"
}

# Scale based on SQS queue depth
resource "aws_appautoscaling_policy" "highlight_worker_scale_up" {
  name               = "${var.name_prefix}-highlight-worker-scale-up"
  policy_type        = "StepScaling"
  resource_id        = aws_appautoscaling_target.highlight_worker.resource_id
  scalable_dimension = aws_appautoscaling_target.highlight_worker.scalable_dimension
  service_namespace  = aws_appautoscaling_target.highlight_worker.service_namespace

  step_scaling_policy_configuration {
    adjustment_type         = "ChangeInCapacity"
    cooldown                = 60
    metric_aggregation_type = "Average"

    step_adjustment {
      metric_interval_lower_bound = 0
      metric_interval_upper_bound = 10
      scaling_adjustment          = 1
    }

    step_adjustment {
      metric_interval_lower_bound = 10
      scaling_adjustment          = 2
    }
  }
}

resource "aws_appautoscaling_policy" "highlight_worker_scale_down" {
  name               = "${var.name_prefix}-highlight-worker-scale-down"
  policy_type        = "StepScaling"
  resource_id        = aws_appautoscaling_target.highlight_worker.resource_id
  scalable_dimension = aws_appautoscaling_target.highlight_worker.scalable_dimension
  service_namespace  = aws_appautoscaling_target.highlight_worker.service_namespace

  step_scaling_policy_configuration {
    adjustment_type         = "ChangeInCapacity"
    cooldown                = 300
    metric_aggregation_type = "Average"

    step_adjustment {
      metric_interval_upper_bound = 0
      scaling_adjustment          = -1
    }
  }
}

# CloudWatch Alarm for SQS queue depth - triggers when ANY messages are waiting
resource "aws_cloudwatch_metric_alarm" "sqs_messages_high" {
  alarm_name          = "${var.name_prefix}-sqs-messages-high"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "ApproximateNumberOfMessagesVisible"
  namespace           = "AWS/SQS"
  period              = 60
  statistic           = "Maximum"
  threshold           = 0
  alarm_description   = "SQS queue has messages waiting - scale up workers"
  alarm_actions       = [aws_appautoscaling_policy.highlight_worker_scale_up.arn]

  dimensions = {
    QueueName = var.sqs_queue_name
  }
}

# Scale down alarm - disabled since we keep min_capacity = 1 for better UX
# Keeping this resource commented out for future reference if cost optimization is needed
# resource "aws_cloudwatch_metric_alarm" "sqs_messages_low" {
#   alarm_name          = "${var.name_prefix}-sqs-messages-low"
#   comparison_operator = "LessThanOrEqualToThreshold"
#   evaluation_periods  = 5
#   metric_name         = "ApproximateNumberOfMessagesVisible"
#   namespace           = "AWS/SQS"
#   period              = 60
#   statistic           = "Average"
#   threshold           = 0
#   alarm_description   = "SQS queue is empty"
#   alarm_actions       = [aws_appautoscaling_policy.highlight_worker_scale_down.arn]
#
#   dimensions = {
#     QueueName = var.sqs_queue_name
#   }
# }

# =============================================================================
# Remotion Render Task (On-demand, not a persistent service)
# =============================================================================

# -----------------------------------------------------------------------------
# CloudWatch Log Group for Render Tasks
# -----------------------------------------------------------------------------

resource "aws_cloudwatch_log_group" "render_task" {
  count             = var.render_container_image != "" ? 1 : 0
  name              = "/ecs/${var.name_prefix}-render-task"
  retention_in_days = var.log_retention_days

  tags = {
    Name        = "${var.name_prefix}-render-task-logs"
    Environment = var.environment
  }
}

# -----------------------------------------------------------------------------
# IAM Role for Render Task
# -----------------------------------------------------------------------------

resource "aws_iam_role" "render_task" {
  count = var.render_container_image != "" ? 1 : 0
  name  = "${var.name_prefix}-render-task"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "ecs-tasks.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Name        = "${var.name_prefix}-render-task"
    Environment = var.environment
  }
}

# Policy for S3 read/write access (render task needs to write output)
resource "aws_iam_role_policy" "render_task_s3" {
  count = var.render_container_image != "" ? 1 : 0
  name  = "${var.name_prefix}-render-task-s3"
  role  = aws_iam_role.render_task[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:HeadObject"
        ]
        Resource = "${var.s3_bucket_arn}/*"
      }
    ]
  })
}

# Policy for DynamoDB access (update render job status)
resource "aws_iam_role_policy" "render_task_dynamodb" {
  count = var.render_container_image != "" ? 1 : 0
  name  = "${var.name_prefix}-render-task-dynamodb"
  role  = aws_iam_role.render_task[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:UpdateItem"
        ]
        Resource = var.render_jobs_table_arn != "" ? [var.render_jobs_table_arn] : []
      }
    ]
  })
}

# -----------------------------------------------------------------------------
# Render Task Definition (X86_64 for Chromium compatibility)
# -----------------------------------------------------------------------------

resource "aws_ecs_task_definition" "render_task" {
  count                    = var.render_container_image != "" ? 1 : 0
  family                   = "${var.name_prefix}-render-task"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = var.render_task_cpu
  memory                   = var.render_task_memory
  execution_role_arn       = aws_iam_role.ecs_task_execution.arn
  task_role_arn            = aws_iam_role.render_task[0].arn

  # Use ARM64 for cost efficiency
  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "ARM64"
  }

  container_definitions = jsonencode([
    {
      name  = "remotion-render"
      image = var.render_container_image

      essential = true

      # Environment variables will be overridden at runtime via run_task
      environment = [
        {
          name  = "AWS_REGION"
          value = data.aws_region.current.name
        },
        {
          name  = "RENDER_JOBS_TABLE"
          value = var.render_jobs_table_name
        }
      ]

      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.render_task[0].name
          "awslogs-region"        = data.aws_region.current.name
          "awslogs-stream-prefix" = "render"
        }
      }
    }
  ])

  tags = {
    Name        = "${var.name_prefix}-render-task"
    Environment = var.environment
  }
}

# -----------------------------------------------------------------------------
# Security Group for Render Tasks
# -----------------------------------------------------------------------------

resource "aws_security_group" "render_task" {
  count       = var.render_container_image != "" ? 1 : 0
  name        = "${var.name_prefix}-render-task-sg"
  description = "Security group for Remotion render Fargate tasks"
  vpc_id      = var.vpc_id

  # Outbound: Allow all (needed for S3, DynamoDB, downloading video sources)
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name        = "${var.name_prefix}-render-task-sg"
    Environment = var.environment
  }
}
