"""
Render Highlight Handler API

处理高光视频渲染请求的 API 处理器。
POST /api/v1/videos/{video_id}/render-highlights - 触发 Remotion Lambda 渲染
GET /api/v1/videos/{video_id}/render-status - 查询渲染状态
"""

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from math import ceil
from typing import Dict, Any, Optional

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# 环境变量
VIDEOS_TABLE_NAME = os.environ.get('VIDEOS_TABLE_NAME', 'Videos')
RENDER_JOBS_TABLE_NAME = os.environ.get('RENDER_JOBS_TABLE_NAME', 'RenderJobs')
# remotion-invoker Lambda 函数名（中间层，使用 Remotion SDK）
REMOTION_INVOKER_FUNCTION = os.environ.get('REMOTION_INVOKER_FUNCTION', 'chatcut-remotion-invoker')
REMOTION_OUTPUT_BUCKET = os.environ.get('REMOTION_OUTPUT_BUCKET', 'remotionlambda-useast1-ut56s6bsgo')
# CloudFront 分发域名，用于访问私有 S3 桶中的渲染输出
CLOUDFRONT_DOMAIN = os.environ.get('CLOUDFRONT_DOMAIN', 'd2xylzf6efisyx.cloudfront.net')


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """AWS Lambda 入口"""
    logger.info("Render highlight handler invoked")

    route_key = event.get('routeKey', '')
    path_params = event.get('pathParameters', {}) or {}
    video_id = path_params.get('videoId')
    http_context = event.get('requestContext', {}).get('http', {})
    method = http_context.get('method', 'GET')

    logger.info(f"Route: {route_key}, Method: {method}, VideoId: {video_id}")

    if not video_id:
        return _error_response(400, "Missing videoId")

    try:
        if method == 'POST' and 'render-highlights' in route_key:
            body = json.loads(event.get('body', '{}') or '{}')
            return _start_render(video_id, body)
        elif method == 'GET' and 'render-status' in route_key:
            return _get_render_status(video_id)
        elif method == 'GET' and 'download-highlight' in route_key:
            return _download_highlight(video_id)
        else:
            return _error_response(404, "Not found")

    except VideoNotFoundError as e:
        return _error_response(404, str(e))
    except HighlightsNotReadyError as e:
        return _error_response(409, str(e))
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return _error_response(500, "Internal server error")


