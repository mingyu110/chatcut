"""
Authorization Service

This module provides authorization services for the multi-tenant task queue system.
It implements resource-level authorization (based on tenant_id) and operation-level
authorization (based on user role).

Requirements Implemented:
- Requirement 9: API 认证与授权
- Task 2.1.3: 实现授权检查

Usage:
    auth_service = AuthorizationService()
    
    # Check resource access
    auth_service.authorize_resource_access(auth_context, resource_tenant_id='tenant_abc')
    
    # Check operation permission
    auth_service.authorize_operation(auth_context, operation='render')
    
    # Check resource ownership
    auth_service.authorize_resource_owner(auth_context, resource_user_id='user_123')
"""

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Any, Set
from enum import Enum

from .cognito_auth_service import (
    AuthContext,
    TenantContext,
    TenantTier,
    UserRole,
    ForbiddenError,
)


logger = logging.getLogger(__name__)


class Operation(Enum):
    """Supported operations for authorization"""
    # Video operations
    UPLOAD_VIDEO = 'upload_video'
    VIEW_VIDEO = 'view_video'
    DELETE_VIDEO = 'delete_video'
    
    # Query operations
    QUERY_VIDEOS = 'query_videos'
    QUERY_SCENES = 'query_scenes'
    
    # Render operations
    CREATE_RENDER = 'create_render'
    VIEW_RENDER = 'view_render'
    CANCEL_RENDER = 'cancel_render'
    
    # Task operations
    VIEW_TASKS = 'view_tasks'
    CANCEL_TASK = 'cancel_task'
    RETRY_TASK = 'retry_task'
    
    # Tenant management
    VIEW_TENANT = 'view_tenant'
    UPDATE_TENANT = 'update_tenant'
    VIEW_USAGE = 'view_usage'
    
    # User management
    MANAGE_USERS = 'manage_users'
    MANAGE_API_KEYS = 'manage_api_keys'
    
    # Webhook operations
    CONFIGURE_WEBHOOK = 'configure_webhook'
    
    # Admin operations
    ADMIN_ACCESS = 'admin_access'


class ResourceType(Enum):
    """Types of resources that can be authorized"""
    VIDEO = 'video'
    SCENE = 'scene'
    RENDER_JOB = 'render_job'
    TASK = 'task'
    TENANT = 'tenant'
    USER = 'user'
    API_KEY = 'api_key'


@dataclass
class Resource:
    """Represents a resource for authorization"""
    resource_type: ResourceType
    resource_id: str
    tenant_id: str
    owner_user_id: Optional[str] = None
    
    def __str__(self) -> str:
        return f"{self.resource_type.value}:{self.resource_id}"


class AuthorizationError(Exception):
    """Base authorization error"""
    
    def __init__(self, message: str, status_code: int = 403):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class TenantAccessDeniedError(AuthorizationError):
    """Raised when cross-tenant access is attempted"""
    
    def __init__(
        self,
        user_tenant_id: str,
        resource_tenant_id: str,
        resource: Optional[Resource] = None
    ):
        resource_str = f" for {resource}" if resource else ""
        message = f"Access denied: tenant '{user_tenant_id}' cannot access resources of tenant '{resource_tenant_id}'{resource_str}"
        super().__init__(message)
        self.user_tenant_id = user_tenant_id
        self.resource_tenant_id = resource_tenant_id
        self.resource = resource


class OperationNotPermittedError(AuthorizationError):
    """Raised when user lacks permission for an operation"""
    
    def __init__(
        self,
        operation: Operation,
        user_role: UserRole,
        user_tier: TenantTier
    ):
        message = f"Operation '{operation.value}' not permitted for role '{user_role.value}' at tier '{user_tier.value}'"
        super().__init__(message)
        self.operation = operation
        self.user_role = user_role
        self.user_tier = user_tier


class ResourceOwnershipError(AuthorizationError):
    """Raised when user is not the owner of a resource"""
    
    def __init__(
        self,
        user_id: str,
        resource: Resource
    ):
        message = f"User '{user_id}' is not the owner of {resource}"
        super().__init__(message)
        self.user_id = user_id
        self.resource = resource




