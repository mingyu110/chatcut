"""
API handlers for Video Highlight System

This package contains Lambda handlers for the REST API endpoints:
- upload_handler: POST /api/v1/videos/upload-url
- video_handler: GET/DELETE /api/v1/videos
- highlight_handler: POST /api/v1/videos/{video_id}/generate-highlights
"""

from .upload_handler import (
    UploadHandler,
    UploadRequest,
    UploadResponse,
    S3EventTriggerConfig,
    UploadValidationError,
    UploadError,
    lambda_handler as upload_lambda_handler,
    s3_event_handler,
)

from .highlight_handler import (
    lambda_handler as highlight_lambda_handler,
)

__all__ = [
    # Upload handler
    'UploadHandler',
    'UploadRequest',
    'UploadResponse',
    'S3EventTriggerConfig',
    'UploadValidationError',
    'UploadError',
    'upload_lambda_handler',
    's3_event_handler',
    # Highlight handler
    'highlight_lambda_handler',
]
