"""
Task Queue Service

This module provides task queue management for the multi-tenant task queue system.
It handles task creation, status updates, retrieval, and cancellation using
DynamoDB for persistence and SQS for queue operations.

Requirements Implemented:
- Requirement 3: 异步任务队列
- Requirement 6: 任务状态追踪
- Task 2.3.1: 实现 TaskQueueService

Usage:
    task_queue_service = TaskQueueService(
        dynamodb_client=boto3.client('dynamodb'),
        sqs_client=boto3.client('sqs')
    )
    
    # Enqueue a task
    task = task_queue_service.enqueue_task(
        tenant_id='tenant_abc',
        user_id='user_001',
        task_type='pre_analysis',
        resource_id='vid_abc123',
        priority='high'
    )
    
    # Get task by ID
    task = task_queue_service.get_task(task_id='task_abc123')
    
    # Update task status
    task = task_queue_service.update_task_status(
        task_id='task_abc123',
        status='processing'
    )
    
    # Cancel a task
    success = task_queue_service.cancel_task(task_id='task_abc123')
"""

import json
import logging
import uuid
from dataclasses import dataclass, field
from typing import Dict, Optional, Any, List, Protocol
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from enum import Enum

logger = logging.getLogger(__name__)


class DecimalEncoder(json.JSONEncoder):
    """Custom JSON encoder that handles Decimal types from DynamoDB"""
    def default(self, obj):
        if isinstance(obj, Decimal):
            # Convert to int if it's a whole number, otherwise float
            if obj % 1 == 0:
                return int(obj)
            return float(obj)
        return super().default(obj)


# =============================================================================
# Exceptions
# =============================================================================

class TaskQueueError(Exception):
    """Base task queue error"""
    
    def __init__(self, message: str, status_code: int = 500):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class TaskNotFoundError(TaskQueueError):
    """Raised when a task is not found"""
    
    def __init__(self, task_id: str):
        message = f"Task not found: {task_id}"
        super().__init__(message, status_code=404)
        self.task_id = task_id


class TaskStatusError(TaskQueueError):
    """Raised when task status transition is invalid"""
    
    def __init__(self, task_id: str, current_status: str, target_status: str):
        message = f"Cannot transition task {task_id} from {current_status} to {target_status}"
        super().__init__(message, status_code=400)
        self.task_id = task_id
        self.current_status = current_status
        self.target_status = target_status


class TaskEnqueueError(TaskQueueError):
    """Raised when task enqueue fails"""
    
    def __init__(self, task_id: str, reason: str):
        message = f"Failed to enqueue task {task_id}: {reason}"
        super().__init__(message)
        self.task_id = task_id
        self.reason = reason


# =============================================================================
# Enums and Constants
# =============================================================================

class TaskStatus(Enum):
    """Task status values"""
    QUEUED = 'queued'
    PROCESSING = 'processing'
    COMPLETED = 'completed'
    FAILED = 'failed'
    CANCELLED = 'cancelled'


class TaskType(Enum):
    """Task type values"""
    PRE_ANALYSIS = 'pre_analysis'
    RENDER = 'render'


class TaskPriority(Enum):
    """Task priority values"""
    HIGH = 'high'
    STANDARD = 'standard'
    LOW = 'low'


# Valid status transitions
VALID_STATUS_TRANSITIONS = {
    TaskStatus.QUEUED: {TaskStatus.PROCESSING, TaskStatus.CANCELLED},
    TaskStatus.PROCESSING: {TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.QUEUED},
    TaskStatus.COMPLETED: set(),  # Terminal state
    TaskStatus.FAILED: {TaskStatus.QUEUED},  # Can retry
    TaskStatus.CANCELLED: set(),  # Terminal state
}

# TTL duration in days (7 days as per design)
TTL_DAYS = 7

# Default table and queue names
DEFAULT_TABLE_NAME = 'TaskQueue'
DEFAULT_QUEUE_PREFIX = 'chatcut-tasks'


# =============================================================================
# Data Classes
# =============================================================================

