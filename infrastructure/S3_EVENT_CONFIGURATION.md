# S3 Event Configuration for Pre-Analysis Trigger

## Overview

This document describes the S3 event notification configuration that routes video upload events to the PreAnalysisTriggerHandler Lambda function.

## Architecture Change

### Before (Task 3.2.1)
- S3 uploads directly triggered the `pre_analysis` Lambda function
- Pre-analysis was executed synchronously
- No task queue or priority management

### After (Task 3.2.2)
- S3 uploads trigger the `pre_analysis_trigger` Lambda function
- Trigger handler creates task records and enqueues them to SQS
- Tasks are processed asynchronously by worker Lambdas
- Priority-based queue routing based on tenant tier

## Components Modified

### 1. Lambda Module (`infrastructure/terraform/modules/lambda/`)

#### New Lambda Function: `pre_analysis_trigger`
- **Handler**: `src.handlers.pre_analysis_trigger_handler.lambda_handler`
- **Purpose**: Receives S3 events, creates task records, enqueues to SQS
- **Timeout**: 60 seconds (lightweight task creation)
- **Memory**: 256 MB (minimal for task creation)

#### Updated Lambda Function: `pre_analysis`
- **Purpose**: Changed from S3-triggered to queue-triggered worker
- **Description**: Now processes pre-analysis tasks from the queue
- Still maintains 15-minute timeout and 3GB memory for actual analysis

#### New Variables Added
- `task_queue_table_name`: DynamoDB table for task tracking
- `sqs_queue_prefix`: Prefix for SQS queue names (default: "chatcut-tasks")

#### New Outputs Added
- `pre_analysis_trigger_function_name`
- `pre_analysis_trigger_function_arn`

### 2. S3 Module (`infrastructure/terraform/modules/s3/`)

#### New S3 Event Notification Configuration
```hcl
resource "aws_s3_bucket_notification" "video_upload_notification" {
  bucket = aws_s3_bucket.video_storage.id

  # Triggers for different video formats
  lambda_function {
    lambda_function_arn = var.pre_analysis_trigger_lambda_arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "videos/"
    filter_suffix       = ".mp4"
  }
  # ... (similar for .mov, .avi, .mkv)
}
```

#### Event Filters
- **Prefix**: `videos/` - Only triggers for files in the videos directory
- **Suffixes**: `.mp4`, `.mov`, `.avi`, `.mkv` - Only video files
- **Events**: `s3:ObjectCreated:*` - All object creation events (Put, Post, Copy, CompleteMultipartUpload)

#### New Variable Added
- `pre_analysis_trigger_lambda_arn`: ARN of the trigger Lambda for event notifications

### 3. Main Terraform Configuration (`infrastructure/terraform/main.tf`)

#### Updated Module Calls

**Lambda Module**:
- Added `task_queue_table_name` from DynamoDB module
- Added `sqs_queue_prefix` from SQS module
- Added dependency on SQS module

**S3 Module**:
- Added `pre_analysis_trigger_lambda_arn` from Lambda module
- Added dependency on Lambda module to ensure Lambda exists before S3 notification

### 4. SQS Module (`infrastructure/terraform/modules/sqs/`)

#### New Output Added
- `queue_prefix`: Exposes the queue name prefix for Lambda configuration

## Event Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                     Video Upload Flow                            │
└─────────────────────────────────────────────────────────────────┘

1. User uploads video to S3
   └─> s3://bucket/videos/{video_id}/video.mp4

2. S3 triggers event notification
   └─> Event: s3:ObjectCreated:Put
   └─> Filter: prefix="videos/", suffix=".mp4"

3. PreAnalysisTriggerHandler Lambda invoked
   └─> Parse S3 event
   └─> Extract video_id from S3 key
   └─> Get video metadata from DynamoDB (tenant_id, user_id)
   └─> Get tenant tier from Tenants table
   └─> Create task record in TaskQueue table
   └─> Determine priority queue based on tenant tier
   └─> Enqueue task to appropriate SQS FIFO queue

4. Task queued in SQS
   └─> High priority queue (enterprise/premium)
   └─> Standard priority queue (basic)
   └─> Low priority queue (free)

5. QueueConsumer Lambda polls queues
   └─> Checks global and tenant concurrency limits
   └─> Dispatches task to PreAnalysisWorker Lambda

