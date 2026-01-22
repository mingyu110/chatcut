"""
Usage Service

This module provides usage tracking services for the multi-tenant task queue system.
It handles atomic increment operations for usage metrics and retrieval of usage data.

Requirements Implemented:
- Requirement 7: 租户使用量统计
- Task 2.2.2: 实现使用量追踪

Usage:
    usage_service = UsageService(dynamodb_client=boto3.client('dynamodb'))
    
    # Increment usage atomically
    usage_service.increment_usage(
        tenant_id='tenant_abc',
        metric='videos_uploaded',
        value=1
    )
    
    # Get daily usage
    usage = usage_service.get_daily_usage(tenant_id='tenant_abc')
    
    # Get usage range
    usages = usage_service.get_usage_range(
        tenant_id='tenant_abc',
        start_date='2024-12-01',
        end_date='2024-12-17'
    )
"""

import logging
from dataclasses import dataclass, field
from typing import Dict, Optional, Any, List, Protocol
from datetime import datetime, timezone, timedelta
from decimal import Decimal

logger = logging.getLogger(__name__)


class UsageError(Exception):
    """Base usage error"""
    
    def __init__(self, message: str, status_code: int = 500):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class UsageUpdateError(UsageError):
    """Raised when usage update fails"""
    
    def __init__(self, tenant_id: str, metric: str, reason: str):
        message = f"Failed to update usage for tenant {tenant_id}, metric {metric}: {reason}"
        super().__init__(message)
        self.tenant_id = tenant_id
        self.metric = metric
        self.reason = reason


@dataclass
class TenantUsage:
    """Tenant daily usage statistics"""
    tenant_id: str
    date: str
    videos_uploaded: int = 0
    videos_analyzed: int = 0
    renders_completed: int = 0
    tokens_consumed: int = 0
    storage_bytes: int = 0
    cost_usd: float = 0.0
    updated_at: Optional[str] = None
    ttl: Optional[int] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        result = {
            'tenant_id': self.tenant_id,
            'date': self.date,
            'videos_uploaded': self.videos_uploaded,
            'videos_analyzed': self.videos_analyzed,
            'renders_completed': self.renders_completed,
            'tokens_consumed': self.tokens_consumed,
            'storage_bytes': self.storage_bytes,
            'cost_usd': self.cost_usd,
        }
        if self.updated_at:
            result['updated_at'] = self.updated_at
        return result
    
    @classmethod
    def from_dynamodb_item(cls, item: Dict[str, Any]) -> 'TenantUsage':
        """Create TenantUsage from DynamoDB item"""
        return cls(
            tenant_id=item.get('tenant_id', {}).get('S', ''),
            date=item.get('date', {}).get('S', ''),
            videos_uploaded=int(item.get('videos_uploaded', {}).get('N', '0')),
            videos_analyzed=int(item.get('videos_analyzed', {}).get('N', '0')),
            renders_completed=int(item.get('renders_completed', {}).get('N', '0')),
            tokens_consumed=int(item.get('tokens_consumed', {}).get('N', '0')),
            storage_bytes=int(item.get('storage_bytes', {}).get('N', '0')),
            cost_usd=float(item.get('cost_usd', {}).get('N', '0.0')),
            updated_at=item.get('updated_at', {}).get('S'),
            ttl=int(item.get('ttl', {}).get('N', '0')) if 'ttl' in item else None,
        )


class DynamoDBClient(Protocol):
    """Protocol for DynamoDB client"""
    
    def update_item(self, **kwargs) -> Dict[str, Any]:
        """Update item in DynamoDB"""
        ...
    
    def get_item(self, **kwargs) -> Dict[str, Any]:
        """Get item from DynamoDB"""
        ...
    
    def query(self, **kwargs) -> Dict[str, Any]:
        """Query items from DynamoDB"""
        ...


# Valid metrics that can be incremented
VALID_METRICS = {
    'videos_uploaded',
    'videos_analyzed',
    'renders_completed',
    'tokens_consumed',
    'storage_bytes',
}

# Metrics that support float values
FLOAT_METRICS = {'cost_usd'}

# TTL duration in days (90 days as per design)
TTL_DAYS = 90