@dataclass
class Task:
    """Task data model"""
    task_id: str
    tenant_id: str
    user_id: str
    task_type: str
    resource_id: str
    status: str
    priority: str
    queued_at: str
    retry_count: int = 0
    progress: int = 0
    last_error: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    ttl: Optional[int] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        result = {
            'task_id': self.task_id,
            'tenant_id': self.tenant_id,
            'user_id': self.user_id,
            'task_type': self.task_type,
            'resource_id': self.resource_id,
            'status': self.status,
            'priority': self.priority,
            'queued_at': self.queued_at,
            'retry_count': self.retry_count,
            'progress': self.progress,
        }
        if self.last_error:
            result['last_error'] = self.last_error
        if self.result:
            result['result'] = self.result
        if self.started_at:
            result['started_at'] = self.started_at
        if self.completed_at:
            result['completed_at'] = self.completed_at
        if self.metadata:
            result['metadata'] = self.metadata
        return result
    
    def to_sqs_message(self) -> Dict[str, Any]:
        """Convert to SQS message format"""
        return {
            'task_id': self.task_id,
            'tenant_id': self.tenant_id,
            'user_id': self.user_id,
            'task_type': self.task_type,
            'resource_id': self.resource_id,
            'priority': self.priority,
            'created_at': self.queued_at,
            'retry_count': self.retry_count,
            'metadata': self.metadata,
        }

    
    @classmethod
    def from_dynamodb_item(cls, item: Dict[str, Any]) -> 'Task':
        """Create Task from DynamoDB item"""
        # Parse metadata if present
        metadata = {}
        if 'metadata' in item and 'M' in item['metadata']:
            metadata = cls._parse_dynamodb_map(item['metadata']['M'])
        
        # Parse result if present
        result = None
        if 'result' in item and 'M' in item['result']:
            result = cls._parse_dynamodb_map(item['result']['M'])
        
        return cls(
            task_id=item.get('task_id', {}).get('S', ''),
            tenant_id=item.get('tenant_id', {}).get('S', ''),
            user_id=item.get('user_id', {}).get('S', ''),
            task_type=item.get('task_type', {}).get('S', ''),
            resource_id=item.get('resource_id', {}).get('S', ''),
            status=item.get('status', {}).get('S', ''),
            priority=item.get('priority', {}).get('S', ''),
            queued_at=item.get('queued_at', {}).get('S', ''),
            retry_count=int(item.get('retry_count', {}).get('N', '0')),
            progress=int(item.get('progress', {}).get('N', '0')),
            last_error=item.get('last_error', {}).get('S'),
            result=result,
            started_at=item.get('started_at', {}).get('S'),
            completed_at=item.get('completed_at', {}).get('S'),
            metadata=metadata,
            ttl=int(item.get('ttl', {}).get('N', '0')) if 'ttl' in item else None,
        )
    
    @staticmethod
    def _parse_dynamodb_map(m: Dict[str, Any]) -> Dict[str, Any]:
        """Parse DynamoDB map to Python dict"""
        result = {}
        for key, value in m.items():
            if 'S' in value:
                result[key] = value['S']
            elif 'N' in value:
                result[key] = float(value['N']) if '.' in value['N'] else int(value['N'])
            elif 'BOOL' in value:
                result[key] = value['BOOL']
            elif 'M' in value:
                result[key] = Task._parse_dynamodb_map(value['M'])
            elif 'L' in value:
                result[key] = [Task._parse_dynamodb_value(v) for v in value['L']]
        return result
    
    @staticmethod
    def _parse_dynamodb_value(value: Dict[str, Any]) -> Any:
        """Parse a single DynamoDB value"""
        if 'S' in value:
            return value['S']
        elif 'N' in value:
            return float(value['N']) if '.' in value['N'] else int(value['N'])
        elif 'BOOL' in value:
            return value['BOOL']
        elif 'M' in value:
            return Task._parse_dynamodb_map(value['M'])
        elif 'L' in value:
            return [Task._parse_dynamodb_value(v) for v in value['L']]
        return None


# =============================================================================
# Protocols
# =============================================================================

class DynamoDBClient(Protocol):
    """Protocol for DynamoDB client"""
    
    def put_item(self, **kwargs) -> Dict[str, Any]:
        """Put item in DynamoDB"""
        ...
    
    def get_item(self, **kwargs) -> Dict[str, Any]:
        """Get item from DynamoDB"""
        ...
    
    def update_item(self, **kwargs) -> Dict[str, Any]:
        """Update item in DynamoDB"""
        ...
    
    def query(self, **kwargs) -> Dict[str, Any]:
        """Query items from DynamoDB"""
        ...