def _start_render(video_id: str, body: Dict[str, Any]) -> Dict[str, Any]:
    """通过 remotion-invoker 中间层启动渲染"""
    dynamodb = boto3.client('dynamodb')
    lambda_client = boto3.client('lambda')
    s3 = boto3.client('s3')

    # 获取视频信息
    response = dynamodb.get_item(
        TableName=VIDEOS_TABLE_NAME,
        Key={'video_id': {'S': video_id}}
    )
    item = response.get('Item')
    if not item:
        raise VideoNotFoundError(f"Video not found: {video_id}")

    status = item.get('status', {}).get('S', '')
    if status != 'rendered':
        raise HighlightsNotReadyError(f"高光分析未完成，当前状态: {status}")

    highlights_str = item.get('highlights', {}).get('S', '[]')
    try:
        highlights = json.loads(highlights_str)
    except:
        highlights = []

    if not highlights:
        raise HighlightsNotReadyError("没有可用的高光片段")

    # 生成 presigned URL（有效期 1 小时）
    s3_bucket = item.get('s3_bucket', {}).get('S', '')
    s3_key = item.get('s3_key', {}).get('S', '')
    video_url = _generate_presigned_url(s3, s3_bucket, s3_key, 3600)

    # 构建场景列表
    resolution = body.get('resolution', '1080p')
    transition = body.get('transition', 'crossfade')

    scenes = []
    for i, h in enumerate(highlights):
        scenes.append({
            "src": video_url,
            "startTime": h.get('start_time', 0),
            "endTime": h.get('end_time', 0),
            "sceneId": f"highlight_{i}"
        })

    render_id = f"rnd_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc).isoformat()

    # 调用 remotion-invoker Lambda（使用 Remotion SDK）
    invoker_payload = {
        "action": "render",
        "videoId": video_id,
        "renderId": render_id,
        "scenes": scenes,
        "transition": transition,
        "transitionDuration": 15,
        "resolution": resolution,
        "outName": f"renders/{video_id}/{render_id}/highlight.mp4"
    }

    logger.info(f"Invoking remotion-invoker: {REMOTION_INVOKER_FUNCTION}")

    remotion_render_id = ''
    bucket_name = REMOTION_OUTPUT_BUCKET

    try:
        invoker_response = lambda_client.invoke(
            FunctionName=REMOTION_INVOKER_FUNCTION,
            InvocationType='RequestResponse',
            Payload=json.dumps(invoker_payload)
        )
        response_payload = json.loads(invoker_response['Payload'].read())

        # remotion-invoker 返回格式: {statusCode: 200, body: JSON字符串}
        if response_payload.get('statusCode') == 200:
            result_body = json.loads(response_payload.get('body', '{}'))
            remotion_render_id = result_body.get('renderId', '')
            bucket_name = result_body.get('bucketName', REMOTION_OUTPUT_BUCKET)
            logger.info(f"Remotion render started: {remotion_render_id}")
        else:
            error_body = json.loads(response_payload.get('body', '{}'))
            logger.error(f"Remotion invoker error: {error_body}")
    except Exception as e:
        logger.error(f"Remotion invoker invocation failed: {e}")

    # 保存渲染任务记录
    dynamodb.put_item(
        TableName=RENDER_JOBS_TABLE_NAME,
        Item={
            'job_id': {'S': render_id},
            'video_id': {'S': video_id},
            'status': {'S': 'rendering'},
            'progress': {'N': '0'},
            'remotion_render_id': {'S': remotion_render_id},
            'bucket_name': {'S': bucket_name},
            'resolution': {'S': resolution},
            'transition': {'S': transition},
            'highlight_count': {'N': str(len(highlights))},
            'created_at': {'S': now},
            'updated_at': {'S': now}
        }
    )

    # 更新视频状态
    dynamodb.update_item(
        TableName=VIDEOS_TABLE_NAME,
        Key={'video_id': {'S': video_id}},
        UpdateExpression="SET render_job_id = :job_id, render_status = :status",
        ExpressionAttributeValues={
            ':job_id': {'S': render_id},
            ':status': {'S': 'rendering'}
        }
    )

    return _success_response({
        'render_id': render_id,
        'video_id': video_id,
        'status': 'rendering',
        'message': '渲染任务已提交'
    }, 202)


