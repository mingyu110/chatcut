"""
Highlight Handler API

处理高光视频生成请求的 API 处理器。
POST /api/v1/videos/{video_id}/generate-highlights - 提交分析任务到 SQS
GET /api/v1/videos/{video_id}/highlight-status - 查询状态
"""

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Dict, Any

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# 环境变量
VIDEOS_TABLE_NAME = os.environ.get('VIDEOS_TABLE_NAME', 'Videos')
HIGHLIGHT_TASKS_TABLE_NAME = os.environ.get('HIGHLIGHT_TASKS_TABLE_NAME', 'HighlightTasks')
SQS_HIGHLIGHT_QUEUE_URL = os.environ.get('SQS_HIGHLIGHT_QUEUE_URL', '')


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """AWS Lambda 入口"""
    logger.info("Highlight handler invoked")

    # API Gateway 请求处理
    route_key = event.get('routeKey', '')
    path_params = event.get('pathParameters', {}) or {}
    video_id = path_params.get('videoId')
    http_context = event.get('requestContext', {}).get('http', {})
    method = http_context.get('method', 'GET')

    logger.info(f"Route: {route_key}, Method: {method}, VideoId: {video_id}")

    if not video_id:
        return _error_response(400, "Missing videoId")

    try:
        if method == 'POST' and 'generate-highlights' in route_key:
            body = json.loads(event.get('body', '{}') or '{}')
            prompt = body.get('prompt', '')
            if not prompt:
                return _error_response(400, "Missing prompt")
            return _submit_highlight_task(video_id, prompt)

        elif method == 'GET' and 'highlight-status' in route_key:
            return _get_highlight_status(video_id)

        else:
            return _error_response(404, "Not found")

    except VideoNotFoundError as e:
        return _error_response(404, str(e))
    except InvalidVideoStatusError as e:
        return _error_response(409, str(e))
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return _error_response(500, "Internal server error")


def _submit_highlight_task(video_id: str, prompt: str) -> Dict[str, Any]:
    """提交高光分析任务到 SQS"""
    dynamodb = boto3.client('dynamodb')
    sqs = boto3.client('sqs')

    # 获取视频信息
    response = dynamodb.get_item(
        TableName=VIDEOS_TABLE_NAME,
        Key={'video_id': {'S': video_id}}
    )
    item = response.get('Item')
    if not item:
        raise VideoNotFoundError(f"Video not found: {video_id}")

    status = item.get('status', {}).get('S', 'uploaded')
    allowed = ['uploaded', 'indexed', 'analysis_failed', 'render_failed']
    if status not in allowed:
        raise InvalidVideoStatusError(f"Cannot generate highlights. Current status: {status}")

    # 生成任务 ID
    task_id = f"hl_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc).isoformat()

    # 更新视频状态为分析中
    dynamodb.update_item(
        TableName=VIDEOS_TABLE_NAME,
        Key={'video_id': {'S': video_id}},
        UpdateExpression="SET #status = :status, highlight_prompt = :prompt, highlight_task_id = :task_id REMOVE error_message",
        ExpressionAttributeNames={'#status': 'status'},
        ExpressionAttributeValues={
            ':status': {'S': 'analyzing'},
            ':prompt': {'S': prompt},
            ':task_id': {'S': task_id}
        }
    )

    # 创建任务记录
    dynamodb.put_item(
        TableName=HIGHLIGHT_TASKS_TABLE_NAME,
        Item={
            'task_id': {'S': task_id},
            'video_id': {'S': video_id},
            'status': {'S': 'pending'},
            'progress': {'N': '0'},
            'prompt': {'S': prompt},
            's3_bucket': item.get('s3_bucket', {'S': ''}),
            's3_key': item.get('s3_key', {'S': ''}),
            'duration': item.get('duration', {'N': '0'}),
            'created_at': {'S': now},
            'updated_at': {'S': now}
        }
    )

    # 提交任务到 SQS
    if SQS_HIGHLIGHT_QUEUE_URL:
        # 获取租户优先级
        tenant_id = item.get('tenant_id', {}).get('S', 'default')
        priority = _get_tenant_priority(tenant_id)

        message_body = json.dumps({
            'task_id': task_id,
            'video_id': video_id,
            'prompt': prompt,
            's3_bucket': item.get('s3_bucket', {}).get('S', ''),
            's3_key': item.get('s3_key', {}).get('S', ''),
            'duration': float(item.get('duration', {}).get('N', 0)),
            'priority': priority,
            'created_at': now
        })

        sqs.send_message(
            QueueUrl=SQS_HIGHLIGHT_QUEUE_URL,
            MessageBody=message_body,
            MessageGroupId=f"highlight-{video_id}",  # FIFO 队列需要
            MessageDeduplicationId=task_id
        )
        logger.info(f"Task {task_id} submitted to SQS for video {video_id}")
    else:
        logger.warning("SQS_HIGHLIGHT_QUEUE_URL not configured, task not submitted to queue")

    return _success_response({
        'task_id': task_id,
        'video_id': video_id,
        'status': 'analyzing',
        'message': '高光分析任务已提交，请稍后查询状态'
    }, 202)


