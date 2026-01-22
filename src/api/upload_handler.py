"""
Upload Handler

This module implements the POST /api/v1/videos/upload endpoint
for video upload with automatic pre-analysis triggering.

Requirements Implemented:
- Requirement 1: Automatic pre-analysis
  - 1.1: Automatically trigger pre-analysis when video upload completes
  - 1.2: Update video status to "pre_analyzing"
  - 1.5: Support arbitrary length videos (recommended max 4 hours)

The upload flow:
1. Client requests upload URL with video metadata
2. Handler generates presigned S3 URL and creates video record
3. Client uploads video directly to S3
4. S3 event triggers pre-analysis Lambda automatically
"""

import json
import logging
import os
import uuid
from dataclasses import dataclass, asdict
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError
from botocore.config import Config

from ..models.video import Video, VideoStatus
from ..middleware.auth_middleware import (
    AuthMiddleware,
    AuthMiddlewareError,
    inject_tenant_data,
)
from ..services.quota_service import QuotaService, QuotaExceededError


# Configure logging
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


# Supported video formats
SUPPORTED_FORMATS = {
    'video/mp4': 'mp4',
    'video/quicktime': 'mov',
    'video/x-msvideo': 'avi',
    'video/webm': 'webm',
    'video/x-matroska': 'mkv',
}

# Maximum file size (10GB)
MAX_FILE_SIZE = 10 * 1024 * 1024 * 1024

# Maximum video duration (4 hours in seconds)
MAX_VIDEO_DURATION = 4 * 60 * 60

# Presigned URL expiration (15 minutes)
PRESIGNED_URL_EXPIRATION = 900


@dataclass
class UploadRequest:
    """
    Request model for video upload API
    
    Based on design document API specification:
    POST /api/v1/videos/upload
    """
    
    filename: str
    content_type: str
    file_size: int
    duration: Optional[float] = None  # Video duration in seconds (optional)
    resolution: Optional[str] = None  # Video resolution (optional)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'UploadRequest':
        """Create UploadRequest from dictionary"""
        return cls(
            filename=data.get('filename', ''),
            content_type=data.get('content_type', ''),
            file_size=data.get('file_size', 0),
            duration=data.get('duration'),
            resolution=data.get('resolution'),
        )
    
    def validate(self) -> List[str]:
        """
        Validate the request
        
        Returns:
            List of validation error messages (empty if valid)
        """
        errors = []
        
        if not self.filename:
            errors.append("Filename is required")
        
        if not self.content_type:
            errors.append("Content type is required")
        elif self.content_type not in SUPPORTED_FORMATS:
            errors.append(
                f"Unsupported content type: {self.content_type}. "
                f"Supported formats: {', '.join(SUPPORTED_FORMATS.keys())}"
            )
        
        if self.file_size <= 0:
            errors.append("File size must be greater than 0")
        elif self.file_size > MAX_FILE_SIZE:
            errors.append(
                f"File size exceeds maximum allowed ({MAX_FILE_SIZE / (1024**3):.1f}GB)"
            )
        
        if self.duration is not None:
            if self.duration <= 0:
                errors.append("Duration must be greater than 0")
            elif self.duration > MAX_VIDEO_DURATION:
                errors.append(
                    f"Video duration exceeds maximum allowed ({MAX_VIDEO_DURATION / 3600:.0f} hours)"
                )
        
        return errors