def _get_render_status(video_id: str) -> Dict[str, Any]:
    """查询渲染状态"""
    dynamodb = boto3.client('dynamodb')
    lambda_client = boto3.client('lambda')
    s3 = boto3.client('s3')

    # 获取视频信息
    response = dynamodb.get_item(
        TableName=VIDEOS_TABLE_NAME,
        Key={'video_id': {'S': video_id}}
    )
    item = response.get('Item')
    if not item:
        raise VideoNotFoundError(f"Video not found: {video_id}")

    render_job_id = item.get('render_job_id', {}).get('S')
    if not render_job_id:
        return _success_response({
            'video_id': video_id,
            'status': 'not_started',
            'progress': 0,
            'message': '尚未开始渲染'
        })

    # 获取渲染任务详情
    job_response = dynamodb.get_item(
        TableName=RENDER_JOBS_TABLE_NAME,
        Key={'job_id': {'S': render_job_id}}
    )
    job_item = job_response.get('Item')
    if not job_item:
        return _success_response({
            'video_id': video_id,
            'render_id': render_job_id,
            'status': 'unknown',
            'progress': 0
        })

    status = job_item.get('status', {}).get('S', 'unknown')
    progress = int(job_item.get('progress', {}).get('N', 0))
    # 支持 output_url 和 output_s3_key 两个字段
    output_url = job_item.get('output_url', {}).get('S')
    output_s3_key = job_item.get('output_s3_key', {}).get('S')
    remotion_render_id = job_item.get('remotion_render_id', {}).get('S', '')
    bucket_name = job_item.get('bucket_name', {}).get('S', REMOTION_OUTPUT_BUCKET)

    # 如果还在渲染中，通过 remotion-invoker 查询进度
    if status == 'rendering' and remotion_render_id and REMOTION_INVOKER_FUNCTION:
        try:
            progress_payload = {
                "action": "progress",
                "remotionRenderId": remotion_render_id
            }
            progress_response = lambda_client.invoke(
                FunctionName=REMOTION_INVOKER_FUNCTION,
                InvocationType='RequestResponse',
                Payload=json.dumps(progress_payload)
            )
            response_payload = json.loads(progress_response['Payload'].read())

            if response_payload.get('statusCode') == 200:
                result_body = json.loads(response_payload.get('body', '{}'))

                if result_body.get('done'):
                    # 渲染完成
                    status = 'completed'
                    progress = 100
                    output_file = result_body.get('outputUrl', '')
                    # 从 S3 URL 提取 key
                    # URL 格式: https://s3.us-east-1.amazonaws.com/bucket-name/renders/...
                    # 需要去掉 bucket 名称，只保留 renders/... 部分
                    if output_file and 'renders/' in output_file:
                        # 找到 renders/ 的位置，从那里开始截取
                        renders_idx = output_file.find('renders/')
                        output_s3_key = output_file[renders_idx:].split('?')[0]
                        output_url = f"https://{CLOUDFRONT_DOMAIN}/{output_s3_key}"
                    _update_render_job(dynamodb, render_job_id, status, progress, output_url, None, output_s3_key)
                elif result_body.get('error'):
                    # 渲染失败
                    status = 'failed'
                    error_msg = result_body.get('error', 'Unknown error')
                    _update_render_job(dynamodb, render_job_id, status, progress, None, error_msg)
                else:
                    # 渲染中
                    progress = result_body.get('progress', 0)
                    _update_render_job(dynamodb, render_job_id, status, progress)
            else:
                logger.warning(f"Progress query failed: {response_payload}")

        except Exception as e:
            logger.warning(f"Failed to get Remotion progress: {e}")

    # 如果状态为 completed，检查文件是否存在并生成正确的 URL
    if status == 'completed':
        # 优先使用 output_s3_key 构建 CloudFront URL
        if output_s3_key and not output_url:
            output_url = f"https://{CLOUDFRONT_DOMAIN}/{output_s3_key}"

        # 验证文件是否存在
        if output_s3_key:
            try:
                s3.head_object(Bucket=bucket_name, Key=output_s3_key)
                logger.info(f"Render output file exists: s3://{bucket_name}/{output_s3_key}")
            except ClientError as e:
                error_code = e.response['Error']['Code']
                # S3 head_object 对不存在的对象返回 404 或 NoSuchKey
                if error_code in ('404', 'NoSuchKey'):
                    # 文件不存在，可能是 S3 桶被重建过
                    logger.warning(f"Render output file not found: s3://{bucket_name}/{output_s3_key}, error: {error_code}")
                    status = 'not_started'
                    progress = 0
                    output_url = None
                    # 清除旧的渲染记录
                    dynamodb.update_item(
                        TableName=VIDEOS_TABLE_NAME,
                        Key={'video_id': {'S': video_id}},
                        UpdateExpression="REMOVE render_job_id, render_status"
                    )
                else:
                    logger.error(f"S3 head_object error: {error_code} - {e}")

    result = {
        'video_id': video_id,
        'render_id': render_job_id,
        'status': status,
        'progress': progress
    }

    if output_url:
        result['output_url'] = output_url
    if job_item.get('error_message', {}).get('S'):
        result['error_message'] = job_item.get('error_message', {}).get('S')

    return _success_response(result)