def _get_tenant_priority(tenant_id: str) -> str:
    """获取租户优先级"""
    if not tenant_id or tenant_id == 'default':
        return 'standard'

    dynamodb = boto3.client('dynamodb')
    tenants_table = os.environ.get('TENANTS_TABLE_NAME', 'Tenants')

    try:
        response = dynamodb.get_item(
            TableName=tenants_table,
            Key={'tenant_id': {'S': tenant_id}}
        )
        item = response.get('Item')
        if item:
            tier = item.get('tier', {}).get('S', 'basic')
            # 映射租户等级到优先级
            tier_to_priority = {
                'enterprise': 'high',
                'premium': 'high',
                'basic': 'standard',
                'free': 'low'
            }
            return tier_to_priority.get(tier, 'standard')
    except Exception as e:
        logger.warning(f"Failed to get tenant priority: {e}")

    return 'standard'


def _get_highlight_status(video_id: str) -> Dict[str, Any]:
    """获取高光生成状态"""
    dynamodb = boto3.client('dynamodb')

    # 获取视频信息
    response = dynamodb.get_item(
        TableName=VIDEOS_TABLE_NAME,
        Key={'video_id': {'S': video_id}}
    )
    item = response.get('Item')
    if not item:
        raise VideoNotFoundError(f"Video not found: {video_id}")

    status = item.get('status', {}).get('S', 'uploaded')
    task_id = item.get('highlight_task_id', {}).get('S')

    result = {
        'video_id': video_id,
        'status': status,
        'progress': 0,
        'error_message': item.get('error_message', {}).get('S')
    }

    # 如果有任务 ID，获取任务详情
    if task_id:
        try:
            task_response = dynamodb.get_item(
                TableName=HIGHLIGHT_TASKS_TABLE_NAME,
                Key={'task_id': {'S': task_id}}
            )
            task_item = task_response.get('Item')
            if task_item:
                result['task_id'] = task_id
                result['progress'] = int(task_item.get('progress', {}).get('N', 0))
                result['stage'] = task_item.get('stage', {}).get('S', '')
                result['stage_message'] = task_item.get('stage_message', {}).get('S', '')
        except Exception as e:
            logger.warning(f"Failed to get task details: {e}")

    # 如果分析完成，返回结果
    if status == 'rendered':
        result['summary'] = item.get('highlight_summary', {}).get('S', '')
        result['highlight_count'] = int(item.get('highlight_count', {}).get('N', 0))
        highlights_str = item.get('highlights', {}).get('S', '[]')
        try:
            result['highlights'] = json.loads(highlights_str)
        except:
            result['highlights'] = []

    return _success_response(result)


class VideoNotFoundError(Exception):
    pass


class InvalidVideoStatusError(Exception):
    pass


def _success_response(data: Dict, status: int = 200) -> Dict[str, Any]:
    return {
        'statusCode': status,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*'
        },
        'body': json.dumps(data)
    }


def _error_response(status: int, message: str) -> Dict[str, Any]:
    return {
        'statusCode': status,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*'
        },
        'body': json.dumps({'error': message})
    }
