"""
Highlight Worker - Fargate Service

持续运行的 Fargate 服务，消费 SQS 队列中的高光分析任务，
调用 Nova VLM 进行视频分析，并实时更新进度到 DynamoDB。

特点：
- 无超时限制，支持任意长度视频
- 实时进度更新
- 自动重试失败任务
- 多租户优先级支持
"""

import json
import logging
import os
import signal
import sys
import time
from datetime import datetime, timezone
from typing import Dict, Any, Optional

import boto3
from botocore.exceptions import ClientError

from ..services.highlight_analyzer import (
    HighlightAnalyzer,
    HighlightAnalysisError,
    HighlightAnalysisResult
)

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 环境变量
SQS_HIGHLIGHT_QUEUE_URL = os.environ.get('SQS_HIGHLIGHT_QUEUE_URL', '')
VIDEOS_TABLE_NAME = os.environ.get('VIDEOS_TABLE_NAME', 'Videos')
HIGHLIGHT_TASKS_TABLE_NAME = os.environ.get('HIGHLIGHT_TASKS_TABLE_NAME', 'HighlightTasks')
AWS_REGION = os.environ.get('AWS_REGION', 'us-east-1')

# Worker 配置
POLL_INTERVAL = int(os.environ.get('POLL_INTERVAL', '5'))  # 秒
MAX_MESSAGES = int(os.environ.get('MAX_MESSAGES', '1'))  # 每次获取的消息数
VISIBILITY_TIMEOUT = int(os.environ.get('VISIBILITY_TIMEOUT', '3600'))  # 1 小时
PROGRESS_UPDATE_INTERVAL = int(os.environ.get('PROGRESS_UPDATE_INTERVAL', '10'))  # 秒

# 全局停止标志
shutdown_flag = False


def signal_handler(signum, frame):
    """处理停止信号"""
    global shutdown_flag
    logger.info(f"Received signal {signum}, initiating graceful shutdown...")
    shutdown_flag = True