def _download_highlight(video_id: str) -> Dict[str, Any]:
    """生成高光视频下载链接"""
    dynamodb = boto3.client('dynamodb')
    s3 = boto3.client('s3')

    # 获取视频信息
    response = dynamodb.get_item(
        TableName=VIDEOS_TABLE_NAME,
        Key={'video_id': {'S': video_id}}
    )
    item = response.get('Item')
    if not item:
        raise VideoNotFoundError(f"Video not found: {video_id}")

    render_job_id = item.get('render_job_id', {}).get('S')
    if not render_job_id:
        return _error_response(404, "没有渲染任务")

    # 获取渲染任务详情
    job_response = dynamodb.get_item(
        TableName=RENDER_JOBS_TABLE_NAME,
        Key={'job_id': {'S': render_job_id}}
    )
    job_item = job_response.get('Item')
    if not job_item:
        return _error_response(404, "渲染任务不存在")

    status = job_item.get('status', {}).get('S', '')
    if status != 'completed':
        return _error_response(400, f"渲染尚未完成，当前状态: {status}")

    output_s3_key = job_item.get('output_s3_key', {}).get('S')
    bucket_name = job_item.get('bucket_name', {}).get('S', REMOTION_OUTPUT_BUCKET)

    if not output_s3_key:
        return _error_response(404, "渲染输出文件不存在")

    # 生成带有 Content-Disposition: attachment 的 presigned URL
    try:
        # 从视频标题生成文件名，如果没有则使用默认名称
        video_title = item.get('title', {}).get('S', 'highlight')
        # 清理文件名中的非法字符
        safe_title = "".join(c for c in video_title if c.isalnum() or c in (' ', '-', '_')).strip()
        if not safe_title:
            safe_title = 'highlight'
        filename = f"{safe_title}_highlight.mp4"

        download_url = s3.generate_presigned_url(
            'get_object',
            Params={
                'Bucket': bucket_name,
                'Key': output_s3_key,
                'ResponseContentDisposition': f'attachment; filename="{filename}"'
            },
            ExpiresIn=3600  # 1小时有效期
        )

        logger.info(f"Generated download URL for video {video_id}, key: {output_s3_key}")

        return _success_response({
            'video_id': video_id,
            'download_url': download_url,
            'filename': filename,
            'expires_in': 3600
        })

    except ClientError as e:
        logger.error(f"Failed to generate download URL: {e}")
        return _error_response(500, "生成下载链接失败")


def _update_render_job(dynamodb, job_id: str, status: str, progress: int,
                       output_url: Optional[str] = None, error_message: Optional[str] = None,
                       output_s3_key: Optional[str] = None):
    """更新渲染任务状态"""
    now = datetime.now(timezone.utc).isoformat()
    update_expr = "SET #status = :status, progress = :progress, updated_at = :updated"
    expr_values = {
        ':status': {'S': status},
        ':progress': {'N': str(progress)},
        ':updated': {'S': now}
    }

    if output_url:
        update_expr += ", output_url = :url"
        expr_values[':url'] = {'S': output_url}
    if error_message:
        update_expr += ", error_message = :error"
        expr_values[':error'] = {'S': error_message}
    if output_s3_key:
        update_expr += ", output_s3_key = :s3key"
        expr_values[':s3key'] = {'S': output_s3_key}

    dynamodb.update_item(
        TableName=RENDER_JOBS_TABLE_NAME,
        Key={'job_id': {'S': job_id}},
        UpdateExpression=update_expr,
        ExpressionAttributeNames={'#status': 'status'},
        ExpressionAttributeValues=expr_values
    )


def _generate_presigned_url(s3, bucket: str, key: str, expiration: int = 3600) -> Optional[str]:
    """生成 S3 presigned URL"""
    if not bucket or not key:
        return None
    try:
        return s3.generate_presigned_url(
            'get_object',
            Params={'Bucket': bucket, 'Key': key},
            ExpiresIn=expiration
        )
    except ClientError as e:
        logger.warning(f"Failed to generate presigned URL: {e}")
        return None


def _calculate_frames_per_lambda(duration_seconds: float) -> int:
    """根据视频时长计算最优 framesPerLambda"""
    if duration_seconds <= 60:
        return 20
    elif duration_seconds <= 300:
        return 30
    elif duration_seconds <= 1800:
        return 40
    else:
        return 50


def _get_composition_id(resolution: str) -> str:
    """根据分辨率选择 Composition"""
    return {
        "720p": "Highlight720p",
        "1080p": "Highlight",
        "4k": "Highlight4K"
    }.get(resolution, "Highlight")


class VideoNotFoundError(Exception):
    pass


class HighlightsNotReadyError(Exception):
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