class AuthorizationService:
    """
    Authorization Service
    
    Provides resource-level and operation-level authorization for the
    multi-tenant task queue system.
    
    Features:
    - Tenant isolation: Users can only access resources within their tenant
    - Role-based access control: Operations are restricted based on user role
    - Tier-based permissions: Available operations depend on tenant tier
    - Resource ownership: Some operations require resource ownership
    
    Usage:
        auth_service = AuthorizationService()
        
        # Authorize resource access
        auth_service.authorize_resource_access(
            auth_context,
            resource_tenant_id='tenant_abc'
        )
        
        # Authorize operation
        auth_service.authorize_operation(
            auth_context,
            operation=Operation.CREATE_RENDER
        )
    """
    
    # Operations allowed for each tier
    TIER_OPERATIONS: Dict[TenantTier, Set[Operation]] = {
        TenantTier.FREE: {
            Operation.UPLOAD_VIDEO,
            Operation.VIEW_VIDEO,
            Operation.DELETE_VIDEO,
            Operation.QUERY_VIDEOS,
            Operation.QUERY_SCENES,
            Operation.VIEW_TASKS,
            Operation.VIEW_TENANT,
            Operation.VIEW_USAGE,
        },
        TenantTier.BASIC: {
            Operation.UPLOAD_VIDEO,
            Operation.VIEW_VIDEO,
            Operation.DELETE_VIDEO,
            Operation.QUERY_VIDEOS,
            Operation.QUERY_SCENES,
            Operation.CREATE_RENDER,
            Operation.VIEW_RENDER,
            Operation.CANCEL_RENDER,
            Operation.VIEW_TASKS,
            Operation.CANCEL_TASK,
            Operation.VIEW_TENANT,
            Operation.VIEW_USAGE,
        },
        TenantTier.PREMIUM: {
            Operation.UPLOAD_VIDEO,
            Operation.VIEW_VIDEO,
            Operation.DELETE_VIDEO,
            Operation.QUERY_VIDEOS,
            Operation.QUERY_SCENES,
            Operation.CREATE_RENDER,
            Operation.VIEW_RENDER,
            Operation.CANCEL_RENDER,
            Operation.VIEW_TASKS,
            Operation.CANCEL_TASK,
            Operation.RETRY_TASK,
            Operation.VIEW_TENANT,
            Operation.UPDATE_TENANT,
            Operation.VIEW_USAGE,
            Operation.CONFIGURE_WEBHOOK,
        },
        TenantTier.ENTERPRISE: {
            Operation.UPLOAD_VIDEO,
            Operation.VIEW_VIDEO,
            Operation.DELETE_VIDEO,
            Operation.QUERY_VIDEOS,
            Operation.QUERY_SCENES,
            Operation.CREATE_RENDER,
            Operation.VIEW_RENDER,
            Operation.CANCEL_RENDER,
            Operation.VIEW_TASKS,
            Operation.CANCEL_TASK,
            Operation.RETRY_TASK,
            Operation.VIEW_TENANT,
            Operation.UPDATE_TENANT,
            Operation.VIEW_USAGE,
            Operation.MANAGE_USERS,
            Operation.MANAGE_API_KEYS,
            Operation.CONFIGURE_WEBHOOK,
            Operation.ADMIN_ACCESS,
        },
    }
    
    # Operations that require admin role
    ADMIN_ONLY_OPERATIONS: Set[Operation] = {
        Operation.MANAGE_USERS,
        Operation.MANAGE_API_KEYS,
        Operation.ADMIN_ACCESS,
    }
    
    # Operations that require resource ownership (for non-admin users)
    OWNER_REQUIRED_OPERATIONS: Set[Operation] = {
        Operation.DELETE_VIDEO,
        Operation.CANCEL_RENDER,
        Operation.CANCEL_TASK,
    }
    
    def __init__(self):
        """Initialize the authorization service"""
        logger.info("AuthorizationService initialized")
    
    def authorize_resource_access(
        self,
        auth_context: AuthContext,
        resource_tenant_id: str,
        resource: Optional[Resource] = None
    ) -> bool:
        """
        Authorize access to a resource based on tenant isolation
        
        This is the primary method for enforcing tenant isolation.
        Users can only access resources that belong to their tenant.
        
        Args:
            auth_context: Authentication context with user/tenant info
            resource_tenant_id: Tenant ID of the resource being accessed
            resource: Optional resource details for logging
            
        Returns:
            True if access is authorized
            
        Raises:
            TenantAccessDeniedError: If cross-tenant access is attempted
        """
        user_tenant_id = auth_context.tenant_id
        
        # Check tenant isolation
        if user_tenant_id != resource_tenant_id:
            logger.warning(
                "Cross-tenant access denied",
                extra={
                    "user_id": auth_context.user_id,
                    "user_tenant_id": user_tenant_id,
                    "resource_tenant_id": resource_tenant_id,
                    "resource": str(resource) if resource else None
                }
            )
            raise TenantAccessDeniedError(
                user_tenant_id=user_tenant_id,
                resource_tenant_id=resource_tenant_id,
                resource=resource
            )
        
        logger.debug(
            "Resource access authorized",
            extra={
                "user_id": auth_context.user_id,
                "tenant_id": user_tenant_id,
                "resource": str(resource) if resource else None
            }
        )
        
        return True
    
    def authorize_operation(
        self,
        auth_context: AuthContext,
        operation: Operation
    ) -> bool:
        """
        Authorize an operation based on user role and tenant tier
        
        This method checks if the user's role and tenant tier allow
        the requested operation.
        
        Args:
            auth_context: Authentication context with user/tenant info
            operation: The operation being requested
            
        Returns:
            True if operation is authorized
            
        Raises:
            OperationNotPermittedError: If operation is not allowed
        """
        user_role = auth_context.tenant_context.user_role
        user_tier = auth_context.tier
        
        # Admin users can perform any operation within their tier
        if user_role == UserRole.ADMIN:
            # Check if operation is available for the tier
            if operation in self.TIER_OPERATIONS.get(user_tier, set()):
                logger.debug(
                    "Operation authorized for admin",
                    extra={
                        "user_id": auth_context.user_id,
                        "operation": operation.value,
                        "tier": user_tier.value
                    }
                )
                return True
        
        # Check admin-only operations
        if operation in self.ADMIN_ONLY_OPERATIONS:
            if user_role != UserRole.ADMIN:
                logger.warning(
                    "Admin-only operation denied",
                    extra={
                        "user_id": auth_context.user_id,
                        "operation": operation.value,
                        "user_role": user_role.value
                    }
                )
                raise OperationNotPermittedError(
                    operation=operation,
                    user_role=user_role,
                    user_tier=user_tier
                )
        
        # Check tier-based permissions
        allowed_operations = self.TIER_OPERATIONS.get(user_tier, set())
        if operation not in allowed_operations:
            logger.warning(
                "Operation not permitted for tier",
                extra={
                    "user_id": auth_context.user_id,
                    "operation": operation.value,
                    "tier": user_tier.value
                }
            )
            raise OperationNotPermittedError(
                operation=operation,
                user_role=user_role,
                user_tier=user_tier
            )
        
        logger.debug(
            "Operation authorized",
            extra={
                "user_id": auth_context.user_id,
                "operation": operation.value,
                "tier": user_tier.value,
                "role": user_role.value
            }
        )
        
        return True
    
    def authorize_resource_owner(
        self,
        auth_context: AuthContext,
        resource: Resource,
        operation: Optional[Operation] = None
    ) -> bool:
        """
        Authorize access based on resource ownership
        
        Some operations require the user to be the owner of the resource.
        Admin users bypass this check.
        
        Args:
            auth_context: Authentication context with user/tenant info
            resource: The resource being accessed
            operation: Optional operation for context
            
        Returns:
            True if access is authorized
            
        Raises:
            TenantAccessDeniedError: If tenant doesn't match
            ResourceOwnershipError: If user is not the owner
        """
        # First check tenant isolation
        self.authorize_resource_access(
            auth_context,
            resource_tenant_id=resource.tenant_id,
            resource=resource
        )
        
        # Admin users bypass ownership check
        if auth_context.tenant_context.user_role == UserRole.ADMIN:
            logger.debug(
                "Admin bypassing ownership check",
                extra={
                    "user_id": auth_context.user_id,
                    "resource": str(resource)
                }
            )
            return True
        
        # Check if operation requires ownership
        if operation and operation in self.OWNER_REQUIRED_OPERATIONS:
            if resource.owner_user_id and resource.owner_user_id != auth_context.user_id:
                logger.warning(
                    "Resource ownership check failed",
                    extra={
                        "user_id": auth_context.user_id,
                        "resource_owner": resource.owner_user_id,
                        "resource": str(resource),
                        "operation": operation.value if operation else None
                    }
                )
                raise ResourceOwnershipError(
                    user_id=auth_context.user_id,
                    resource=resource
                )
        
        return True
    
    def authorize(
        self,
        auth_context: AuthContext,
        operation: Operation,
        resource_tenant_id: Optional[str] = None,
        resource: Optional[Resource] = None
    ) -> bool:
        """
        Comprehensive authorization check
        
        Performs all authorization checks in one call:
        1. Tenant isolation (if resource_tenant_id provided)
        2. Operation permission (based on role and tier)
        3. Resource ownership (if resource provided and operation requires it)
        
        Args:
            auth_context: Authentication context
            operation: The operation being requested
            resource_tenant_id: Optional tenant ID of the resource
            resource: Optional resource for ownership check
            
        Returns:
            True if all checks pass
            
        Raises:
            TenantAccessDeniedError: Cross-tenant access
            OperationNotPermittedError: Operation not allowed
            ResourceOwnershipError: Not the resource owner
        """
        # Check tenant isolation
        if resource_tenant_id:
            self.authorize_resource_access(
                auth_context,
                resource_tenant_id=resource_tenant_id,
                resource=resource
            )
        elif resource:
            self.authorize_resource_access(
                auth_context,
                resource_tenant_id=resource.tenant_id,
                resource=resource
            )
        
        # Check operation permission
        self.authorize_operation(auth_context, operation)
        
        # Check resource ownership if needed
        if resource and operation in self.OWNER_REQUIRED_OPERATIONS:
            self.authorize_resource_owner(
                auth_context,
                resource=resource,
                operation=operation
            )
        
        return True
    
    def can_perform_operation(
        self,
        auth_context: AuthContext,
        operation: Operation
    ) -> bool:
        """
        Check if user can perform an operation (non-throwing)
        
        Unlike authorize_operation, this method returns False instead
        of raising an exception when the operation is not permitted.
        
        Args:
            auth_context: Authentication context
            operation: The operation to check
            
        Returns:
            True if operation is permitted, False otherwise
        """
        try:
            return self.authorize_operation(auth_context, operation)
        except OperationNotPermittedError:
            return False
    
    def get_allowed_operations(
        self,
        auth_context: AuthContext
    ) -> Set[Operation]:
        """
        Get all operations allowed for the user
        
        Returns the set of operations the user can perform based on
        their role and tenant tier.
        
        Args:
            auth_context: Authentication context
            
        Returns:
            Set of allowed operations
        """
        user_tier = auth_context.tier
        user_role = auth_context.tenant_context.user_role
        
        # Get tier-based operations
        allowed = set(self.TIER_OPERATIONS.get(user_tier, set()))
        
        # Remove admin-only operations for non-admin users
        if user_role != UserRole.ADMIN:
            allowed -= self.ADMIN_ONLY_OPERATIONS
        
        return allowed
    
    def is_admin(self, auth_context: AuthContext) -> bool:
        """
        Check if user has admin role
        
        Args:
            auth_context: Authentication context
            
        Returns:
            True if user is admin
        """
        return auth_context.tenant_context.user_role == UserRole.ADMIN