@dataclass
class UploadResponse:
    """
    Response model for video upload API
    
    Based on design document API specification:
    POST /api/v1/videos/upload
    """
    
    video_id: str
    upload_url: str
    expires_in: int  # seconds
    s3_bucket: str
    s3_key: str
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON response"""
        return {
            'video_id': self.video_id,
            'upload_url': self.upload_url,
            'expires_in': self.expires_in,
            's3_bucket': self.s3_bucket,
            's3_key': self.s3_key,
        }


@dataclass
class S3EventTriggerConfig:
    """
    Configuration for S3 event trigger to auto-trigger pre-analysis
    
    This configuration is used to set up S3 bucket notifications
    that trigger the pre-analysis Lambda when videos are uploaded.
    """
    
    bucket_name: str
    prefix: str = "videos/"
    suffix: str = ""
    lambda_function_arn: Optional[str] = None
    
    def to_notification_config(self) -> Dict[str, Any]:
        """
        Generate S3 bucket notification configuration
        
        Returns:
            Dictionary for S3 put_bucket_notification_configuration
        """
        if not self.lambda_function_arn:
            return {}
        
        filter_rules = []
        if self.prefix:
            filter_rules.append({
                'Name': 'prefix',
                'Value': self.prefix
            })
        if self.suffix:
            filter_rules.append({
                'Name': 'suffix',
                'Value': self.suffix
            })
        
        return {
            'LambdaFunctionConfigurations': [
                {
                    'Id': 'PreAnalysisTrigger',
                    'LambdaFunctionArn': self.lambda_function_arn,
                    'Events': ['s3:ObjectCreated:*'],
                    'Filter': {
                        'Key': {
                            'FilterRules': filter_rules
                        }
                    } if filter_rules else {}
                }
            ]
        }


class UploadHandler:
    """
    Handler for video upload requests
    
    Generates presigned URLs for direct S3 upload and creates
    video metadata records in DynamoDB.
    
    The S3 bucket is configured with event notifications to
    automatically trigger the pre-analysis Lambda when videos
    are uploaded.
    """
    
    def __init__(
        self,
        s3_client=None,
        dynamodb_client=None,
        bucket_name: str = None,
        videos_table_name: str = None,
        pre_analysis_lambda_arn: str = None,
        region_name: str = None,
        endpoint_url: str = None,
        quota_service: QuotaService = None
    ):
        """
        Initialize the handler
        
        Args:
            s3_client: Boto3 S3 client (optional, created if not provided)
            dynamodb_client: Boto3 DynamoDB client (optional, created if not provided)
            bucket_name: S3 bucket name (optional, uses env var or default)
            videos_table_name: DynamoDB table name (optional, uses env var or default)
            pre_analysis_lambda_arn: ARN of pre-analysis Lambda (optional, uses env var)
            region_name: AWS region (optional, uses env var or default)
            endpoint_url: Endpoint URL for local testing (optional)
            quota_service: QuotaService instance (optional, for quota checking)
        """
        self.region_name = region_name or os.environ.get('AWS_REGION', 'us-east-1')
        self.endpoint_url = endpoint_url or os.environ.get('AWS_ENDPOINT_URL')
        self.bucket_name = bucket_name or os.environ.get('VIDEO_BUCKET_NAME', 'video-preanalysis-bucket')
        self.videos_table_name = videos_table_name or os.environ.get('VIDEOS_TABLE_NAME', 'Videos')
        self.pre_analysis_lambda_arn = pre_analysis_lambda_arn or os.environ.get('PRE_ANALYSIS_LAMBDA_ARN')
        self.quota_service = quota_service
        
        # Initialize clients
        client_kwargs = {'region_name': self.region_name}
        if self.endpoint_url:
            client_kwargs['endpoint_url'] = self.endpoint_url
        
        # S3 client with signature version for presigned URLs
        s3_config = Config(signature_version='s3v4')
        self.s3 = s3_client or boto3.client('s3', config=s3_config, **client_kwargs)
        self.dynamodb = dynamodb_client or boto3.client('dynamodb', **client_kwargs)
        
        logger.info(
            "UploadHandler initialized",
            extra={
                "bucket_name": self.bucket_name,
                "videos_table": self.videos_table_name,
                "region": self.region_name,
                "quota_service_enabled": quota_service is not None
            }
        )
    
    def handle_upload(self, request: UploadRequest, tenant_id: str = None, user_id: str = None) -> UploadResponse:
        """
        Handle video upload request
        
        Generates a presigned URL for direct S3 upload and creates
        a video metadata record in DynamoDB.
        
        Args:
            request: Upload request with video metadata
            tenant_id: Tenant ID from authentication context
            user_id: User ID from authentication context
            
        Returns:
            UploadResponse with presigned URL and video ID
            
        Raises:
            UploadValidationError: If request validation fails
            QuotaExceededError: If tenant quota is exceeded (returns 429)
            Exception: For other errors
        """
        # Validate request
        validation_errors = request.validate()
        if validation_errors:
            raise UploadValidationError("; ".join(validation_errors))
        
        # Check upload quota if quota service is available and tenant_id is provided
        if self.quota_service and tenant_id:
            logger.info(
                "Checking upload quota",
                extra={
                    "tenant_id": tenant_id,
                    "video_filename": request.filename
                }
            )
            # This will raise QuotaExceededError if quota is exceeded
            self.quota_service.check_upload_quota(tenant_id)
            
            # Check video duration quota if duration is provided
            if request.duration:
                logger.info(
                    "Checking video duration quota",
                    extra={
                        "tenant_id": tenant_id,
                        "video_duration": request.duration
                    }
                )
                self.quota_service.check_video_duration_quota(
                    tenant_id=tenant_id,
                    duration_seconds=int(request.duration)
                )
        
        # Generate video ID
        video_id = self._generate_video_id()
        
        # Generate S3 key
        file_extension = SUPPORTED_FORMATS.get(request.content_type, 'mp4')
        s3_key = self._generate_s3_key(video_id, request.filename, file_extension)
        
        logger.info(
            "Processing upload request",
            extra={
                "video_id": video_id,
                "video_filename": request.filename,
                "s3_key": s3_key,
                "file_size": request.file_size,
                "tenant_id": tenant_id,
                "user_id": user_id
            }
        )
        
        # Generate presigned URL
        upload_url = self._generate_presigned_url(
            s3_key=s3_key,
            content_type=request.content_type,
            file_size=request.file_size
        )
        
        # Create video record in DynamoDB
        video = Video(
            video_id=video_id,
            filename=request.filename,
            s3_bucket=self.bucket_name,
            s3_key=s3_key,
            file_size=request.file_size,
            duration=request.duration or 0.0,
            resolution=request.resolution or '',
            format=file_extension,
            status=VideoStatus.UPLOADED
        )
        
        self._save_video_to_dynamodb(video, tenant_id=tenant_id, user_id=user_id)
        
        logger.info(
            "Upload request processed successfully",
            extra={
                "video_id": video_id,
                "s3_key": s3_key,
                "tenant_id": tenant_id
            }
        )
        
        return UploadResponse(
            video_id=video_id,
            upload_url=upload_url,
            expires_in=PRESIGNED_URL_EXPIRATION,
            s3_bucket=self.bucket_name,
            s3_key=s3_key
        )
    
    def _generate_video_id(self) -> str:
        """
        Generate unique video ID
        
        Returns:
            Unique video ID string
        """
        return f"vid_{uuid.uuid4().hex[:12]}"
    
    def _generate_s3_key(
        self,
        video_id: str,
        filename: str,
        extension: str
    ) -> str:
        """
        Generate S3 key for video storage
        
        Args:
            video_id: Video identifier
            filename: Original filename
            extension: File extension
            
        Returns:
            S3 key string
        """
        # Use date-based partitioning for better S3 performance
        now = datetime.now(timezone.utc)
        date_prefix = now.strftime('%Y/%m/%d')
        
        # Sanitize filename
        safe_filename = "".join(
            c for c in filename if c.isalnum() or c in '._-'
        )[:50]
        
        return f"videos/{date_prefix}/{video_id}/{safe_filename}.{extension}"
    
    def _generate_presigned_url(
        self,
        s3_key: str,
        content_type: str,
        file_size: int
    ) -> str:
        """
        Generate presigned URL for S3 upload
        
        Args:
            s3_key: S3 object key
            content_type: Content type of the file
            file_size: File size in bytes
            
        Returns:
            Presigned URL string
        """
        try:
            url = self.s3.generate_presigned_url(
                'put_object',
                Params={
                    'Bucket': self.bucket_name,
                    'Key': s3_key,
                    'ContentType': content_type,
                },
                ExpiresIn=PRESIGNED_URL_EXPIRATION
            )
            return url
        except ClientError as e:
            logger.error(
                "Failed to generate presigned URL",
                extra={
                    "s3_key": s3_key,
                    "error": str(e)
                }
            )
            raise
    
    def _save_video_to_dynamodb(self, video: Video, tenant_id: str = None, user_id: str = None) -> None:
        """
        Save video metadata to DynamoDB
        
        Args:
            video: Video object to save
            tenant_id: Tenant ID to associate with the video
            user_id: User ID to associate with the video
        """
        try:
            item = self._video_to_dynamodb_item(video, tenant_id=tenant_id, user_id=user_id)
            self.dynamodb.put_item(
                TableName=self.videos_table_name,
                Item=item
            )
        except ClientError as e:
            logger.error(
                "Failed to save video to DynamoDB",
                extra={
                    "video_id": video.video_id,
                    "error": str(e)
                }
            )
            raise
    
    def _video_to_dynamodb_item(self, video: Video, tenant_id: str = None, user_id: str = None) -> Dict[str, Any]:
        """
        Convert Video object to DynamoDB item format
        
        Args:
            video: Video object
            tenant_id: Tenant ID to include in the item
            user_id: User ID to include in the item
            
        Returns:
            DynamoDB item dictionary
        """
        item = {
            'video_id': {'S': video.video_id},
            'filename': {'S': video.filename},
            's3_bucket': {'S': video.s3_bucket},
            's3_key': {'S': video.s3_key},
            'file_size': {'N': str(video.file_size)},
            'duration': {'N': str(video.duration)},
            'resolution': {'S': video.resolution},
            'format': {'S': video.format},
            'status': {'S': video.status.value},
            'upload_time': {'S': video.upload_time},
            'retry_count': {'N': str(video.retry_count)},
        }
        
        # Add tenant_id and user_id if provided (for multi-tenant support)
        if tenant_id:
            item['tenant_id'] = {'S': tenant_id}
        if user_id:
            item['user_id'] = {'S': user_id}
        
        return item
    
    def configure_s3_event_trigger(
        self,
        lambda_function_arn: str = None,
        prefix: str = "videos/",
        suffix: str = ""
    ) -> Dict[str, Any]:
        """
        Configure S3 bucket notification to trigger pre-analysis Lambda
        
        This method sets up the S3 event trigger that automatically
        invokes the pre-analysis Lambda when videos are uploaded.
        
        Args:
            lambda_function_arn: ARN of the pre-analysis Lambda function
            prefix: S3 key prefix filter (default: "videos/")
            suffix: S3 key suffix filter (optional)
            
        Returns:
            Dictionary with configuration result
            
        Note:
            This is typically called during infrastructure setup,
            not during normal upload operations.
        """
        function_arn = lambda_function_arn or self.pre_analysis_lambda_arn
        
        if not function_arn:
            logger.warning(
                "No Lambda ARN provided for S3 event trigger configuration"
            )
            return {
                'configured': False,
                'reason': 'No Lambda ARN provided'
            }
        
        config = S3EventTriggerConfig(
            bucket_name=self.bucket_name,
            prefix=prefix,
            suffix=suffix,
            lambda_function_arn=function_arn
        )
        
        notification_config = config.to_notification_config()
        
        try:
            # Get existing notification configuration
            existing_config = self.s3.get_bucket_notification_configuration(
                Bucket=self.bucket_name
            )
            
            # Merge with existing Lambda configurations
            existing_lambda_configs = existing_config.get(
                'LambdaFunctionConfigurations', []
            )
            
            # Remove any existing PreAnalysisTrigger configuration
            existing_lambda_configs = [
                c for c in existing_lambda_configs
                if c.get('Id') != 'PreAnalysisTrigger'
            ]
            
            # Add new configuration
            existing_lambda_configs.extend(
                notification_config.get('LambdaFunctionConfigurations', [])
            )
            
            # Update bucket notification
            full_config = {
                'LambdaFunctionConfigurations': existing_lambda_configs
            }
            
            # Preserve other notification types if they exist
            for key in ['TopicConfigurations', 'QueueConfigurations']:
                if key in existing_config:
                    full_config[key] = existing_config[key]
            
            self.s3.put_bucket_notification_configuration(
                Bucket=self.bucket_name,
                NotificationConfiguration=full_config
            )
            
            logger.info(
                "S3 event trigger configured successfully",
                extra={
                    "bucket": self.bucket_name,
                    "lambda_arn": function_arn,
                    "prefix": prefix
                }
            )
            
            return {
                'configured': True,
                'bucket': self.bucket_name,
                'lambda_arn': function_arn,
                'prefix': prefix,
                'suffix': suffix
            }
            
        except ClientError as e:
            logger.error(
                "Failed to configure S3 event trigger",
                extra={
                    "bucket": self.bucket_name,
                    "error": str(e)
                }
            )
            return {
                'configured': False,
                'reason': str(e)
            }
    
    def get_s3_event_trigger_status(self) -> Dict[str, Any]:
        """
        Get current S3 event trigger configuration status
        
        Returns:
            Dictionary with current trigger configuration
        """
        try:
            config = self.s3.get_bucket_notification_configuration(
                Bucket=self.bucket_name
            )
            
            lambda_configs = config.get('LambdaFunctionConfigurations', [])
            pre_analysis_trigger = None
            
            for lc in lambda_configs:
                if lc.get('Id') == 'PreAnalysisTrigger':
                    pre_analysis_trigger = lc
                    break
            
            if pre_analysis_trigger:
                return {
                    'configured': True,
                    'lambda_arn': pre_analysis_trigger.get('LambdaFunctionArn'),
                    'events': pre_analysis_trigger.get('Events', []),
                    'filter': pre_analysis_trigger.get('Filter', {})
                }
            else:
                return {
                    'configured': False,
                    'reason': 'PreAnalysisTrigger not found in bucket notifications'
                }
                
        except ClientError as e:
            logger.error(
                "Failed to get S3 event trigger status",
                extra={
                    "bucket": self.bucket_name,
                    "error": str(e)
                }
            )
            return {
                'configured': False,
                'reason': str(e)
            }


class UploadValidationError(Exception):
    """Exception raised for upload validation errors"""
    pass


class UploadError(Exception):
    """Exception raised for upload processing errors"""
    pass



def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for upload-related endpoints:
    - POST /videos/upload-url - Get presigned upload URL
    - POST /videos/{videoId}/confirm - Confirm upload completion

    Args:
        event: API Gateway event
        context: Lambda context

    Returns:
        API Gateway response
    """
    logger.info("Lambda handler invoked", extra={"event": event})

    try:
        # Initialize auth middleware
        auth_middleware = AuthMiddleware()

        # Authenticate the request
        try:
            auth_context = auth_middleware.authenticate(event)
        except AuthMiddlewareError as e:
            logger.warning(
                "Authentication failed",
                extra={"error": str(e), "status_code": e.status_code}
            )
            return _build_error_response(e.status_code, str(e))

        # Determine which endpoint is being called
        route_key = event.get('routeKey', '')
        path_parameters = event.get('pathParameters') or {}

        # Handle confirm upload endpoint
        if '/confirm' in route_key or (path_parameters.get('videoId') and route_key.endswith('/confirm')):
            video_id = path_parameters.get('videoId')
            if not video_id:
                return _build_error_response(400, "Missing videoId parameter")

            return _handle_confirm_upload(video_id, auth_context)

        # Handle get upload URL endpoint (default)
        # Parse request body
        body = event.get('body', '{}')
        if isinstance(body, str):
            try:
                body = json.loads(body) if body else {}
            except json.JSONDecodeError:
                return _build_error_response(400, "Invalid JSON in request body")

        # Create request object
        try:
            request = UploadRequest.from_dict(body)
        except Exception as e:
            return _build_error_response(400, f"Invalid request: {str(e)}")

        # Create handler and process upload
        handler = UploadHandler()
        # Use user_id as tenant_id if tenant_id is not set (single-user tenant mode)
        tenant_id = auth_context.tenant_id or auth_context.user_id
        response = handler.handle_upload(
            request,
            tenant_id=tenant_id,
            user_id=auth_context.user_id
        )

        return _build_success_response(response.to_dict(), 200)

    except UploadValidationError as e:
        logger.warning("Upload validation error", extra={"error": str(e)})
        return _build_error_response(400, str(e))

    except QuotaExceededError as e:
        logger.warning(
            "Quota exceeded",
            extra={
                "error": str(e),
                "quota_type": e.quota_type,
                "tenant_id": e.tenant_id
            }
        )
        return _build_error_response(429, str(e), details=e.to_dict())

    except ClientError as e:
        logger.error("AWS error", extra={"error": str(e)})
        return _build_error_response(500, "AWS service error")

    except Exception as e:
        logger.error("Unexpected error", extra={"error": str(e)})
        return _build_error_response(500, "Internal server error")


