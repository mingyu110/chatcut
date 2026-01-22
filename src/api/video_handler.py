"""
Video Handler API

处理视频资源的 CRUD API。
GET /api/v1/videos - 列出所有视频
GET /api/v1/videos/{videoId} - 获取视频详情
DELETE /api/v1/videos/{videoId} - 删除视频
"""

import json
import logging
import os
from datetime import datetime, timezone
from typing import Dict, Any, Optional

import boto3
from botocore.exceptions import ClientError

from ..middleware.auth_middleware import AuthMiddleware, AuthMiddlewareError

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# 环境变量
VIDEOS_TABLE_NAME = os.environ.get('VIDEOS_TABLE_NAME', 'Videos')
S3_BUCKET_NAME = os.environ.get('VIDEO_BUCKET_NAME', '')


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """AWS Lambda 入口"""
    logger.info("Video handler invoked", extra={"event": event})

    try:
        # 认证
        auth_middleware = AuthMiddleware()
        try:
            auth_context = auth_middleware.authenticate(event)
        except AuthMiddlewareError as e:
            logger.warning(f"Authentication failed: {e}")
            return _error_response(e.status_code, str(e))

        # 获取请求信息
        route_key = event.get('routeKey', '')
        path_params = event.get('pathParameters', {}) or {}
        video_id = path_params.get('videoId')
        http_context = event.get('requestContext', {}).get('http', {})
        method = http_context.get('method', 'GET')

        logger.info(f"Route: {route_key}, Method: {method}, VideoId: {video_id}")

        # 获取 tenant_id (使用 user_id 作为 fallback)
        tenant_id = auth_context.tenant_id or auth_context.user_id
        user_id = auth_context.user_id

        # 路由分发
        if method == 'GET' and not video_id:
            # GET /videos - 列表
            return _list_videos(tenant_id, user_id)

        elif method == 'GET' and video_id:
            # GET /videos/{videoId} - 详情
            return _get_video(video_id, tenant_id, user_id)

        elif method == 'DELETE' and video_id:
            # DELETE /videos/{videoId} - 删除
            return _delete_video(video_id, tenant_id, user_id)

        else:
            return _error_response(404, "Not found")

    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return _error_response(500, "Internal server error")


def _list_videos(tenant_id: str, user_id: str) -> Dict[str, Any]:
    """列出所有视频"""
    dynamodb = boto3.client('dynamodb')

    try:
        # 使用 scan 并过滤 tenant_id 或 user_id
        # 注意: 生产环境应使用 GSI 进行查询
        response = dynamodb.scan(
            TableName=VIDEOS_TABLE_NAME,
            FilterExpression="tenant_id = :tenant_id OR user_id = :user_id",
            ExpressionAttributeValues={
                ':tenant_id': {'S': tenant_id},
                ':user_id': {'S': user_id}
            }
        )

        items = response.get('Items', [])
        videos = []

        for item in items:
            video = _parse_video_item(item)
            videos.append(video)

        # 按创建时间倒序排序
        videos.sort(key=lambda x: x.get('created_at', ''), reverse=True)

        logger.info(f"Listed {len(videos)} videos for tenant {tenant_id}")
        return _success_response({'videos': videos})

    except ClientError as e:
        logger.error(f"DynamoDB error: {e}")
        return _error_response(500, "Database error")


def _get_video(video_id: str, tenant_id: str, user_id: str) -> Dict[str, Any]:
    """获取视频详情"""
    dynamodb = boto3.client('dynamodb')

    try:
        response = dynamodb.get_item(
            TableName=VIDEOS_TABLE_NAME,
            Key={'video_id': {'S': video_id}}
        )

        item = response.get('Item')
        if not item:
            return _error_response(404, f"Video not found: {video_id}")

        # 检查访问权限
        video_tenant_id = item.get('tenant_id', {}).get('S', '')
        video_user_id = item.get('user_id', {}).get('S', '')

        if video_tenant_id != tenant_id and video_user_id != user_id:
            return _error_response(403, "Access denied")

        video = _parse_video_item(item)

        logger.info(f"Retrieved video {video_id}")
        return _success_response(video)

    except ClientError as e:
        logger.error(f"DynamoDB error: {e}")
        return _error_response(500, "Database error")