6. PreAnalysisWorker Lambda processes task
   └─> Executes video pre-analysis
   └─> Updates task status
   └─> Sends webhook notification
```

## Deployment Steps

### 1. Apply Terraform Changes

```bash
cd infrastructure/terraform

# Initialize (if needed)
terraform init

# Plan changes
terraform plan

# Apply changes
terraform apply
```

### 2. Verify S3 Event Configuration

```bash
# Check S3 bucket notification configuration
aws s3api get-bucket-notification-configuration \
  --bucket <bucket-name>

# Expected output should show Lambda function configuration
# with filter rules for videos/ prefix and video file extensions
```

### 3. Test Event Routing

```bash
# Upload a test video
aws s3 cp test-video.mp4 s3://<bucket-name>/videos/test_video_001/video.mp4

# Check PreAnalysisTrigger Lambda logs
aws logs tail /aws/lambda/<name-prefix>-pre-analysis-trigger --follow

# Verify task was created in TaskQueue table
aws dynamodb get-item \
  --table-name TaskQueue \
  --key '{"task_id": {"S": "<task-id>"}}'

# Check SQS queue for enqueued message
aws sqs receive-message \
  --queue-url <queue-url> \
  --max-number-of-messages 1
```

## Rollback Plan

If issues occur, you can rollback by:

1. **Remove S3 event notification**:
   ```bash
   aws s3api put-bucket-notification-configuration \
     --bucket <bucket-name> \
     --notification-configuration '{}'
   ```

2. **Revert Terraform changes**:
   ```bash
   git revert <commit-hash>
   terraform apply
   ```

3. **Re-enable direct S3 to pre_analysis trigger** (if needed):
   - Update S3 notification to point to `pre_analysis` Lambda
   - This will bypass the queue system temporarily

## Monitoring

### CloudWatch Metrics to Monitor

1. **PreAnalysisTrigger Lambda**:
   - Invocations
   - Errors
   - Duration
   - Throttles

2. **S3 Event Notifications**:
   - Check Lambda invocation count matches S3 upload count
   - Monitor for failed invocations

3. **SQS Queues**:
   - ApproximateNumberOfMessagesVisible
   - ApproximateAgeOfOldestMessage
   - NumberOfMessagesSent

### CloudWatch Logs

- **PreAnalysisTrigger**: `/aws/lambda/<name-prefix>-pre-analysis-trigger`
- Look for log entries:
  - "Processing video upload: s3://..."
  - "Pre-analysis task created and enqueued: task_id=..."
  - Any error messages

## Troubleshooting

### Issue: S3 events not triggering Lambda

**Check**:
1. Lambda permission allows S3 to invoke it
2. S3 notification configuration is correct
3. File matches filter criteria (prefix and suffix)

**Solution**:
```bash
# Verify Lambda permission
aws lambda get-policy \
  --function-name <name-prefix>-pre-analysis-trigger

# Should show S3 as principal with source ARN
```

### Issue: Tasks not being enqueued

**Check**:
1. PreAnalysisTrigger Lambda has SQS permissions
2. Queue URLs are correct
3. Video record exists in DynamoDB

**Solution**:
- Check Lambda logs for errors
- Verify IAM role has SQS:SendMessage permission
- Ensure Videos table has tenant_id and user_id fields

### Issue: Wrong priority queue selected

**Check**:
1. Tenant tier is correctly set in Tenants table
2. Priority mapping logic in TaskQueueService

**Solution**:
- Verify tenant tier: `aws dynamodb get-item --table-name Tenants --key '{"tenant_id": {"S": "<tenant-id>"}}'`
- Check TaskQueueService.get_priority_for_tier() logic

## Requirements Validated

This implementation satisfies:

- ✅ **Requirement 3.2**: S3 events trigger task creation instead of direct execution
- ✅ **Requirement 4.2**: Tasks routed to priority queues based on tenant tier
- ✅ **Requirement 6.1**: Task records created with status tracking
- ✅ **Task 3.2.2**: S3 event notification target updated to PreAnalysisTriggerHandler

## Related Files

- Lambda Module: `infrastructure/terraform/modules/lambda/main.tf`
- S3 Module: `infrastructure/terraform/modules/s3/main.tf`
- Main Config: `infrastructure/terraform/main.tf`
- Handler: `src/handlers/pre_analysis_trigger_handler.py`
- Service: `src/services/task_queue_service.py`