def _handle_confirm_upload(video_id: str, auth_context) -> Dict[str, Any]:
    """
    Handle confirm upload request

    Args:
        video_id: Video ID to confirm
        auth_context: Authentication context

    Returns:
        API Gateway response with video details
    """
    logger.info("Handling confirm upload", extra={"video_id": video_id})

    dynamodb = boto3.client('dynamodb')
    table_name = os.environ.get('VIDEOS_TABLE_NAME', 'Videos')

    try:
        # Get video from DynamoDB
        response = dynamodb.get_item(
            TableName=table_name,
            Key={'video_id': {'S': video_id}}
        )

        item = response.get('Item')
        if not item:
            return _build_error_response(404, f"Video {video_id} not found")

        # Check tenant/user access
        # Use user_id as tenant_id if auth_context.tenant_id is not set
        current_tenant_id = auth_context.tenant_id or auth_context.user_id
        video_tenant_id = item.get('tenant_id', {}).get('S', '')
        video_user_id = item.get('user_id', {}).get('S', '')

        # Allow access if tenant matches or user matches
        if video_tenant_id and video_tenant_id != current_tenant_id:
            if video_user_id != auth_context.user_id:
                return _build_error_response(403, "Access denied")

        # Update video status to 'uploaded' (ready for analysis)
        dynamodb.update_item(
            TableName=table_name,
            Key={'video_id': {'S': video_id}},
            UpdateExpression="SET #status = :status",
            ExpressionAttributeNames={'#status': 'status'},
            ExpressionAttributeValues={':status': {'S': 'uploaded'}}
        )

        # Return video details
        video_data = {
            'id': video_id,
            'name': item.get('filename', {}).get('S', ''),
            'status': 'uploaded',
            'file_size': int(item.get('file_size', {}).get('N', 0)),
            'created_at': item.get('upload_time', {}).get('S', ''),
            'updated_at': item.get('upload_time', {}).get('S', ''),
            'thumbnail_url': None,
            'duration': float(item.get('duration', {}).get('N', 0)) if item.get('duration') else None,
        }

        logger.info("Upload confirmed", extra={"video_id": video_id})
        return _build_success_response(video_data, 200)

    except ClientError as e:
        logger.error("DynamoDB error", extra={"error": str(e), "video_id": video_id})
        return _build_error_response(500, "Database error")


