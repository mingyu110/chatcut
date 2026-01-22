"""
Video model - Stores video metadata and pre-analysis status
"""

from dataclasses import dataclass, field, asdict
from typing import Optional, Dict, Any
from datetime import datetime, timezone
from enum import Enum


class VideoStatus(Enum):
    """Video processing status"""
    UPLOADED = "uploaded"
    ANALYZING = "analyzing"  # VLM 正在分析高光
    RENDERING = "rendering"  # Remotion 正在渲染
    RENDERED = "rendered"  # 渲染完成
    UPLOAD_FAILED = "upload_failed"
    ANALYSIS_FAILED = "analysis_failed"
    RENDER_FAILED = "render_failed"


@dataclass
class Video:
    """
    Video metadata model
    
    Represents a video file with its metadata and pre-analysis status.
    Maps to the Videos DynamoDB table.
    """
    
    # Primary key
    video_id: str
    
    # Multi-tenant fields
    tenant_id: Optional[str] = None  # Tenant identifier for data isolation
    user_id: Optional[str] = None  # User identifier within tenant
    
    # File information
    filename: str = ""
    s3_bucket: str = ""
    s3_key: str = ""
    file_size: int = 0  # bytes
    
    # Video properties
    duration: float = 0.0  # seconds
    resolution: str = ""  # e.g., "1920x1080"
    format: str = ""  # e.g., "mp4"
    
    # Status tracking
    status: VideoStatus = VideoStatus.UPLOADED
    upload_time: Optional[str] = None  # ISO 8601 format
    
    # Pre-analysis tracking
    pre_analysis_start_time: Optional[str] = None  # ISO 8601 format
    pre_analysis_end_time: Optional[str] = None  # ISO 8601 format
    pre_analysis_duration: Optional[int] = None  # seconds
    
    # Pre-analysis results
    scene_count: Optional[int] = None
    total_frames_sampled: Optional[int] = None
    sampling_rate_fps: Optional[float] = None
    
    # Error tracking
    error_message: Optional[str] = None
    retry_count: int = 0
    
    def __post_init__(self):
        """Validate and normalize data after initialization"""
        # Convert string status to enum if needed
        if isinstance(self.status, str):
            self.status = VideoStatus(self.status)
        
        # Set upload_time if not provided
        if self.upload_time is None:
            self.upload_time = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    
    def to_dynamodb_item(self) -> Dict[str, Any]:
        """
        Convert to DynamoDB item format
        
        Returns:
            Dictionary suitable for DynamoDB put_item
        """
        item = {
            'video_id': self.video_id,
            'filename': self.filename,
            's3_bucket': self.s3_bucket,
            's3_key': self.s3_key,
            'file_size': self.file_size,
            'duration': self.duration,
            'resolution': self.resolution,
            'format': self.format,
            'status': self.status.value,
            'upload_time': self.upload_time,
            'retry_count': self.retry_count,
        }
        
        # Add multi-tenant fields if present
        if self.tenant_id:
            item['tenant_id'] = self.tenant_id
        if self.user_id:
            item['user_id'] = self.user_id
        
        # Add optional fields if present
        if self.pre_analysis_start_time:
            item['pre_analysis_start_time'] = self.pre_analysis_start_time
        if self.pre_analysis_end_time:
            item['pre_analysis_end_time'] = self.pre_analysis_end_time
        if self.pre_analysis_duration is not None:
            item['pre_analysis_duration'] = self.pre_analysis_duration
        if self.scene_count is not None:
            item['scene_count'] = self.scene_count
        if self.total_frames_sampled is not None:
            item['total_frames_sampled'] = self.total_frames_sampled
        if self.sampling_rate_fps is not None:
            item['sampling_rate_fps'] = self.sampling_rate_fps
        if self.error_message:
            item['error_message'] = self.error_message
        
        return item
    
    @classmethod
    def from_dynamodb_item(cls, item: Dict[str, Any]) -> 'Video':
        """
        Create Video instance from DynamoDB item
        
        Args:
            item: DynamoDB item dictionary
            
        Returns:
            Video instance
        """
        return cls(
            video_id=item['video_id'],
            tenant_id=item.get('tenant_id'),
            user_id=item.get('user_id'),
            filename=item['filename'],
            s3_bucket=item['s3_bucket'],
            s3_key=item['s3_key'],
            file_size=int(item['file_size']),
            duration=float(item['duration']),
            resolution=item['resolution'],
            format=item['format'],
            status=VideoStatus(item['status']),
            upload_time=item.get('upload_time'),
            pre_analysis_start_time=item.get('pre_analysis_start_time'),
            pre_analysis_end_time=item.get('pre_analysis_end_time'),
            pre_analysis_duration=item.get('pre_analysis_duration'),
            scene_count=item.get('scene_count'),
            total_frames_sampled=item.get('total_frames_sampled'),
            sampling_rate_fps=item.get('sampling_rate_fps'),
            error_message=item.get('error_message'),
            retry_count=item.get('retry_count', 0),
        )
    
    def start_analysis(self) -> None:
        """Mark video as starting VLM analysis"""
        self.status = VideoStatus.ANALYZING
        self.pre_analysis_start_time = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')

    def start_rendering(self) -> None:
        """Mark video as starting Remotion rendering"""
        self.status = VideoStatus.RENDERING

    def complete_rendering(self, output_url: str = None) -> None:
        """
        Mark video rendering as complete

        Args:
            output_url: URL of the rendered video (optional)
        """
        self.status = VideoStatus.RENDERED
        self.pre_analysis_end_time = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')

        # Calculate duration
        if self.pre_analysis_start_time:
            start = datetime.fromisoformat(self.pre_analysis_start_time.replace('Z', '+00:00'))
            end = datetime.fromisoformat(self.pre_analysis_end_time.replace('Z', '+00:00'))
            self.pre_analysis_duration = int((end - start).total_seconds())

    def fail_analysis(self, error_message: str) -> None:
        """
        Mark video analysis as failed

        Args:
            error_message: Error description
        """
        self.status = VideoStatus.ANALYSIS_FAILED
        self.pre_analysis_end_time = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        self.error_message = error_message
        self.retry_count += 1

    def fail_rendering(self, error_message: str) -> None:
        """
        Mark video rendering as failed

        Args:
            error_message: Error description
        """
        self.status = VideoStatus.RENDER_FAILED
        self.error_message = error_message
        self.retry_count += 1

    def can_retry(self, max_retries: int = 3) -> bool:
        """
        Check if analysis/rendering can be retried

        Args:
            max_retries: Maximum number of retry attempts

        Returns:
            True if retry is allowed
        """
        return self.retry_count < max_retries