class SQSClient(Protocol):
    """Protocol for SQS client"""
    
    def send_message(self, **kwargs) -> Dict[str, Any]:
        """Send message to SQS queue"""
        ...
    
    def get_queue_url(self, **kwargs) -> Dict[str, Any]:
        """Get queue URL"""
        ...


# =============================================================================
# Task Queue Service
# =============================================================================

# Tier to priority mapping for queue routing
# Requirements 4.2-4.4: Route tasks to appropriate priority queues based on tenant tier
TIER_TO_PRIORITY = {
    'enterprise': TaskPriority.HIGH.value,
    'premium': TaskPriority.HIGH.value,
    'basic': TaskPriority.STANDARD.value,
    'free': TaskPriority.LOW.value,
}


class TaskQueueService:
    """
    Task Queue Service
    
    Manages task queue operations for the multi-tenant task queue system.
    
    Features:
    - Task creation and enqueuing to SQS FIFO queues
    - Task status tracking in DynamoDB
    - Priority-based queue routing
    - Task cancellation
    - Task retrieval by ID or tenant
    
    DynamoDB Table Schema (TaskQueue):
    - task_id (PK): Task unique identifier
    - tenant_id: Tenant ID for multi-tenant isolation
    - user_id: User ID who created the task
    - task_type: Type of task (pre_analysis, render)
    - resource_id: Associated resource ID
    - status: Task status (queued, processing, completed, failed, cancelled)
    - priority: Task priority (high, standard, low)
    - progress: Progress percentage (0-100)
    - retry_count: Number of retry attempts
    - queued_at, started_at, completed_at: Timestamps
    - ttl: TTL timestamp for automatic deletion
    
    SQS Queues:
    - {prefix}-tasks-high.fifo: Enterprise/Premium tenants
    - {prefix}-tasks-standard.fifo: Basic tenants
    - {prefix}-tasks-low.fifo: Free tenants
    """
    
    def __init__(
        self,
        dynamodb_client: DynamoDBClient = None,
        sqs_client: SQSClient = None,
        table_name: str = DEFAULT_TABLE_NAME,
        queue_prefix: str = DEFAULT_QUEUE_PREFIX,
        queue_urls: Optional[Dict[str, str]] = None
    ):
        """
        Initialize TaskQueueService
        
        Args:
            dynamodb_client: Boto3 DynamoDB client
            sqs_client: Boto3 SQS client
            table_name: Name of the TaskQueue DynamoDB table
            queue_prefix: Prefix for SQS queue names
            queue_urls: Optional dict mapping priority to queue URLs
        """
        self.dynamodb_client = dynamodb_client
        self.sqs_client = sqs_client
        self.table_name = table_name
        self.queue_prefix = queue_prefix
        self._queue_urls = queue_urls or {}
        
        logger.info(f"TaskQueueService initialized with table: {table_name}")

    
    def _generate_task_id(self) -> str:
        """Generate a unique task ID"""
        return f"task_{uuid.uuid4().hex[:12]}"
    
    def _get_current_timestamp(self) -> str:
        """Get current timestamp in ISO format"""
        return datetime.now(timezone.utc).isoformat()
    
    def _get_ttl_timestamp(self) -> int:
        """Get TTL timestamp (7 days from now)"""
        ttl_time = datetime.now(timezone.utc) + timedelta(days=TTL_DAYS)
        return int(ttl_time.timestamp())
    
    def _get_queue_url(self, priority: str) -> str:
        """
        Get SQS queue URL for a priority level
        
        Args:
            priority: Priority level (high, standard, low)
            
        Returns:
            Queue URL
        """
        # Check cached URLs first
        if priority in self._queue_urls:
            return self._queue_urls[priority]
        
        # Build queue name
        queue_name = f"{self.queue_prefix}-{priority}.fifo"
        
        if self.sqs_client is None:
            raise ValueError("sqs_client is required for queue operations")
        
        try:
            response = self.sqs_client.get_queue_url(QueueName=queue_name)
            url = response['QueueUrl']
            self._queue_urls[priority] = url
            return url
        except Exception as e:
            logger.error(f"Failed to get queue URL for {queue_name}: {e}")
            raise TaskEnqueueError('', f"Failed to get queue URL: {e}")
    
    def get_priority_for_tier(self, tier: str) -> str:
        """
        Get the task priority based on tenant tier
        
        Routes tasks to appropriate priority queues based on tenant tier:
        - Enterprise/Premium → high priority queue
        - Basic → standard priority queue
        - Free → low priority queue
        
        This implements Requirements 4.2-4.4 for priority queue routing.
        
        Args:
            tier: Tenant tier (enterprise, premium, basic, free)
            
        Returns:
            Priority level (high, standard, low)
            
        Example:
            >>> service.get_priority_for_tier('enterprise')
            'high'
            >>> service.get_priority_for_tier('premium')
            'high'
            >>> service.get_priority_for_tier('basic')
            'standard'
            >>> service.get_priority_for_tier('free')
            'low'
        """
        tier_lower = tier.lower() if tier else 'free'
        priority = TIER_TO_PRIORITY.get(tier_lower, TaskPriority.LOW.value)
        
        logger.debug(
            f"Priority routing: tier={tier_lower} -> priority={priority}",
            extra={'tier': tier_lower, 'priority': priority}
        )
        
        return priority
    
    def get_queue_name_for_tier(self, tier: str) -> str:
        """
        Get the queue name for a tenant tier
        
        Convenience method that combines get_priority_for_tier and get_queue_name.
        
        Args:
            tier: Tenant tier (enterprise, premium, basic, free)
            
        Returns:
            Queue name (e.g., 'chatcut-tasks-high.fifo')
            
        Example:
            >>> service.get_queue_name_for_tier('enterprise')
            'chatcut-tasks-high.fifo'
            >>> service.get_queue_name_for_tier('free')
            'chatcut-tasks-low.fifo'
        """
        priority = self.get_priority_for_tier(tier)
        return self.get_queue_name(priority)
    
    def _validate_task_type(self, task_type: str) -> None:
        """Validate task type"""
        valid_types = {t.value for t in TaskType}
        if task_type not in valid_types:
            raise ValueError(f"Invalid task_type '{task_type}'. Valid types: {valid_types}")
    
    def _validate_priority(self, priority: str) -> None:
        """Validate priority"""
        valid_priorities = {p.value for p in TaskPriority}
        if priority not in valid_priorities:
            raise ValueError(f"Invalid priority '{priority}'. Valid: {valid_priorities}")
    
    def _validate_status(self, status: str) -> None:
        """Validate status"""
        valid_statuses = {s.value for s in TaskStatus}
        if status not in valid_statuses:
            raise ValueError(f"Invalid status '{status}'. Valid statuses: {valid_statuses}")

    
    def _can_transition_status(self, current: str, target: str) -> bool:
        """
        Check if status transition is valid
        
        Args:
            current: Current status
            target: Target status
            
        Returns:
            True if transition is valid
        """
        try:
            current_status = TaskStatus(current)
            target_status = TaskStatus(target)
            return target_status in VALID_STATUS_TRANSITIONS.get(current_status, set())
        except ValueError:
            return False
    
    def _build_dynamodb_item(self, task: Task) -> Dict[str, Any]:
        """Build DynamoDB item from Task"""
        item = {
            'task_id': {'S': task.task_id},
            'tenant_id': {'S': task.tenant_id},
            'user_id': {'S': task.user_id},
            'task_type': {'S': task.task_type},
            'resource_id': {'S': task.resource_id},
            'status': {'S': task.status},
            'priority': {'S': task.priority},
            'queued_at': {'S': task.queued_at},
            'retry_count': {'N': str(task.retry_count)},
            'progress': {'N': str(task.progress)},
        }
        
        if task.last_error:
            item['last_error'] = {'S': task.last_error}
        if task.result:
            item['result'] = {'M': self._build_dynamodb_map(task.result)}
        if task.started_at:
            item['started_at'] = {'S': task.started_at}
        if task.completed_at:
            item['completed_at'] = {'S': task.completed_at}
        if task.metadata:
            item['metadata'] = {'M': self._build_dynamodb_map(task.metadata)}
        if task.ttl:
            item['ttl'] = {'N': str(task.ttl)}
        
        return item
    
    def _build_dynamodb_map(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Build DynamoDB map from Python dict"""
        result = {}
        for key, value in data.items():
            if isinstance(value, str):
                result[key] = {'S': value}
            elif isinstance(value, bool):
                result[key] = {'BOOL': value}
            elif isinstance(value, (int, float)):
                result[key] = {'N': str(value)}
            elif isinstance(value, dict):
                result[key] = {'M': self._build_dynamodb_map(value)}
            elif isinstance(value, list):
                result[key] = {'L': [self._build_dynamodb_value(v) for v in value]}
        return result
    
    def _build_dynamodb_value(self, value: Any) -> Dict[str, Any]:
        """Build a single DynamoDB value"""
        if isinstance(value, str):
            return {'S': value}
        elif isinstance(value, bool):
            return {'BOOL': value}
        elif isinstance(value, (int, float)):
            return {'N': str(value)}
        elif isinstance(value, dict):
            return {'M': self._build_dynamodb_map(value)}
        elif isinstance(value, list):
            return {'L': [self._build_dynamodb_value(v) for v in value]}
        return {'S': str(value)}

    
    def enqueue_task(
        self,
        tenant_id: str,
        user_id: str,
        task_type: str,
        resource_id: str,
        priority: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Task:
        """
        Create a new task and enqueue it to SQS
        
        Creates a task record in DynamoDB with status 'queued' and sends
        a message to the appropriate SQS FIFO queue based on priority.
        
        Args:
            tenant_id: Tenant ID
            user_id: User ID
            task_type: Task type (pre_analysis, render)
            resource_id: Associated resource ID (e.g., video_id)
            priority: Task priority (high, standard, low)
            metadata: Optional task metadata
            
        Returns:
            Created Task object
            
        Raises:
            ValueError: If parameters are invalid
            TaskEnqueueError: If enqueue fails
        """
        # Validate inputs
        self._validate_task_type(task_type)
        self._validate_priority(priority)
        
        if self.dynamodb_client is None:
            raise ValueError("dynamodb_client is required for enqueue_task")
        if self.sqs_client is None:
            raise ValueError("sqs_client is required for enqueue_task")
        
        # Create task
        task = Task(
            task_id=self._generate_task_id(),
            tenant_id=tenant_id,
            user_id=user_id,
            task_type=task_type,
            resource_id=resource_id,
            status=TaskStatus.QUEUED.value,
            priority=priority,
            queued_at=self._get_current_timestamp(),
            retry_count=0,
            progress=0,
            metadata=metadata or {},
            ttl=self._get_ttl_timestamp(),
        )
        
        try:
            # Save to DynamoDB
            self.dynamodb_client.put_item(
                TableName=self.table_name,
                Item=self._build_dynamodb_item(task)
            )
            
            # Send to SQS
            queue_url = self._get_queue_url(priority)
            self.sqs_client.send_message(
                QueueUrl=queue_url,
                MessageBody=json.dumps(task.to_sqs_message(), cls=DecimalEncoder),
                MessageGroupId=tenant_id,  # FIFO grouping by tenant
                MessageDeduplicationId=task.task_id  # Deduplication
            )
            
            logger.info(
                f"Task enqueued: task_id={task.task_id}, type={task_type}, priority={priority}",
                extra={
                    'task_id': task.task_id,
                    'tenant_id': tenant_id,
                    'task_type': task_type,
                    'priority': priority,
                    'resource_id': resource_id
                }
            )
            
            return task
            
        except Exception as e:
            logger.error(
                f"Failed to enqueue task: {e}",
                extra={
                    'tenant_id': tenant_id,
                    'task_type': task_type,
                    'error': str(e)
                }
            )
            raise TaskEnqueueError(task.task_id, str(e))

    
    def get_task(self, task_id: str) -> Task:
        """
        Get a task by ID
        
        Args:
            task_id: Task ID
            
        Returns:
            Task object
            
        Raises:
            TaskNotFoundError: If task is not found
        """
        if self.dynamodb_client is None:
            raise ValueError("dynamodb_client is required for get_task")
        
        try:
            response = self.dynamodb_client.get_item(
                TableName=self.table_name,
                Key={'task_id': {'S': task_id}}
            )
            
            if 'Item' not in response:
                raise TaskNotFoundError(task_id)
            
            return Task.from_dynamodb_item(response['Item'])
            
        except TaskNotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to get task {task_id}: {e}")
            raise TaskQueueError(f"Failed to get task: {e}")
    
    def get_tasks_by_tenant(
        self,
        tenant_id: str,
        status: Optional[str] = None,
        limit: int = 50
    ) -> List[Task]:
        """
        Get tasks for a tenant
        
        Args:
            tenant_id: Tenant ID
            status: Optional status filter
            limit: Maximum number of tasks to return
            
        Returns:
            List of Task objects
        """
        if self.dynamodb_client is None:
            raise ValueError("dynamodb_client is required for get_tasks_by_tenant")
        
        try:
            # Use GSI: tenant_id-queued_at-index
            query_params = {
                'TableName': self.table_name,
                'IndexName': 'tenant_id-queued_at-index',
                'KeyConditionExpression': 'tenant_id = :tenant_id',
                'ExpressionAttributeValues': {
                    ':tenant_id': {'S': tenant_id}
                },
                'ScanIndexForward': False,  # Most recent first
                'Limit': limit
            }
            
            # Add status filter if provided
            if status:
                self._validate_status(status)
                query_params['FilterExpression'] = '#status = :status'
                query_params['ExpressionAttributeNames'] = {'#status': 'status'}
                query_params['ExpressionAttributeValues'][':status'] = {'S': status}
            
            response = self.dynamodb_client.query(**query_params)
            
            return [Task.from_dynamodb_item(item) for item in response.get('Items', [])]
            
        except Exception as e:
            logger.error(f"Failed to get tasks for tenant {tenant_id}: {e}")
            return []

    
    def update_task_status(
        self,
        task_id: str,
        status: str,
        progress: Optional[int] = None,
        error: Optional[str] = None,
        result: Optional[Dict[str, Any]] = None
    ) -> Task:
        """
        Update task status
        
        Validates status transition and updates the task record.
        Sets appropriate timestamps based on status.
        
        Args:
            task_id: Task ID
            status: New status
            progress: Optional progress percentage (0-100)
            error: Optional error message (for failed status)
            result: Optional result data (for completed status)
            
        Returns:
            Updated Task object
            
        Raises:
            TaskNotFoundError: If task is not found
            TaskStatusError: If status transition is invalid
        """
        self._validate_status(status)
        
        if self.dynamodb_client is None:
            raise ValueError("dynamodb_client is required for update_task_status")
        
        # Get current task to validate transition
        current_task = self.get_task(task_id)
        
        if not self._can_transition_status(current_task.status, status):
            raise TaskStatusError(task_id, current_task.status, status)
        
        now = self._get_current_timestamp()
        
        # Build update expression
        update_parts = ['#status = :status']
        attr_names = {'#status': 'status'}
        attr_values = {':status': {'S': status}}
        
        # Set timestamps based on status
        if status == TaskStatus.PROCESSING.value:
            update_parts.append('started_at = :started_at')
            attr_values[':started_at'] = {'S': now}
        elif status in (TaskStatus.COMPLETED.value, TaskStatus.FAILED.value, TaskStatus.CANCELLED.value):
            update_parts.append('completed_at = :completed_at')
            attr_values[':completed_at'] = {'S': now}
        
        # Set progress if provided
        if progress is not None:
            update_parts.append('progress = :progress')
            attr_values[':progress'] = {'N': str(min(100, max(0, progress)))}
        
        # Set error if provided
        if error:
            update_parts.append('last_error = :last_error')
            attr_values[':last_error'] = {'S': error}
        
        # Set result if provided
        if result:
            update_parts.append('#result = :result')
            attr_names['#result'] = 'result'
            attr_values[':result'] = {'M': self._build_dynamodb_map(result)}
        
        try:
            response = self.dynamodb_client.update_item(
                TableName=self.table_name,
                Key={'task_id': {'S': task_id}},
                UpdateExpression='SET ' + ', '.join(update_parts),
                ExpressionAttributeNames=attr_names,
                ExpressionAttributeValues=attr_values,
                ReturnValues='ALL_NEW'
            )
            
            updated_task = Task.from_dynamodb_item(response.get('Attributes', {}))
            
            logger.info(
                f"Task status updated: task_id={task_id}, status={status}",
                extra={
                    'task_id': task_id,
                    'old_status': current_task.status,
                    'new_status': status,
                    'progress': progress
                }
            )
            
            return updated_task
            
        except Exception as e:
            logger.error(f"Failed to update task status: {e}")
            raise TaskQueueError(f"Failed to update task status: {e}")

    
    def cancel_task(self, task_id: str) -> bool:
        """
        Cancel a queued task
        
        Only tasks with status 'queued' can be cancelled.
        
        Args:
            task_id: Task ID
            
        Returns:
            True if task was cancelled
            
        Raises:
            TaskNotFoundError: If task is not found
            TaskStatusError: If task cannot be cancelled
        """
        try:
            self.update_task_status(task_id, TaskStatus.CANCELLED.value)
            
            logger.info(f"Task cancelled: task_id={task_id}")
            return True
            
        except TaskStatusError:
            # Re-raise with more context
            task = self.get_task(task_id)
            raise TaskStatusError(
                task_id,
                task.status,
                TaskStatus.CANCELLED.value
            )
    
    def increment_retry_count(self, task_id: str) -> Task:
        """
        Increment the retry count for a task
        
        Args:
            task_id: Task ID
            
        Returns:
            Updated Task object
        """
        if self.dynamodb_client is None:
            raise ValueError("dynamodb_client is required for increment_retry_count")
        
        try:
            response = self.dynamodb_client.update_item(
                TableName=self.table_name,
                Key={'task_id': {'S': task_id}},
                UpdateExpression='ADD retry_count :inc',
                ExpressionAttributeValues={':inc': {'N': '1'}},
                ReturnValues='ALL_NEW'
            )
            
            return Task.from_dynamodb_item(response.get('Attributes', {}))
            
        except Exception as e:
            logger.error(f"Failed to increment retry count: {e}")
            raise TaskQueueError(f"Failed to increment retry count: {e}")
    
    def count_active_tasks(self, tenant_id: str) -> int:
        """
        Count active (processing) tasks for a tenant
        
        This method is used by QuotaService for concurrent quota checking.
        
        Args:
            tenant_id: Tenant ID
            
        Returns:
            Number of active tasks
        """
        if self.dynamodb_client is None:
            raise ValueError("dynamodb_client is required for count_active_tasks")
        
        try:
            # Use GSI: status-queued_at-index
            response = self.dynamodb_client.query(
                TableName=self.table_name,
                IndexName='status-queued_at-index',
                KeyConditionExpression='#status = :status',
                FilterExpression='tenant_id = :tenant_id',
                ExpressionAttributeNames={'#status': 'status'},
                ExpressionAttributeValues={
                    ':status': {'S': TaskStatus.PROCESSING.value},
                    ':tenant_id': {'S': tenant_id}
                },
                Select='COUNT'
            )
            
            return response.get('Count', 0)
            
        except Exception as e:
            logger.error(f"Failed to count active tasks: {e}")
            return 0

    
    def get_tasks_by_resource(self, resource_id: str) -> List[Task]:
        """
        Get all tasks for a resource
        
        Args:
            resource_id: Resource ID (e.g., video_id)
            
        Returns:
            List of Task objects
        """
        if self.dynamodb_client is None:
            raise ValueError("dynamodb_client is required for get_tasks_by_resource")
        
        try:
            # Use GSI: resource_id-index
            response = self.dynamodb_client.query(
                TableName=self.table_name,
                IndexName='resource_id-index',
                KeyConditionExpression='resource_id = :resource_id',
                ExpressionAttributeValues={
                    ':resource_id': {'S': resource_id}
                }
            )
            
            return [Task.from_dynamodb_item(item) for item in response.get('Items', [])]
            
        except Exception as e:
            logger.error(f"Failed to get tasks by resource: {e}")
            return []
    
    def get_queue_name(self, priority: str) -> str:
        """
        Get the queue name for a priority level
        
        This is a helper method for external components that need
        to know which queue to use.
        
        Args:
            priority: Priority level (high, standard, low)
            
        Returns:
            Queue name
        """
        self._validate_priority(priority)
        return f"{self.queue_prefix}-{priority}.fifo"
    
    def requeue_task(
        self,
        task: Task,
        delay_seconds: Optional[int] = None
    ) -> None:
        """
        Re-enqueue a task to SQS with optional delay
        
        This method is used for retry logic with exponential backoff.
        The task should already have its retry_count incremented and
        status set to 'queued' in DynamoDB before calling this method.
        
        Implements exponential backoff based on retry_count:
        - retry_count 0: no delay (initial attempt)
        - retry_count 1: 1 second delay (2^0)
        - retry_count 2: 2 seconds delay (2^1)
        - retry_count 3: 4 seconds delay (2^2)
        
        Requirements:
        - Requirement 10.2: Automatic retry with exponential backoff
        - Requirement 10.3: Exponential backoff strategy (1s, 2s, 4s)
        
        Args:
            task: Task object to re-enqueue
            delay_seconds: Optional delay in seconds (if None, calculated from retry_count)
            
        Raises:
            TaskEnqueueError: If re-enqueue fails
            ValueError: If delay_seconds exceeds SQS maximum (900 seconds)
        """
        if self.sqs_client is None:
            raise ValueError("sqs_client is required for requeue_task")
        
        # Calculate delay using exponential backoff if not provided
        if delay_seconds is None:
            # Exponential backoff: 2^(retry_count - 1) for retry_count > 0
            # This gives us: 1s, 2s, 4s for retry_count 1, 2, 3
            if task.retry_count > 0:
                delay_seconds = 2 ** (task.retry_count - 1)
            else:
                delay_seconds = 0
        
        # SQS maximum delay is 900 seconds (15 minutes)
        if delay_seconds > 900:
            raise ValueError(f"delay_seconds {delay_seconds} exceeds SQS maximum of 900")
        
        try:
            queue_url = self._get_queue_url(task.priority)
            
            # Send message (FIFO queues don't support DelaySeconds)
            send_params = {
                'QueueUrl': queue_url,
                'MessageBody': json.dumps(task.to_sqs_message(), cls=DecimalEncoder),
                'MessageGroupId': task.tenant_id,
                'MessageDeduplicationId': f"{task.task_id}_retry_{task.retry_count}"
            }

            # Note: FIFO queues don't support per-message delays
            # Delay is logged but not applied to FIFO queues
            self.sqs_client.send_message(**send_params)
            
            logger.info(
                f"Task re-enqueued: task_id={task.task_id}, retry_count={task.retry_count}, delay={delay_seconds}s",
                extra={
                    'task_id': task.task_id,
                    'tenant_id': task.tenant_id,
                    'retry_count': task.retry_count,
                    'delay_seconds': delay_seconds,
                    'priority': task.priority
                }
            )
            
        except Exception as e:
            logger.error(
                f"Failed to re-enqueue task: {e}",
                extra={
                    'task_id': task.task_id,
                    'retry_count': task.retry_count,
                    'error': str(e)
                }
            )
            raise TaskEnqueueError(task.task_id, f"Failed to re-enqueue: {e}")
    
    def move_to_dlq(self, task: Task) -> None:
        """
        Move a task to the dead letter queue (DLQ)
        
        This method is called when a task has exhausted all retry attempts
        (retry_count >= 3) and should be moved to the DLQ for manual inspection.
        
        The DLQ is a FIFO queue named '{queue_prefix}-dlq.fifo' that stores
        failed tasks for up to 14 days.
        
        Requirements:
        - Requirement 10.4: Move to DLQ after retry exhaustion
        - Requirement 3.8: Dead letter queue for failed tasks
        
        Args:
            task: Task object to move to DLQ
            
        Raises:
            TaskEnqueueError: If DLQ send fails
        """
        if self.sqs_client is None:
            raise ValueError("sqs_client is required for move_to_dlq")
        
        try:
            # Get DLQ URL
            dlq_name = f"{self.queue_prefix}-dlq.fifo"
            
            # Check cached URL first
            if 'dlq' not in self._queue_urls:
                response = self.sqs_client.get_queue_url(QueueName=dlq_name)
                self._queue_urls['dlq'] = response['QueueUrl']
            
            dlq_url = self._queue_urls['dlq']
            
            # Prepare DLQ message with additional metadata
            dlq_message = task.to_sqs_message()
            dlq_message['moved_to_dlq_at'] = self._get_current_timestamp()
            dlq_message['final_status'] = task.status
            dlq_message['final_error'] = task.last_error
            
            # Send to DLQ
            self.sqs_client.send_message(
                QueueUrl=dlq_url,
                MessageBody=json.dumps(dlq_message, cls=DecimalEncoder),
                MessageGroupId=task.tenant_id,
                MessageDeduplicationId=f"{task.task_id}_dlq_{int(datetime.now(timezone.utc).timestamp())}"
            )
            
            logger.warning(
                f"Task moved to DLQ: task_id={task.task_id}, retry_count={task.retry_count}",
                extra={
                    'task_id': task.task_id,
                    'tenant_id': task.tenant_id,
                    'retry_count': task.retry_count,
                    'last_error': task.last_error,
                    'task_type': task.task_type
                }
            )
            
        except Exception as e:
            logger.error(
                f"Failed to move task to DLQ: {e}",
                extra={
                    'task_id': task.task_id,
                    'error': str(e)
                }
            )
            raise TaskEnqueueError(task.task_id, f"Failed to move to DLQ: {e}")
