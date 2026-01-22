"""
Quota Service

This module provides quota management services for the multi-tenant task queue system.
It handles quota checking for uploads, concurrent tasks, and video duration based on
tenant tier.

Requirements Implemented:
- Requirement 2: 租户配额管理
- Task 2.2.1: 实现 QuotaService

Usage:
    quota_service = QuotaService(
        tenant_repository=tenant_repo,
        usage_repository=usage_repo,
        task_repository=task_repo
    )
    
    # Check upload quota
    result = quota_service.check_upload_quota(tenant_id='tenant_abc')
    
    # Check concurrent quota
    result = quota_service.check_concurrent_quota(tenant_id='tenant_abc')
    
    # Check video duration quota
    result = quota_service.check_video_duration_quota(
        tenant_id='tenant_abc',
        duration_seconds=1800
    )
"""

import logging
from dataclasses import dataclass, field
from typing import Dict, Optional, Any, Protocol
from enum import Enum
from datetime import datetime, timezone, timedelta

logger = logging.getLogger(__name__)


class QuotaError(Exception):
    """Base quota error"""
    
    def __init__(self, message: str, status_code: int = 429):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class QuotaExceededError(QuotaError):
    """Raised when a quota limit is exceeded"""
    
    def __init__(
        self,
        quota_type: str,
        limit: int,
        current: int,
        tenant_id: str,
        reset_at: Optional[datetime] = None
    ):
        message = f"Quota exceeded: {quota_type} limit is {limit}, current usage is {current}"
        super().__init__(message)
        self.quota_type = quota_type
        self.limit = limit
        self.current = current
        self.tenant_id = tenant_id
        self.reset_at = reset_at
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert error to dictionary for API response"""
        result = {
            'code': 'QUOTA_EXCEEDED',
            'message': self.message,
            'details': {
                'quota_type': self.quota_type,
                'limit': self.limit,
                'current': self.current,
            }
        }
        if self.reset_at:
            result['details']['reset_at'] = self.reset_at.isoformat()
        return result


class TenantTier(Enum):
    """Tenant service tiers"""
    FREE = 'free'
    BASIC = 'basic'
    PREMIUM = 'premium'
    ENTERPRISE = 'enterprise'


@dataclass
class QuotaCheckResult:
    """Result of a quota check"""
    allowed: bool
    quota_type: str
    limit: int
    current: int
    remaining: int
    reset_at: Optional[datetime] = None
    reason: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary"""
        result = {
            'allowed': self.allowed,
            'quota_type': self.quota_type,
            'limit': self.limit,
            'current': self.current,
            'remaining': self.remaining,
        }
        if self.reset_at:
            result['reset_at'] = self.reset_at.isoformat()
        if self.reason:
            result['reason'] = self.reason
        return result


@dataclass
class TenantQuota:
    """Quota configuration for a tenant tier"""
    max_concurrent_tasks: int
    daily_upload_limit: int
    max_video_duration: int  # in seconds, -1 for unlimited
    max_storage_gb: int  # -1 for unlimited
    
    def is_unlimited(self, quota_type: str) -> bool:
        """Check if a quota type is unlimited"""
        value = getattr(self, quota_type, None)
        return value == -1


@dataclass
class Tenant:
    """Tenant information"""
    tenant_id: str
    name: str
    tier: str
    status: str = 'active'
    webhook_url: Optional[str] = None
    webhook_secret: Optional[str] = None
    settings: Dict[str, Any] = field(default_factory=dict)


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


class TenantRepository(Protocol):
    """Protocol for tenant repository"""
    
    def get(self, tenant_id: str) -> Optional[Tenant]:
        """Get tenant by ID"""
        ...


class UsageRepository(Protocol):
    """Protocol for usage repository"""
    
    def get_daily_usage(self, tenant_id: str, date: Optional[str] = None) -> TenantUsage:
        """Get daily usage for tenant"""
        ...


class TaskRepository(Protocol):
    """Protocol for task repository"""
    
    def count_active_tasks(self, tenant_id: str) -> int:
        """Count active (processing) tasks for tenant"""
        ...