def _delete_video(video_id: str, tenant_id: str, user_id: str) -> Dict[str, Any]:
    """删除视频"""
    dynamodb = boto3.client('dynamodb')
    s3 = boto3.client('s3')

    try:
        # 获取视频信息
        response = dynamodb.get_item(
            TableName=VIDEOS_TABLE_NAME,
            Key={'video_id': {'S': video_id}}
        )

        item = response.get('Item')
        if not item:
            return _error_response(404, f"Video not found: {video_id}")

        # 检查访问权限
        video_tenant_id = item.get('tenant_id', {}).get('S', '')
        video_user_id = item.get('user_id', {}).get('S', '')

        if video_tenant_id != tenant_id and video_user_id != user_id:
            return _error_response(403, "Access denied")

        # 删除 S3 文件
        s3_bucket = item.get('s3_bucket', {}).get('S', '') or S3_BUCKET_NAME
        s3_key = item.get('s3_key', {}).get('S', '')

        if s3_bucket and s3_key:
            try:
                s3.delete_object(Bucket=s3_bucket, Key=s3_key)
                logger.info(f"Deleted S3 object: s3://{s3_bucket}/{s3_key}")
            except ClientError as e:
                logger.warning(f"Failed to delete S3 object: {e}")
                # 继续删除 DynamoDB 记录

        # 删除 DynamoDB 记录
        dynamodb.delete_item(
            TableName=VIDEOS_TABLE_NAME,
            Key={'video_id': {'S': video_id}}
        )

        logger.info(f"Deleted video {video_id}")
        return _success_response({'message': f"Video {video_id} deleted successfully"})

    except ClientError as e:
        logger.error(f"Error deleting video: {e}")
        return _error_response(500, "Failed to delete video")


def _generate_presigned_url(bucket: str, key: str, expiration: int = 3600) -> Optional[str]:
    """生成 S3 presigned URL"""
    if not bucket or not key:
        return None
    try:
        s3 = boto3.client('s3')
        url = s3.generate_presigned_url(
            'get_object',
            Params={'Bucket': bucket, 'Key': key},
            ExpiresIn=expiration
        )
        return url
    except ClientError as e:
        logger.warning(f"Failed to generate presigned URL: {e}")
        return None


def _parse_video_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """解析 DynamoDB 视频项为 API 响应格式"""
    video_id = item.get('video_id', {}).get('S', '')
    status = item.get('status', {}).get('S', 'uploaded')
    s3_bucket = item.get('s3_bucket', {}).get('S', '')
    s3_key = item.get('s3_key', {}).get('S', '')

    # 生成视频播放的 presigned URL
    video_url = _generate_presigned_url(s3_bucket, s3_key)

    video = {
        'id': video_id,
        'name': item.get('filename', {}).get('S', ''),
        'status': status,
        'file_size': int(item.get('file_size', {}).get('N', 0)),
        'duration': float(item.get('duration', {}).get('N', 0)),
        'format': item.get('format', {}).get('S', ''),
        'resolution': item.get('resolution', {}).get('S', ''),
        'created_at': item.get('upload_time', {}).get('S', ''),
        'updated_at': item.get('updated_at', {}).get('S', '') or item.get('upload_time', {}).get('S', ''),
        'thumbnail_url': item.get('thumbnail_url', {}).get('S') or None,
        'video_url': video_url,
        's3_bucket': s3_bucket,
        's3_key': s3_key,
    }

    # 如果是分析状态，添加分析信息
    if status == 'analyzing':
        video['highlight_prompt'] = item.get('highlight_prompt', {}).get('S', '')
        video['highlight_task_id'] = item.get('highlight_task_id', {}).get('S', '')

    # 如果分析完成，添加结果
    if status == 'rendered':
        video['highlight_summary'] = item.get('highlight_summary', {}).get('S', '')
        video['highlight_count'] = int(item.get('highlight_count', {}).get('N', 0))
        highlights_str = item.get('highlights', {}).get('S', '[]')
        try:
            video['highlights'] = json.loads(highlights_str)
        except:
            video['highlights'] = []

    # 如果有错误信息
    if item.get('error_message', {}).get('S'):
        video['error_message'] = item.get('error_message', {}).get('S', '')

    # 渲染状态
    render_status = item.get('render_status', {}).get('S')
    if render_status:
        video['render_status'] = render_status

    return video


def _success_response(data: Dict, status: int = 200) -> Dict[str, Any]:
    return {
        'statusCode': status,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type,Authorization',
            'Access-Control-Allow-Methods': 'GET,DELETE,OPTIONS'
        },
        'body': json.dumps(data)
    }


def _error_response(status: int, message: str) -> Dict[str, Any]:
    return {
        'statusCode': status,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type,Authorization',
            'Access-Control-Allow-Methods': 'GET,DELETE,OPTIONS'
        },
        'body': json.dumps({'error': message})
    }