def s3_event_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for S3 event notifications
    
    This handler is triggered when a video is uploaded to S3.
    It extracts video information from the S3 event and triggers
    the pre-analysis process.
    
    Args:
        event: S3 event notification
        context: Lambda context
        
    Returns:
        Processing result
    """
    logger.info("S3 event handler invoked", extra={"event": event})
    
    results = []
    
    for record in event.get('Records', []):
        try:
            # Extract S3 information
            s3_info = record.get('s3', {})
            bucket_name = s3_info.get('bucket', {}).get('name')
            s3_key = s3_info.get('object', {}).get('key')
            file_size = s3_info.get('object', {}).get('size', 0)
            
            if not bucket_name or not s3_key:
                logger.warning(
                    "Missing S3 information in event record",
                    extra={"record": record}
                )
                continue
            
            # Skip non-video files
            if not _is_video_file(s3_key):
                logger.info(
                    "Skipping non-video file",
                    extra={"s3_key": s3_key}
                )
                continue
            
            # Extract video_id from S3 key
            video_id = _extract_video_id_from_key(s3_key)
            
            if not video_id:
                logger.warning(
                    "Could not extract video_id from S3 key",
                    extra={"s3_key": s3_key}
                )
                continue
            
            logger.info(
                "Processing S3 upload event",
                extra={
                    "video_id": video_id,
                    "bucket": bucket_name,
                    "s3_key": s3_key,
                    "file_size": file_size
                }
            )
            
            # Update video status to pre_analyzing
            _update_video_status(video_id, VideoStatus.PRE_ANALYZING)
            
            # Trigger pre-analysis (async invocation)
            _trigger_pre_analysis(video_id, bucket_name, s3_key)
            
            results.append({
                'video_id': video_id,
                'status': 'pre_analysis_triggered',
                's3_key': s3_key
            })
            
        except Exception as e:
            logger.error(
                "Error processing S3 event record",
                extra={
                    "record": record,
                    "error": str(e)
                }
            )
            results.append({
                'error': str(e),
                'record': record
            })
    
    return {
        'statusCode': 200,
        'body': json.dumps({
            'processed': len(results),
            'results': results
        })
    }


def _is_video_file(s3_key: str) -> bool:
    """
    Check if S3 key represents a video file
    
    Args:
        s3_key: S3 object key
        
    Returns:
        True if video file
    """
    video_extensions = {'.mp4', '.mov', '.avi', '.webm', '.mkv'}
    return any(s3_key.lower().endswith(ext) for ext in video_extensions)


def _extract_video_id_from_key(s3_key: str) -> Optional[str]:
    """
    Extract video_id from S3 key
    
    Expected key format: videos/YYYY/MM/DD/vid_xxxx/filename.ext
    
    Args:
        s3_key: S3 object key
        
    Returns:
        Video ID or None if not found
    """
    parts = s3_key.split('/')
    
    for part in parts:
        if part.startswith('vid_'):
            return part
    
    return None


def _update_video_status(video_id: str, status: VideoStatus) -> None:
    """
    Update video status in DynamoDB
    
    Args:
        video_id: Video identifier
        status: New status
    """
    dynamodb = boto3.client('dynamodb')
    table_name = os.environ.get('VIDEOS_TABLE_NAME', 'Videos')
    
    try:
        update_expression = "SET #status = :status"
        expression_values = {':status': {'S': status.value}}
        expression_names = {'#status': 'status'}
        
        # Add pre_analysis_start_time if starting analysis
        if status == VideoStatus.PRE_ANALYZING:
            update_expression += ", pre_analysis_start_time = :start_time"
            expression_values[':start_time'] = {
                'S': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
            }
        
        dynamodb.update_item(
            TableName=table_name,
            Key={'video_id': {'S': video_id}},
            UpdateExpression=update_expression,
            ExpressionAttributeValues=expression_values,
            ExpressionAttributeNames=expression_names
        )
        
        logger.info(
            "Video status updated",
            extra={
                "video_id": video_id,
                "status": status.value
            }
        )
        
    except ClientError as e:
        logger.error(
            "Failed to update video status",
            extra={
                "video_id": video_id,
                "error": str(e)
            }
        )
        raise


def _trigger_pre_analysis(
    video_id: str,
    bucket_name: str,
    s3_key: str
) -> None:
    """
    Trigger pre-analysis Lambda asynchronously
    
    Args:
        video_id: Video identifier
        bucket_name: S3 bucket name
        s3_key: S3 object key
    """
    lambda_client = boto3.client('lambda')
    pre_analysis_function = os.environ.get(
        'PRE_ANALYSIS_FUNCTION_NAME',
        'video-preanalysis-pre-analysis'
    )
    
    payload = {
        'video_id': video_id,
        'bucket_name': bucket_name,
        's3_key': s3_key,
        's3_uri': f"s3://{bucket_name}/{s3_key}"
    }
    
    try:
        lambda_client.invoke(
            FunctionName=pre_analysis_function,
            InvocationType='Event',  # Async invocation
            Payload=json.dumps(payload)
        )
        
        logger.info(
            "Pre-analysis Lambda triggered",
            extra={
                "video_id": video_id,
                "function": pre_analysis_function
            }
        )
        
    except ClientError as e:
        logger.error(
            "Failed to trigger pre-analysis Lambda",
            extra={
                "video_id": video_id,
                "error": str(e)
            }
        )
        # Don't raise - the S3 event handler should not fail
        # The video status will remain as pre_analyzing and can be retried


def _build_success_response(
    data: Dict[str, Any],
    status_code: int = 200
) -> Dict[str, Any]:
    """Build successful API Gateway response"""
    return {
        'statusCode': status_code,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type,Authorization',
            'Access-Control-Allow-Methods': 'POST,OPTIONS'
        },
        'body': json.dumps(data)
    }


def _build_error_response(status_code: int, message: str, details: Dict[str, Any] = None) -> Dict[str, Any]:
    """Build error API Gateway response"""
    error_body = {'error': message}
    if details:
        error_body.update(details)
    
    return {
        'statusCode': status_code,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type,Authorization',
            'Access-Control-Allow-Methods': 'POST,OPTIONS'
        },
        'body': json.dumps(error_body)
    }