class QuotaService:
    """
    Quota Service
    
    Manages tenant quotas and usage limits for the multi-tenant task queue system.
    
    Features:
    - Tier-based quota configuration (free, basic, premium, enterprise)
    - Upload quota checking (daily limits)
    - Concurrent task quota checking
    - Video duration quota checking
    - Unlimited quotas for enterprise tier
    
    Quota Configuration:
    - free: 1 concurrent, 5 daily uploads, 10 min max video
    - basic: 3 concurrent, 20 daily uploads, 30 min max video
    - premium: 10 concurrent, 100 daily uploads, 2 hour max video
    - enterprise: 50 concurrent, unlimited uploads, unlimited duration
    """
    
    # Quota configuration by tier
    # Requirements 2.2-2.9: Define quota limits for each tier
    TIER_QUOTAS: Dict[TenantTier, TenantQuota] = {
        TenantTier.FREE: TenantQuota(
            max_concurrent_tasks=1,
            daily_upload_limit=5,
            max_video_duration=600,  # 10 minutes
            max_storage_gb=5,
        ),
        TenantTier.BASIC: TenantQuota(
            max_concurrent_tasks=3,
            daily_upload_limit=20,
            max_video_duration=1800,  # 30 minutes
            max_storage_gb=50,
        ),
        TenantTier.PREMIUM: TenantQuota(
            max_concurrent_tasks=10,
            daily_upload_limit=100,
            max_video_duration=7200,  # 2 hours
            max_storage_gb=500,
        ),
        TenantTier.ENTERPRISE: TenantQuota(
            max_concurrent_tasks=50,
            daily_upload_limit=-1,  # Unlimited
            max_video_duration=-1,  # Unlimited
            max_storage_gb=-1,  # Unlimited
        ),
    }
    
    def __init__(
        self,
        tenant_repository: TenantRepository = None,
        usage_repository: UsageRepository = None,
        task_repository: TaskRepository = None
    ):
        """
        Initialize QuotaService
        
        Args:
            tenant_repository: Repository for tenant data
            usage_repository: Repository for usage data
            task_repository: Repository for task data
        """
        self.tenant_repository = tenant_repository
        self.usage_repository = usage_repository
        self.task_repository = task_repository
        
        logger.info("QuotaService initialized")
    
    def get_quota_for_tier(self, tier: TenantTier) -> TenantQuota:
        """
        Get quota configuration for a tier
        
        Args:
            tier: Tenant tier
            
        Returns:
            TenantQuota configuration
        """
        return self.TIER_QUOTAS.get(tier, self.TIER_QUOTAS[TenantTier.FREE])
    
    def _parse_tier(self, tier_str: str) -> TenantTier:
        """
        Parse tier string to TenantTier enum
        
        Args:
            tier_str: Tier string
            
        Returns:
            TenantTier enum value
        """
        try:
            return TenantTier(tier_str.lower())
        except ValueError:
            logger.warning(f"Unknown tier '{tier_str}', defaulting to FREE")
            return TenantTier.FREE
    
    def _get_daily_reset_time(self) -> datetime:
        """Get the next daily reset time (midnight UTC)"""
        now = datetime.now(timezone.utc)
        tomorrow = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if tomorrow <= now:
            tomorrow = tomorrow + timedelta(days=1)
        return tomorrow
    
    def check_upload_quota(
        self,
        tenant_id: str,
        tenant: Optional[Tenant] = None
    ) -> QuotaCheckResult:
        """
        Check if tenant can upload more videos today
        
        Validates against the daily upload limit for the tenant's tier.
        Enterprise tier has unlimited uploads.
        
        Args:
            tenant_id: Tenant ID
            tenant: Optional pre-fetched tenant object
            
        Returns:
            QuotaCheckResult indicating if upload is allowed
            
        Raises:
            QuotaExceededError: If daily upload limit is exceeded
        """
        # Get tenant info
        if tenant is None:
            if self.tenant_repository is None:
                raise ValueError("tenant_repository is required when tenant is not provided")
            tenant = self.tenant_repository.get(tenant_id)
            if tenant is None:
                raise ValueError(f"Tenant not found: {tenant_id}")
        
        tier = self._parse_tier(tenant.tier)
        quota = self.get_quota_for_tier(tier)
        
        # Enterprise tier has unlimited uploads
        if quota.daily_upload_limit == -1:
            logger.debug(
                "Upload quota check: unlimited",
                extra={"tenant_id": tenant_id, "tier": tier.value}
            )
            return QuotaCheckResult(
                allowed=True,
                quota_type='daily_upload_limit',
                limit=-1,
                current=0,
                remaining=-1,
                reason='unlimited'
            )
        
        # Get current usage
        if self.usage_repository is None:
            raise ValueError("usage_repository is required for quota checking")
        
        usage = self.usage_repository.get_daily_usage(tenant_id)
        current = usage.videos_uploaded
        remaining = max(0, quota.daily_upload_limit - current)
        reset_at = self._get_daily_reset_time()
        
        if current >= quota.daily_upload_limit:
            logger.warning(
                "Upload quota exceeded",
                extra={
                    "tenant_id": tenant_id,
                    "tier": tier.value,
                    "limit": quota.daily_upload_limit,
                    "current": current
                }
            )
            raise QuotaExceededError(
                quota_type='daily_upload_limit',
                limit=quota.daily_upload_limit,
                current=current,
                tenant_id=tenant_id,
                reset_at=reset_at
            )
        
        logger.debug(
            "Upload quota check passed",
            extra={
                "tenant_id": tenant_id,
                "tier": tier.value,
                "limit": quota.daily_upload_limit,
                "current": current,
                "remaining": remaining
            }
        )
        
        return QuotaCheckResult(
            allowed=True,
            quota_type='daily_upload_limit',
            limit=quota.daily_upload_limit,
            current=current,
            remaining=remaining,
            reset_at=reset_at
        )
    
    def check_concurrent_quota(
        self,
        tenant_id: str,
        tenant: Optional[Tenant] = None
    ) -> QuotaCheckResult:
        """
        Check if tenant can start more concurrent tasks
        
        Validates against the maximum concurrent tasks limit for the tenant's tier.
        
        Args:
            tenant_id: Tenant ID
            tenant: Optional pre-fetched tenant object
            
        Returns:
            QuotaCheckResult indicating if new task can be started
            
        Note:
            This method does NOT raise an exception when quota is exceeded.
            Instead, it returns a QuotaCheckResult with allowed=False.
            This allows the queue consumer to skip the task and try later.
        """
        # Get tenant info
        if tenant is None:
            if self.tenant_repository is None:
                raise ValueError("tenant_repository is required when tenant is not provided")
            tenant = self.tenant_repository.get(tenant_id)
            if tenant is None:
                raise ValueError(f"Tenant not found: {tenant_id}")
        
        tier = self._parse_tier(tenant.tier)
        quota = self.get_quota_for_tier(tier)
        
        # Get current active task count
        if self.task_repository is None:
            raise ValueError("task_repository is required for concurrent quota checking")
        
        active_tasks = self.task_repository.count_active_tasks(tenant_id)
        remaining = max(0, quota.max_concurrent_tasks - active_tasks)
        
        if active_tasks >= quota.max_concurrent_tasks:
            logger.info(
                "Concurrent quota reached",
                extra={
                    "tenant_id": tenant_id,
                    "tier": tier.value,
                    "limit": quota.max_concurrent_tasks,
                    "active": active_tasks
                }
            )
            return QuotaCheckResult(
                allowed=False,
                quota_type='max_concurrent_tasks',
                limit=quota.max_concurrent_tasks,
                current=active_tasks,
                remaining=0,
                reason='concurrent_limit'
            )
        
        logger.debug(
            "Concurrent quota check passed",
            extra={
                "tenant_id": tenant_id,
                "tier": tier.value,
                "limit": quota.max_concurrent_tasks,
                "active": active_tasks,
                "remaining": remaining
            }
        )
        
        return QuotaCheckResult(
            allowed=True,
            quota_type='max_concurrent_tasks',
            limit=quota.max_concurrent_tasks,
            current=active_tasks,
            remaining=remaining
        )
    
    def check_video_duration_quota(
        self,
        tenant_id: str,
        duration_seconds: int,
        tenant: Optional[Tenant] = None
    ) -> QuotaCheckResult:
        """
        Check if video duration is within tenant's quota
        
        Validates against the maximum video duration limit for the tenant's tier.
        Enterprise tier has unlimited video duration.
        
        Args:
            tenant_id: Tenant ID
            duration_seconds: Video duration in seconds
            tenant: Optional pre-fetched tenant object
            
        Returns:
            QuotaCheckResult indicating if video duration is allowed
            
        Raises:
            QuotaExceededError: If video duration exceeds limit
        """
        # Get tenant info
        if tenant is None:
            if self.tenant_repository is None:
                raise ValueError("tenant_repository is required when tenant is not provided")
            tenant = self.tenant_repository.get(tenant_id)
            if tenant is None:
                raise ValueError(f"Tenant not found: {tenant_id}")
        
        tier = self._parse_tier(tenant.tier)
        quota = self.get_quota_for_tier(tier)
        
        # Enterprise tier has unlimited duration
        if quota.max_video_duration == -1:
            logger.debug(
                "Video duration quota check: unlimited",
                extra={
                    "tenant_id": tenant_id,
                    "tier": tier.value,
                    "duration": duration_seconds
                }
            )
            return QuotaCheckResult(
                allowed=True,
                quota_type='max_video_duration',
                limit=-1,
                current=duration_seconds,
                remaining=-1,
                reason='unlimited'
            )
        
        if duration_seconds > quota.max_video_duration:
            logger.warning(
                "Video duration quota exceeded",
                extra={
                    "tenant_id": tenant_id,
                    "tier": tier.value,
                    "limit": quota.max_video_duration,
                    "duration": duration_seconds
                }
            )
            raise QuotaExceededError(
                quota_type='max_video_duration',
                limit=quota.max_video_duration,
                current=duration_seconds,
                tenant_id=tenant_id
            )
        
        remaining = quota.max_video_duration - duration_seconds
        
        logger.debug(
            "Video duration quota check passed",
            extra={
                "tenant_id": tenant_id,
                "tier": tier.value,
                "limit": quota.max_video_duration,
                "duration": duration_seconds,
                "remaining": remaining
            }
        )
        
        return QuotaCheckResult(
            allowed=True,
            quota_type='max_video_duration',
            limit=quota.max_video_duration,
            current=duration_seconds,
            remaining=remaining
        )
    
    def get_tier_quotas(self, tier: TenantTier) -> Dict[str, Any]:
        """
        Get all quota limits for a tier
        
        Args:
            tier: Tenant tier
            
        Returns:
            Dictionary of quota limits
        """
        quota = self.get_quota_for_tier(tier)
        return {
            'max_concurrent_tasks': quota.max_concurrent_tasks,
            'daily_upload_limit': quota.daily_upload_limit if quota.daily_upload_limit != -1 else 'unlimited',
            'max_video_duration': quota.max_video_duration if quota.max_video_duration != -1 else 'unlimited',
            'max_storage_gb': quota.max_storage_gb if quota.max_storage_gb != -1 else 'unlimited',
        }
    
    def get_quota_status(
        self,
        tenant_id: str,
        tenant: Optional[Tenant] = None
    ) -> Dict[str, Any]:
        """
        Get complete quota status for a tenant
        
        Returns current usage and limits for all quota types.
        
        Args:
            tenant_id: Tenant ID
            tenant: Optional pre-fetched tenant object
            
        Returns:
            Dictionary with quota status for all types
        """
        # Get tenant info
        if tenant is None:
            if self.tenant_repository is None:
                raise ValueError("tenant_repository is required when tenant is not provided")
            tenant = self.tenant_repository.get(tenant_id)
            if tenant is None:
                raise ValueError(f"Tenant not found: {tenant_id}")
        
        tier = self._parse_tier(tenant.tier)
        quota = self.get_quota_for_tier(tier)
        
        # Get usage data
        usage = None
        if self.usage_repository:
            usage = self.usage_repository.get_daily_usage(tenant_id)
        
        active_tasks = 0
        if self.task_repository:
            active_tasks = self.task_repository.count_active_tasks(tenant_id)
        
        return {
            'tenant_id': tenant_id,
            'tier': tier.value,
            'quotas': {
                'daily_upload_limit': {
                    'limit': quota.daily_upload_limit if quota.daily_upload_limit != -1 else 'unlimited',
                    'current': usage.videos_uploaded if usage else 0,
                    'remaining': (
                        'unlimited' if quota.daily_upload_limit == -1
                        else max(0, quota.daily_upload_limit - (usage.videos_uploaded if usage else 0))
                    ),
                    'reset_at': self._get_daily_reset_time().isoformat(),
                },
                'max_concurrent_tasks': {
                    'limit': quota.max_concurrent_tasks,
                    'current': active_tasks,
                    'remaining': max(0, quota.max_concurrent_tasks - active_tasks),
                },
                'max_video_duration': {
                    'limit': quota.max_video_duration if quota.max_video_duration != -1 else 'unlimited',
                    'unit': 'seconds',
                },
                'max_storage_gb': {
                    'limit': quota.max_storage_gb if quota.max_storage_gb != -1 else 'unlimited',
                    'current_bytes': usage.storage_bytes if usage else 0,
                },
            }
        }