class UsageService:
    """
    Usage Service
    
    Manages tenant usage tracking for the multi-tenant task queue system.
    
    Features:
    - Atomic increment operations using DynamoDB UpdateItem
    - Daily usage retrieval
    - Date range usage queries
    - Automatic TTL management (90 days retention)
    
    DynamoDB Table Schema (TenantUsage):
    - tenant_id (PK): Tenant ID
    - date (SK): Date in YYYY-MM-DD format
    - videos_uploaded: Number of videos uploaded
    - videos_analyzed: Number of videos analyzed
    - renders_completed: Number of renders completed
    - tokens_consumed: Number of tokens consumed
    - storage_bytes: Storage used in bytes
    - cost_usd: Cost in USD
    - updated_at: Last update timestamp
    - ttl: TTL timestamp for automatic deletion
    """
    
    def __init__(
        self,
        dynamodb_client: DynamoDBClient = None,
        table_name: str = 'TenantUsage'
    ):
        """
        Initialize UsageService
        
        Args:
            dynamodb_client: Boto3 DynamoDB client
            table_name: Name of the TenantUsage table
        """
        self.dynamodb_client = dynamodb_client
        self.table_name = table_name
        
        logger.info(f"UsageService initialized with table: {table_name}")
    
    def _get_current_date(self) -> str:
        """Get current date in YYYY-MM-DD format"""
        return datetime.now(timezone.utc).strftime('%Y-%m-%d')
    
    def _get_ttl_timestamp(self) -> int:
        """Get TTL timestamp (90 days from now)"""
        ttl_time = datetime.now(timezone.utc) + timedelta(days=TTL_DAYS)
        return int(ttl_time.timestamp())
    
    def _validate_metric(self, metric: str) -> None:
        """
        Validate that metric is a valid usage metric
        
        Args:
            metric: Metric name to validate
            
        Raises:
            ValueError: If metric is not valid
        """
        all_metrics = VALID_METRICS | FLOAT_METRICS
        if metric not in all_metrics:
            raise ValueError(
                f"Invalid metric '{metric}'. Valid metrics are: {sorted(all_metrics)}"
            )
    
    def increment_usage(
        self,
        tenant_id: str,
        metric: str,
        value: int = 1,
        date: Optional[str] = None
    ) -> TenantUsage:
        """
        Atomically increment a usage metric for a tenant
        
        Uses DynamoDB UpdateItem with ADD operation for atomic increment.
        Creates the record if it doesn't exist.
        
        Args:
            tenant_id: Tenant ID
            metric: Metric to increment (videos_uploaded, videos_analyzed, etc.)
            value: Value to add (default: 1)
            date: Date in YYYY-MM-DD format (default: today)
            
        Returns:
            Updated TenantUsage object
            
        Raises:
            ValueError: If metric is invalid
            UsageUpdateError: If update fails
        """
        self._validate_metric(metric)
        
        if self.dynamodb_client is None:
            raise ValueError("dynamodb_client is required for increment_usage")
        
        if date is None:
            date = self._get_current_date()
        
        now = datetime.now(timezone.utc).isoformat()
        ttl = self._get_ttl_timestamp()
        
        try:
            # Use UpdateItem with ADD for atomic increment
            # This creates the item if it doesn't exist
            response = self.dynamodb_client.update_item(
                TableName=self.table_name,
                Key={
                    'tenant_id': {'S': tenant_id},
                    'date': {'S': date}
                },
                UpdateExpression=(
                    'ADD #metric :value '
                    'SET updated_at = :updated_at, '
                    '#ttl = if_not_exists(#ttl, :ttl)'
                ),
                ExpressionAttributeNames={
                    '#metric': metric,
                    '#ttl': 'ttl'
                },
                ExpressionAttributeValues={
                    ':value': {'N': str(value)},
                    ':updated_at': {'S': now},
                    ':ttl': {'N': str(ttl)}
                },
                ReturnValues='ALL_NEW'
            )
            
            logger.info(
                f"Usage incremented: tenant={tenant_id}, metric={metric}, value={value}",
                extra={
                    'tenant_id': tenant_id,
                    'metric': metric,
                    'value': value,
                    'date': date
                }
            )
            
            return TenantUsage.from_dynamodb_item(response.get('Attributes', {}))
            
        except Exception as e:
            logger.error(
                f"Failed to increment usage: {e}",
                extra={
                    'tenant_id': tenant_id,
                    'metric': metric,
                    'value': value,
                    'error': str(e)
                }
            )
            raise UsageUpdateError(tenant_id, metric, str(e))
    
    def increment_cost(
        self,
        tenant_id: str,
        cost_usd: float,
        date: Optional[str] = None
    ) -> TenantUsage:
        """
        Atomically increment cost for a tenant
        
        Args:
            tenant_id: Tenant ID
            cost_usd: Cost to add in USD
            date: Date in YYYY-MM-DD format (default: today)
            
        Returns:
            Updated TenantUsage object
            
        Raises:
            UsageUpdateError: If update fails
        """
        if self.dynamodb_client is None:
            raise ValueError("dynamodb_client is required for increment_cost")
        
        if date is None:
            date = self._get_current_date()
        
        now = datetime.now(timezone.utc).isoformat()
        ttl = self._get_ttl_timestamp()
        
        try:
            response = self.dynamodb_client.update_item(
                TableName=self.table_name,
                Key={
                    'tenant_id': {'S': tenant_id},
                    'date': {'S': date}
                },
                UpdateExpression=(
                    'ADD cost_usd :value '
                    'SET updated_at = :updated_at, '
                    '#ttl = if_not_exists(#ttl, :ttl)'
                ),
                ExpressionAttributeNames={
                    '#ttl': 'ttl'
                },
                ExpressionAttributeValues={
                    ':value': {'N': str(cost_usd)},
                    ':updated_at': {'S': now},
                    ':ttl': {'N': str(ttl)}
                },
                ReturnValues='ALL_NEW'
            )
            
            logger.info(
                f"Cost incremented: tenant={tenant_id}, cost_usd={cost_usd}",
                extra={
                    'tenant_id': tenant_id,
                    'cost_usd': cost_usd,
                    'date': date
                }
            )
            
            return TenantUsage.from_dynamodb_item(response.get('Attributes', {}))
            
        except Exception as e:
            logger.error(
                f"Failed to increment cost: {e}",
                extra={
                    'tenant_id': tenant_id,
                    'cost_usd': cost_usd,
                    'error': str(e)
                }
            )
            raise UsageUpdateError(tenant_id, 'cost_usd', str(e))
    
    def get_daily_usage(
        self,
        tenant_id: str,
        date: Optional[str] = None
    ) -> TenantUsage:
        """
        Get daily usage for a tenant
        
        Args:
            tenant_id: Tenant ID
            date: Date in YYYY-MM-DD format (default: today)
            
        Returns:
            TenantUsage object (with zeros if no record exists)
        """
        if self.dynamodb_client is None:
            raise ValueError("dynamodb_client is required for get_daily_usage")
        
        if date is None:
            date = self._get_current_date()
        
        try:
            response = self.dynamodb_client.get_item(
                TableName=self.table_name,
                Key={
                    'tenant_id': {'S': tenant_id},
                    'date': {'S': date}
                }
            )
            
            if 'Item' in response:
                return TenantUsage.from_dynamodb_item(response['Item'])
            
            # Return empty usage if no record exists
            logger.debug(
                f"No usage record found for tenant={tenant_id}, date={date}",
                extra={'tenant_id': tenant_id, 'date': date}
            )
            return TenantUsage(tenant_id=tenant_id, date=date)
            
        except Exception as e:
            logger.error(
                f"Failed to get daily usage: {e}",
                extra={
                    'tenant_id': tenant_id,
                    'date': date,
                    'error': str(e)
                }
            )
            # Return empty usage on error to avoid breaking callers
            return TenantUsage(tenant_id=tenant_id, date=date)
    
    def get_usage_range(
        self,
        tenant_id: str,
        start_date: str,
        end_date: str
    ) -> List[TenantUsage]:
        """
        Get usage for a date range
        
        Args:
            tenant_id: Tenant ID
            start_date: Start date in YYYY-MM-DD format (inclusive)
            end_date: End date in YYYY-MM-DD format (inclusive)
            
        Returns:
            List of TenantUsage objects for each day in range
        """
        if self.dynamodb_client is None:
            raise ValueError("dynamodb_client is required for get_usage_range")
        
        try:
            response = self.dynamodb_client.query(
                TableName=self.table_name,
                KeyConditionExpression=(
                    'tenant_id = :tenant_id AND #date BETWEEN :start_date AND :end_date'
                ),
                ExpressionAttributeNames={
                    '#date': 'date'
                },
                ExpressionAttributeValues={
                    ':tenant_id': {'S': tenant_id},
                    ':start_date': {'S': start_date},
                    ':end_date': {'S': end_date}
                }
            )
            
            usages = [
                TenantUsage.from_dynamodb_item(item)
                for item in response.get('Items', [])
            ]
            
            logger.debug(
                f"Retrieved {len(usages)} usage records for tenant={tenant_id}",
                extra={
                    'tenant_id': tenant_id,
                    'start_date': start_date,
                    'end_date': end_date,
                    'count': len(usages)
                }
            )
            
            return usages
            
        except Exception as e:
            logger.error(
                f"Failed to get usage range: {e}",
                extra={
                    'tenant_id': tenant_id,
                    'start_date': start_date,
                    'end_date': end_date,
                    'error': str(e)
                }
            )
            return []
    
    def get_usage_summary(
        self,
        tenant_id: str,
        start_date: str,
        end_date: str
    ) -> Dict[str, Any]:
        """
        Get aggregated usage summary for a date range
        
        Args:
            tenant_id: Tenant ID
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            
        Returns:
            Dictionary with aggregated usage metrics
        """
        usages = self.get_usage_range(tenant_id, start_date, end_date)
        
        summary = {
            'tenant_id': tenant_id,
            'start_date': start_date,
            'end_date': end_date,
            'days_count': len(usages),
            'totals': {
                'videos_uploaded': sum(u.videos_uploaded for u in usages),
                'videos_analyzed': sum(u.videos_analyzed for u in usages),
                'renders_completed': sum(u.renders_completed for u in usages),
                'tokens_consumed': sum(u.tokens_consumed for u in usages),
                'cost_usd': round(sum(u.cost_usd for u in usages), 2),
            },
            'daily_breakdown': [u.to_dict() for u in usages]
        }
        
        # Calculate averages if we have data
        if usages:
            summary['averages'] = {
                'videos_uploaded': round(summary['totals']['videos_uploaded'] / len(usages), 2),
                'videos_analyzed': round(summary['totals']['videos_analyzed'] / len(usages), 2),
                'renders_completed': round(summary['totals']['renders_completed'] / len(usages), 2),
                'tokens_consumed': round(summary['totals']['tokens_consumed'] / len(usages), 2),
                'cost_usd': round(summary['totals']['cost_usd'] / len(usages), 2),
            }
        
        return summary
