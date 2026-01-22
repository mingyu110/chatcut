"""
Middleware Package

This package contains middleware components for request processing,
including authentication, authorization, and request context management.
"""

from .auth_middleware import (
    AuthMiddleware,
    AuthMiddlewareError,
    MissingAuthorizationError,
    InvalidAuthorizationFormatError,
    TokenValidationError,
    TokenExpiredMiddlewareError,
    PermissionDeniedError,
    ResourceAccessDeniedError,
    AuthenticatedRequest,
    require_auth,
    require_permission,
    get_auth_context,
    set_auth_context,
    clear_auth_context,
    extract_tenant_filter,
    inject_tenant_data,
    # Re-export authorization types for convenience
    Operation,
    ResourceType,
    Resource,
)

__all__ = [
    'AuthMiddleware',
    'AuthMiddlewareError',
    'MissingAuthorizationError',
    'InvalidAuthorizationFormatError',
    'TokenValidationError',
    'TokenExpiredMiddlewareError',
    'PermissionDeniedError',
    'ResourceAccessDeniedError',
    'AuthenticatedRequest',
    'require_auth',
    'require_permission',
    'get_auth_context',
    'set_auth_context',
    'clear_auth_context',
    'extract_tenant_filter',
    'inject_tenant_data',
    # Authorization types
    'Operation',
    'ResourceType',
    'Resource',
]