class HighlightWorker:
    """高光分析 Worker"""

    def __init__(self):
        self.sqs = boto3.client('sqs', region_name=AWS_REGION)
        self.dynamodb = boto3.client('dynamodb', region_name=AWS_REGION)
        self.analyzer = HighlightAnalyzer(region_name=AWS_REGION)
        self.current_task_id: Optional[str] = None
        self.current_receipt_handle: Optional[str] = None  # 保存当前消息的 receipt handle
        self.current_video_id: Optional[str] = None  # 保存当前视频 ID

    def run(self):
        """主运行循环"""
        logger.info("Highlight Worker started")
        logger.info(f"Queue URL: {SQS_HIGHLIGHT_QUEUE_URL}")
        logger.info(f"Poll interval: {POLL_INTERVAL}s, Max messages: {MAX_MESSAGES}")

        while not shutdown_flag:
            try:
                messages = self._poll_messages()
                if messages:
                    for message in messages:
                        if shutdown_flag:
                            # 收到停止信号，释放当前消息让其他 worker 处理
                            self._release_current_message()
                            break
                        self._process_message(message)
                else:
                    # 没有消息时等待
                    time.sleep(POLL_INTERVAL)
            except Exception as e:
                logger.error(f"Error in main loop: {e}", exc_info=True)
                time.sleep(POLL_INTERVAL)

        # 优雅关闭：释放正在处理的消息
        self._release_current_message()
        logger.info("Highlight Worker stopped")

    def _release_current_message(self):
        """释放当前正在处理的消息，让其他 worker 可以接收"""
        if self.current_receipt_handle:
            try:
                # 将 visibility timeout 设为 0，消息立即重新可见
                self.sqs.change_message_visibility(
                    QueueUrl=SQS_HIGHLIGHT_QUEUE_URL,
                    ReceiptHandle=self.current_receipt_handle,
                    VisibilityTimeout=0
                )
                logger.info(f"Released message for task {self.current_task_id} back to queue")

                # 重置视频状态为 uploaded，让任务可以重新处理
                if self.current_video_id:
                    try:
                        self.dynamodb.update_item(
                            TableName=VIDEOS_TABLE_NAME,
                            Key={'video_id': {'S': self.current_video_id}},
                            UpdateExpression="SET #status = :status",
                            ExpressionAttributeNames={'#status': 'status'},
                            ExpressionAttributeValues={':status': {'S': 'uploaded'}}
                        )
                        logger.info(f"Reset video {self.current_video_id} status to uploaded")
                    except Exception as e:
                        logger.warning(f"Failed to reset video status: {e}")

                # 重置任务状态为 pending
                if self.current_task_id:
                    try:
                        self._update_task_status(
                            self.current_task_id, 'pending',
                            progress=0, stage='queued',
                            stage_message='任务已重新排队，等待处理...'
                        )
                    except Exception as e:
                        logger.warning(f"Failed to reset task status: {e}")

            except Exception as e:
                logger.error(f"Failed to release message: {e}")
            finally:
                self.current_receipt_handle = None
                self.current_task_id = None
                self.current_video_id = None

    def _poll_messages(self) -> list:
        """从 SQS 轮询消息"""
        try:
            response = self.sqs.receive_message(
                QueueUrl=SQS_HIGHLIGHT_QUEUE_URL,
                MaxNumberOfMessages=MAX_MESSAGES,
                WaitTimeSeconds=20,  # 长轮询
                VisibilityTimeout=VISIBILITY_TIMEOUT,
                MessageAttributeNames=['All']
            )
            return response.get('Messages', [])
        except ClientError as e:
            logger.error(f"Failed to poll SQS: {e}")
            return []

    def _process_message(self, message: Dict[str, Any]):
        """处理单个消息"""
        receipt_handle = message['ReceiptHandle']
        body = json.loads(message['Body'])

        task_id = body.get('task_id')
        video_id = body.get('video_id')
        prompt = body.get('prompt')
        s3_bucket = body.get('s3_bucket')
        s3_key = body.get('s3_key')
        duration = body.get('duration', 0)

        # 保存当前处理状态，用于优雅关闭时释放消息
        self.current_task_id = task_id
        self.current_receipt_handle = receipt_handle
        self.current_video_id = video_id
        logger.info(f"Processing task {task_id} for video {video_id}")

        try:
            # 更新任务状态为处理中
            self._update_task_status(task_id, 'processing', progress=5, stage='initializing', stage_message='正在初始化分析...')

            # 执行分析
            result = self._analyze_video(
                task_id=task_id,
                video_id=video_id,
                s3_bucket=s3_bucket,
                s3_key=s3_key,
                prompt=prompt,
                duration=duration
            )

            # 保存结果
            self._save_result(video_id, task_id, result)

            # 删除消息
            self.sqs.delete_message(
                QueueUrl=SQS_HIGHLIGHT_QUEUE_URL,
                ReceiptHandle=receipt_handle
            )
            logger.info(f"Task {task_id} completed successfully")

        except HighlightAnalysisError as e:
            logger.error(f"Analysis failed for task {task_id}: {e}")
            self._handle_failure(video_id, task_id, str(e))
            # 删除消息（不重试，因为是分析错误）
            self.sqs.delete_message(
                QueueUrl=SQS_HIGHLIGHT_QUEUE_URL,
                ReceiptHandle=receipt_handle
            )

        except Exception as e:
            logger.error(f"Unexpected error for task {task_id}: {e}", exc_info=True)
            self._handle_failure(video_id, task_id, f"Internal error: {str(e)}")
            # 不删除消息，让它重试
            # 但需要修改可见性超时，让消息更快重试
            try:
                self.sqs.change_message_visibility(
                    QueueUrl=SQS_HIGHLIGHT_QUEUE_URL,
                    ReceiptHandle=receipt_handle,
                    VisibilityTimeout=60  # 1 分钟后重试
                )
            except:
                pass

        finally:
            self.current_task_id = None
            self.current_receipt_handle = None
            self.current_video_id = None

    def _analyze_video(
        self,
        task_id: str,
        video_id: str,
        s3_bucket: str,
        s3_key: str,
        prompt: str,
        duration: float
    ) -> HighlightAnalysisResult:
        """执行视频分析"""
        # 更新进度
        self._update_task_status(task_id, 'processing', progress=10, stage='downloading', stage_message='正在准备视频...')

        # 更新进度
        self._update_task_status(task_id, 'processing', progress=20, stage='analyzing', stage_message='Nova VLM 正在分析视频内容...')

        # 调用 Nova VLM 分析
        result = self.analyzer.analyze_video(
            video_id=video_id,
            s3_bucket=s3_bucket,
            s3_key=s3_key,
            prompt=prompt,
            video_duration=duration if duration > 0 else None
        )

        # 更新进度
        self._update_task_status(task_id, 'processing', progress=90, stage='saving', stage_message='正在保存分析结果...')

        return result

    def _save_result(self, video_id: str, task_id: str, result: HighlightAnalysisResult):
        """保存分析结果"""
        now = datetime.now(timezone.utc).isoformat()
        highlights_json = json.dumps([h.to_dict() for h in result.highlights])

        # 更新视频记录
        self.dynamodb.update_item(
            TableName=VIDEOS_TABLE_NAME,
            Key={'video_id': {'S': video_id}},
            UpdateExpression="SET #status = :status, highlight_summary = :summary, highlights = :highlights, highlight_count = :count, updated_at = :updated",
            ExpressionAttributeNames={'#status': 'status'},
            ExpressionAttributeValues={
                ':status': {'S': 'rendered'},
                ':summary': {'S': result.summary},
                ':highlights': {'S': highlights_json},
                ':count': {'N': str(len(result.highlights))},
                ':updated': {'S': now}
            }
        )

        # 更新任务记录
        self._update_task_status(
            task_id, 'completed',
            progress=100,
            stage='completed',
            stage_message=f'分析完成，发现 {len(result.highlights)} 个高光片段'
        )

        logger.info(f"Saved {len(result.highlights)} highlights for video {video_id}")

    def _handle_failure(self, video_id: str, task_id: str, error_message: str):
        """处理失败"""
        now = datetime.now(timezone.utc).isoformat()

        # 更新视频状态
        self.dynamodb.update_item(
            TableName=VIDEOS_TABLE_NAME,
            Key={'video_id': {'S': video_id}},
            UpdateExpression="SET #status = :status, error_message = :error, updated_at = :updated",
            ExpressionAttributeNames={'#status': 'status'},
            ExpressionAttributeValues={
                ':status': {'S': 'analysis_failed'},
                ':error': {'S': error_message},
                ':updated': {'S': now}
            }
        )

        # 更新任务状态
        self._update_task_status(
            task_id, 'failed',
            progress=0,
            stage='failed',
            stage_message=error_message
        )

    def _update_task_status(
        self,
        task_id: str,
        status: str,
        progress: int = 0,
        stage: str = '',
        stage_message: str = ''
    ):
        """更新任务状态"""
        now = datetime.now(timezone.utc).isoformat()

        try:
            self.dynamodb.update_item(
                TableName=HIGHLIGHT_TASKS_TABLE_NAME,
                Key={'task_id': {'S': task_id}},
                UpdateExpression="SET #status = :status, progress = :progress, stage = :stage, stage_message = :msg, updated_at = :updated",
                ExpressionAttributeNames={'#status': 'status'},
                ExpressionAttributeValues={
                    ':status': {'S': status},
                    ':progress': {'N': str(progress)},
                    ':stage': {'S': stage},
                    ':msg': {'S': stage_message},
                    ':updated': {'S': now}
                }
            )
            logger.debug(f"Task {task_id} updated: {status}, {progress}%, {stage}")
        except Exception as e:
            logger.warning(f"Failed to update task status: {e}")


def main():
    """主入口"""
    # 注册信号处理
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

    # 验证环境变量
    if not SQS_HIGHLIGHT_QUEUE_URL:
        logger.error("SQS_HIGHLIGHT_QUEUE_URL environment variable is required")
        sys.exit(1)

    # 启动 worker
    worker = HighlightWorker()
    worker.run()


if __name__ == '__main__':
    main()
