"""
CloudWatch Metrics Service

This module provides centralized CloudWatch metrics publishing for the
Video Pre-Analysis System.

Metrics Categories:
1. Pre-Analysis Metrics
   - Success rate
   - Average duration
   - Token consumption
   - Scene count

2. Query Metrics
   - Response time (P50/P95/P99)
   - Cache hit rate
   - Scenes matched

3. DynamoDB Metrics
   - Read/write latency
   - Throttled requests
   - Item count

4. Render Metrics
   - Success rate
   - Average duration
   - Cost per render
   - Concurrency usage

5. Lambda Metrics
   - Concurrent executions
   - Duration
   - Errors
   - Throttles

Requirements Implemented:
- Requirement 12: Performance requirements
- Requirement 13: Cost optimization
- Task 3.5.1: Configure CloudWatch metrics
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any
from enum import Enum

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


class MetricUnit(Enum):
    """CloudWatch metric units"""
    SECONDS = 'Seconds'
    MILLISECONDS = 'Milliseconds'
    COUNT = 'Count'
    PERCENT = 'Percent'
    BYTES = 'Bytes'
    NONE = 'None'  # For dimensionless values like cost


@dataclass
class PreAnalysisMetrics:
    """Metrics for pre-analysis operations"""
    
    video_id: str
    success: bool
    duration_seconds: float
    scene_count: int
    token_count: int
    cost_usd: float
    video_duration_seconds: float
    frames_sampled: int
    sampling_rate_fps: float
    error_message: Optional[str] = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class QueryMetrics:
    """Metrics for query operations"""
    
    query_id: str
    video_ids: List[str]
    total_time_ms: float
    parse_time_ms: float
    fetch_time_ms: float
    match_time_ms: float
    optimize_time_ms: float
    scenes_fetched: int
    scenes_matched: int
    scenes_returned: int
    cache_hit: bool
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class DynamoDBMetrics:
    """Metrics for DynamoDB operations"""
    
    table_name: str
    operation: str  # 'read' or 'write'
    latency_ms: float
    item_count: int
    throttled: bool
    consumed_capacity: Optional[float] = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class RenderMetrics:
    """Metrics for render operations"""
    
    job_id: str
    success: bool
    total_duration_seconds: float
    chunk_count: int
    average_chunk_duration: float
    peak_concurrency: int
    frames_per_second: float
    cost_estimate: float
    video_duration_seconds: float
    resolution: str
    error_message: Optional[str] = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class LambdaMetrics:
    """Metrics for Lambda function executions"""
    
    function_name: str
    duration_ms: float
    memory_used_mb: int
    memory_size_mb: int
    concurrent_executions: int
    error: bool
    throttled: bool
    cold_start: bool
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class MetricsService:
    """
    Centralized CloudWatch metrics service
    
    Publishes metrics for all system components to CloudWatch for
    monitoring, alerting, and performance analysis.
    """
    
    def __init__(
        self,
        cloudwatch_client=None,
        namespace: str = 'VideoPreAnalysis',
        region: str = None
    ):
        """
        Initialize metrics service
        
        Args:
            cloudwatch_client: Boto3 CloudWatch client (optional)
            namespace: CloudWatch namespace
            region: AWS region
        """
        client_kwargs = {}
        if region:
            client_kwargs['region_name'] = region
        
        self.cloudwatch = cloudwatch_client or boto3.client('cloudwatch', **client_kwargs)
        self.namespace = namespace
        
        logger.info(f"MetricsService initialized with namespace: {namespace}")
    
    def publish_pre_analysis_metrics(self, metrics: PreAnalysisMetrics) -> None:
        """
        Publish pre-analysis metrics to CloudWatch
        
        Args:
            metrics: Pre-analysis metrics to publish
        """
        try:
            metric_data = [
                # Success/Failure
                {
                    'MetricName': 'PreAnalysisSuccess',
                    'Value': 1.0 if metrics.success else 0.0,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'VideoId', 'Value': metrics.video_id},
                    ]
                },
                # Duration
                {
                    'MetricName': 'PreAnalysisDuration',
                    'Value': metrics.duration_seconds,
                    'Unit': MetricUnit.SECONDS.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'VideoId', 'Value': metrics.video_id},
                    ]
                },
                # Scene count
                {
                    'MetricName': 'SceneCount',
                    'Value': metrics.scene_count,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'VideoId', 'Value': metrics.video_id},
                    ]
                },
                # Token consumption
                {
                    'MetricName': 'TokenConsumption',
                    'Value': metrics.token_count,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'VideoId', 'Value': metrics.video_id},
                    ]
                },
                # Cost
                {
                    'MetricName': 'PreAnalysisCost',
                    'Value': metrics.cost_usd,
                    'Unit': MetricUnit.NONE.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'VideoId', 'Value': metrics.video_id},
                    ]
                },
                # Frames sampled
                {
                    'MetricName': 'FramesSampled',
                    'Value': metrics.frames_sampled,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'VideoId', 'Value': metrics.video_id},
                    ]
                },
                # Sampling rate
                {
                    'MetricName': 'SamplingRateFPS',
                    'Value': metrics.sampling_rate_fps,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'VideoId', 'Value': metrics.video_id},
                    ]
                },
                # Processing efficiency (scenes per second)
                {
                    'MetricName': 'ProcessingEfficiency',
                    'Value': metrics.scene_count / metrics.duration_seconds if metrics.duration_seconds > 0 else 0,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'VideoId', 'Value': metrics.video_id},
                    ]
                },
            ]
            
            # Add error metric if failed
            if not metrics.success and metrics.error_message:
                metric_data.append({
                    'MetricName': 'PreAnalysisError',
                    'Value': 1.0,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'VideoId', 'Value': metrics.video_id},
                        {'Name': 'ErrorType', 'Value': self._extract_error_type(metrics.error_message)},
                    ]
                })
            
            self._publish_metrics(metric_data)
            
            logger.info(
                "Pre-analysis metrics published",
                extra={
                    "video_id": metrics.video_id,
                    "success": metrics.success,
                    "duration": metrics.duration_seconds,
                    "scene_count": metrics.scene_count,
                }
            )
            
        except Exception as e:
            logger.warning(
                "Failed to publish pre-analysis metrics",
                extra={"video_id": metrics.video_id, "error": str(e)}
            )
    
    def publish_query_metrics(self, metrics: QueryMetrics) -> None:
        """
        Publish query metrics to CloudWatch
        
        Args:
            metrics: Query metrics to publish
        """
        try:
            metric_data = [
                # Total query time
                {
                    'MetricName': 'QueryResponseTime',
                    'Value': metrics.total_time_ms,
                    'Unit': MetricUnit.MILLISECONDS.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'QueryId', 'Value': metrics.query_id},
                    ]
                },
                # Parse time
                {
                    'MetricName': 'QueryParseTime',
                    'Value': metrics.parse_time_ms,
                    'Unit': MetricUnit.MILLISECONDS.value,
                    'Timestamp': metrics.timestamp,
                },
                # Fetch time
                {
                    'MetricName': 'QueryFetchTime',
                    'Value': metrics.fetch_time_ms,
                    'Unit': MetricUnit.MILLISECONDS.value,
                    'Timestamp': metrics.timestamp,
                },
                # Match time
                {
                    'MetricName': 'QueryMatchTime',
                    'Value': metrics.match_time_ms,
                    'Unit': MetricUnit.MILLISECONDS.value,
                    'Timestamp': metrics.timestamp,
                },
                # Optimize time
                {
                    'MetricName': 'QueryOptimizeTime',
                    'Value': metrics.optimize_time_ms,
                    'Unit': MetricUnit.MILLISECONDS.value,
                    'Timestamp': metrics.timestamp,
                },
                # Scenes fetched
                {
                    'MetricName': 'ScenesFetched',
                    'Value': metrics.scenes_fetched,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                },
                # Scenes matched
                {
                    'MetricName': 'ScenesMatched',
                    'Value': metrics.scenes_matched,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                },
                # Scenes returned
                {
                    'MetricName': 'ScenesReturned',
                    'Value': metrics.scenes_returned,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                },
                # Cache hit
                {
                    'MetricName': 'QueryCacheHit',
                    'Value': 1.0 if metrics.cache_hit else 0.0,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                },
                # Match efficiency (matched/fetched ratio)
                {
                    'MetricName': 'MatchEfficiency',
                    'Value': (metrics.scenes_matched / metrics.scenes_fetched * 100) if metrics.scenes_fetched > 0 else 0,
                    'Unit': MetricUnit.PERCENT.value,
                    'Timestamp': metrics.timestamp,
                },
            ]
            
            self._publish_metrics(metric_data)
            
            logger.info(
                "Query metrics published",
                extra={
                    "query_id": metrics.query_id,
                    "total_time_ms": metrics.total_time_ms,
                    "scenes_returned": metrics.scenes_returned,
                    "cache_hit": metrics.cache_hit,
                }
            )
            
        except Exception as e:
            logger.warning(
                "Failed to publish query metrics",
                extra={"query_id": metrics.query_id, "error": str(e)}
            )
    
    def publish_dynamodb_metrics(self, metrics: DynamoDBMetrics) -> None:
        """
        Publish DynamoDB metrics to CloudWatch
        
        Args:
            metrics: DynamoDB metrics to publish
        """
        try:
            metric_data = [
                # Latency
                {
                    'MetricName': 'DynamoDBLatency',
                    'Value': metrics.latency_ms,
                    'Unit': MetricUnit.MILLISECONDS.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'TableName', 'Value': metrics.table_name},
                        {'Name': 'Operation', 'Value': metrics.operation},
                    ]
                },
                # Item count
                {
                    'MetricName': 'DynamoDBItemCount',
                    'Value': metrics.item_count,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'TableName', 'Value': metrics.table_name},
                        {'Name': 'Operation', 'Value': metrics.operation},
                    ]
                },
                # Throttled requests
                {
                    'MetricName': 'DynamoDBThrottled',
                    'Value': 1.0 if metrics.throttled else 0.0,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'TableName', 'Value': metrics.table_name},
                        {'Name': 'Operation', 'Value': metrics.operation},
                    ]
                },
            ]
            
            # Add consumed capacity if available
            if metrics.consumed_capacity is not None:
                metric_data.append({
                    'MetricName': 'DynamoDBConsumedCapacity',
                    'Value': metrics.consumed_capacity,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'TableName', 'Value': metrics.table_name},
                        {'Name': 'Operation', 'Value': metrics.operation},
                    ]
                })
            
            self._publish_metrics(metric_data)
            
            logger.debug(
                "DynamoDB metrics published",
                extra={
                    "table_name": metrics.table_name,
                    "operation": metrics.operation,
                    "latency_ms": metrics.latency_ms,
                }
            )
            
        except Exception as e:
            logger.warning(
                "Failed to publish DynamoDB metrics",
                extra={"table_name": metrics.table_name, "error": str(e)}
            )
    
    def publish_render_metrics(self, metrics: RenderMetrics) -> None:
        """
        Publish render metrics to CloudWatch
        
        Args:
            metrics: Render metrics to publish
        """
        try:
            metric_data = [
                # Success/Failure
                {
                    'MetricName': 'RenderSuccess',
                    'Value': 1.0 if metrics.success else 0.0,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'JobId', 'Value': metrics.job_id},
                        {'Name': 'Resolution', 'Value': metrics.resolution},
                    ]
                },
                # Duration
                {
                    'MetricName': 'RenderDuration',
                    'Value': metrics.total_duration_seconds,
                    'Unit': MetricUnit.SECONDS.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'JobId', 'Value': metrics.job_id},
                        {'Name': 'Resolution', 'Value': metrics.resolution},
                    ]
                },
                # Chunk count
                {
                    'MetricName': 'RenderChunkCount',
                    'Value': metrics.chunk_count,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'JobId', 'Value': metrics.job_id},
                    ]
                },
                # Average chunk duration
                {
                    'MetricName': 'AverageChunkDuration',
                    'Value': metrics.average_chunk_duration,
                    'Unit': MetricUnit.SECONDS.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'JobId', 'Value': metrics.job_id},
                    ]
                },
                # Peak concurrency
                {
                    'MetricName': 'RenderPeakConcurrency',
                    'Value': metrics.peak_concurrency,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'JobId', 'Value': metrics.job_id},
                    ]
                },
                # Frames per second
                {
                    'MetricName': 'RenderFramesPerSecond',
                    'Value': metrics.frames_per_second,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'JobId', 'Value': metrics.job_id},
                    ]
                },
                # Cost
                {
                    'MetricName': 'RenderCost',
                    'Value': metrics.cost_estimate,
                    'Unit': MetricUnit.NONE.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'JobId', 'Value': metrics.job_id},
                        {'Name': 'Resolution', 'Value': metrics.resolution},
                    ]
                },
                # Render efficiency (video duration / render duration)
                {
                    'MetricName': 'RenderEfficiency',
                    'Value': metrics.video_duration_seconds / metrics.total_duration_seconds if metrics.total_duration_seconds > 0 else 0,
                    'Unit': MetricUnit.NONE.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'JobId', 'Value': metrics.job_id},
                    ]
                },
            ]
            
            # Add error metric if failed
            if not metrics.success and metrics.error_message:
                metric_data.append({
                    'MetricName': 'RenderError',
                    'Value': 1.0,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'JobId', 'Value': metrics.job_id},
                        {'Name': 'ErrorType', 'Value': self._extract_error_type(metrics.error_message)},
                    ]
                })
            
            self._publish_metrics(metric_data)
            
            logger.info(
                "Render metrics published",
                extra={
                    "job_id": metrics.job_id,
                    "success": metrics.success,
                    "duration": metrics.total_duration_seconds,
                    "cost": metrics.cost_estimate,
                }
            )
            
        except Exception as e:
            logger.warning(
                "Failed to publish render metrics",
                extra={"job_id": metrics.job_id, "error": str(e)}
            )
    
    def publish_lambda_metrics(self, metrics: LambdaMetrics) -> None:
        """
        Publish Lambda metrics to CloudWatch
        
        Args:
            metrics: Lambda metrics to publish
        """
        try:
            metric_data = [
                # Duration
                {
                    'MetricName': 'LambdaDuration',
                    'Value': metrics.duration_ms,
                    'Unit': MetricUnit.MILLISECONDS.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'FunctionName', 'Value': metrics.function_name},
                    ]
                },
                # Memory used
                {
                    'MetricName': 'LambdaMemoryUsed',
                    'Value': metrics.memory_used_mb,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'FunctionName', 'Value': metrics.function_name},
                    ]
                },
                # Memory utilization percentage
                {
                    'MetricName': 'LambdaMemoryUtilization',
                    'Value': (metrics.memory_used_mb / metrics.memory_size_mb * 100) if metrics.memory_size_mb > 0 else 0,
                    'Unit': MetricUnit.PERCENT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'FunctionName', 'Value': metrics.function_name},
                    ]
                },
                # Concurrent executions
                {
                    'MetricName': 'LambdaConcurrentExecutions',
                    'Value': metrics.concurrent_executions,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'FunctionName', 'Value': metrics.function_name},
                    ]
                },
                # Errors
                {
                    'MetricName': 'LambdaError',
                    'Value': 1.0 if metrics.error else 0.0,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'FunctionName', 'Value': metrics.function_name},
                    ]
                },
                # Throttles
                {
                    'MetricName': 'LambdaThrottle',
                    'Value': 1.0 if metrics.throttled else 0.0,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'FunctionName', 'Value': metrics.function_name},
                    ]
                },
                # Cold starts
                {
                    'MetricName': 'LambdaColdStart',
                    'Value': 1.0 if metrics.cold_start else 0.0,
                    'Unit': MetricUnit.COUNT.value,
                    'Timestamp': metrics.timestamp,
                    'Dimensions': [
                        {'Name': 'FunctionName', 'Value': metrics.function_name},
                    ]
                },
            ]
            
            self._publish_metrics(metric_data)
            
            logger.debug(
                "Lambda metrics published",
                extra={
                    "function_name": metrics.function_name,
                    "duration_ms": metrics.duration_ms,
                    "concurrent_executions": metrics.concurrent_executions,
                }
            )
            
        except Exception as e:
            logger.warning(
                "Failed to publish Lambda metrics",
                extra={"function_name": metrics.function_name, "error": str(e)}
            )
    
    def _publish_metrics(self, metric_data: List[Dict[str, Any]]) -> None:
        """
        Publish metrics to CloudWatch
        
        Args:
            metric_data: List of metric data dictionaries
        """
        try:
            # CloudWatch has a limit of 20 metrics per request
            batch_size = 20
            for i in range(0, len(metric_data), batch_size):
                batch = metric_data[i:i + batch_size]
                self.cloudwatch.put_metric_data(
                    Namespace=self.namespace,
                    MetricData=batch
                )
            
        except ClientError as e:
            logger.error(
                "Failed to publish metrics to CloudWatch",
                extra={"error": str(e)}
            )
            raise
    
    def _extract_error_type(self, error_message: str) -> str:
        """
        Extract error type from error message
        
        Args:
            error_message: Error message string
            
        Returns:
            Error type classification
        """
        error_lower = error_message.lower()
        
        if 'timeout' in error_lower:
            return 'Timeout'
        elif 'throttle' in error_lower or 'rate' in error_lower:
            return 'Throttling'
        elif 'memory' in error_lower:
            return 'MemoryError'
        elif 'permission' in error_lower or 'access' in error_lower:
            return 'PermissionError'
        elif 'not found' in error_lower:
            return 'NotFound'
        elif 'invalid' in error_lower:
            return 'ValidationError'
        else:
            return 'Unknown'
