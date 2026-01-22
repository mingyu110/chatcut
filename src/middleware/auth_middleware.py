"""
Authentication Middleware

This module provides authentication middleware for API requests.
It extracts JWT tokens from Authorization headers, verifies them
using CognitoAuthService, and injects AuthContext into requests.

Requirements Implemented:
- Requirement 9: API 认证与授权
- Task 2.1.2: 实现认证中间件

Usage:
    # Initialize middleware
    auth_middleware = AuthMiddleware(
        user_pool_id='us-east-1_xxxxx',
        client_id='xxxxxxxxxx'
    )
    
    # Use in Lambda handler
    def lambda_handler(event, context):
        try:
            auth_context = auth_middleware.authenticate(event)
            # Process request with auth_context
        except AuthMiddlewareError as e:
            return build_error_response(e.status_code, str(e))
"""

import logging
import os
from dataclasses import dataclass
from typing import Dict, Any, Optional, Callable, TypeVar, List
from functools import wraps

from ..services.cognito_auth_service import (
    CognitoAuthService,
    AuthContext,
    AuthError,
    TokenExpiredError,
    InvalidTokenError,
    UnauthorizedError,
    ForbiddenError,
)
from ..services.authorization_service import (
    AuthorizationService,
    AuthorizationError,
    TenantAccessDeniedError,
    OperationNotPermittedError,
    ResourceOwnershipError,
    Operation,
    ResourceType,
    Resource,
)


logger = logging.getLogger(__name__)


# Type variable for decorated functions
F = TypeVar('F', bound=Callable[..., Any])


class AuthMiddlewareError(Exception):
    """Base exception for authentication middleware errors"""
    
    def __init__(self, message: str, status_code: int = 401):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class MissingAuthorizationError(AuthMiddlewareError):
    """Raised when Authorization header is missing"""
    
    def __init__(self, message: str = "Authorization header is required"):
        super().__init__(message, status_code=401)


class InvalidAuthorizationFormatError(AuthMiddlewareError):
    """Raised when Authorization header format is invalid"""
    
    def __init__(self, message: str = "Invalid Authorization header format. Expected: Bearer <token>"):
        super().__init__(message, status_code=401)


class TokenValidationError(AuthMiddlewareError):
    """Raised when token validation fails"""
    
    def __init__(self, message: str = "Token validation failed"):
        super().__init__(message, status_code=401)


class TokenExpiredMiddlewareError(AuthMiddlewareError):
    """Raised when token has expired"""
    
    def __init__(self, message: str = "Token has expired"):
        super().__init__(message, status_code=401)


class PermissionDeniedError(AuthMiddlewareError):
    """Raised when user lacks required permission"""
    
    def __init__(self, permission: str):
        super().__init__(
            f"Permission denied: '{permission}' permission required",
            status_code=403
        )
        self.permission = permission


class ResourceAccessDeniedError(AuthMiddlewareError):
    """Raised when user cannot access a resource"""
    
    def __init__(self, message: str = "Access denied to this resource"):
        super().__init__(message, status_code=403)


# Global context storage for request-scoped auth context
_request_auth_context: Dict[str, AuthContext] = {}


def get_auth_context(request_id: str = None) -> Optional[AuthContext]:
    """
    Get the authentication context for the current request
    
    Args:
        request_id: Optional request ID. If not provided, returns the
                   most recently set context (for single-threaded use)
    
    Returns:
        AuthContext if available, None otherwise
    """
    if request_id:
        return _request_auth_context.get(request_id)
    
    # Return the last set context for simple use cases
    if _request_auth_context:
        return list(_request_auth_context.values())[-1]
    
    return None


def set_auth_context(request_id: str, auth_context: AuthContext) -> None:
    """
    Set the authentication context for a request
    
    Args:
        request_id: Unique request identifier
        auth_context: Authentication context to store
    """
    _request_auth_context[request_id] = auth_context


def clear_auth_context(request_id: str) -> None:
    """
    Clear the authentication context for a request
    
    Args:
        request_id: Unique request identifier
    """
    _request_auth_context.pop(request_id, None)




@dataclass
class AuthenticatedRequest:
    """
    Wrapper for authenticated request data
    
    Contains the original event data plus the authentication context.
    """
    event: Dict[str, Any]
    auth_context: AuthContext
    request_id: str
    
    @property
    def tenant_id(self) -> str:
        """Get tenant ID from auth context"""
        return self.auth_context.tenant_id
    
    @property
    def user_id(self) -> str:
        """Get user ID from auth context"""
        return self.auth_context.user_id
    
    @property
    def body(self) -> Dict[str, Any]:
        """Get parsed request body"""
        import json
        body = self.event.get('body', '{}')
        if isinstance(body, str):
            try:
                return json.loads(body)
            except json.JSONDecodeError:
                return {}
        return body or {}
    
    @property
    def path_parameters(self) -> Dict[str, str]:
        """Get path parameters"""
        return self.event.get('pathParameters', {}) or {}
    
    @property
    def query_parameters(self) -> Dict[str, str]:
        """Get query string parameters"""
        return self.event.get('queryStringParameters', {}) or {}
    
    @property
    def headers(self) -> Dict[str, str]:
        """Get request headers"""
        return self.event.get('headers', {}) or {}


class AuthMiddleware:
    """
    Authentication Middleware
    
    Handles JWT token extraction from Authorization headers,
    token verification via CognitoAuthService, and AuthContext
    injection into requests.
    
    Usage:
        middleware = AuthMiddleware(
            user_pool_id='us-east-1_xxxxx',
            client_id='xxxxxxxxxx'
        )
        
        # In Lambda handler
        auth_context = middleware.authenticate(event)
    """
    
    # Supported authorization schemes
    BEARER_SCHEME = 'Bearer'
    
    def __init__(
        self,
        user_pool_id: str = None,
        client_id: str = None,
        region: str = None,
        auth_service: CognitoAuthService = None,
        authorization_service: AuthorizationService = None
    ):
        """
        Initialize the authentication middleware
        
        Args:
            user_pool_id: Cognito User Pool ID (uses env var if not provided)
            client_id: Cognito App Client ID (uses env var if not provided)
            region: AWS region (uses env var if not provided)
            auth_service: Optional CognitoAuthService instance for testing
            authorization_service: Optional AuthorizationService instance for testing
        """
        self.user_pool_id = user_pool_id or os.environ.get('COGNITO_USER_POOL_ID', '')
        self.client_id = client_id or os.environ.get('COGNITO_CLIENT_ID', '')
        self.region = region or os.environ.get('AWS_REGION', 'us-east-1')
        
        # Initialize or use provided auth service
        if auth_service:
            self.auth_service = auth_service
        else:
            self.auth_service = CognitoAuthService(
                user_pool_id=self.user_pool_id,
                client_id=self.client_id,
                region=self.region
            )
        
        # Initialize or use provided authorization service
        self.authorization_service = authorization_service or AuthorizationService()
        
        logger.info(
            "AuthMiddleware initialized",
            extra={
                "user_pool_id": self.user_pool_id,
                "client_id": self.client_id[:8] + '...' if self.client_id else 'not set',
                "region": self.region
            }
        )
    
    def authenticate(self, event: Dict[str, Any]) -> AuthContext:
        """
        Authenticate a request and return the auth context
        
        Extracts the JWT token from the Authorization header,
        verifies it, and returns the authentication context.
        
        Args:
            event: API Gateway event dictionary
            
        Returns:
            AuthContext with user and tenant information
            
        Raises:
            MissingAuthorizationError: No Authorization header
            InvalidAuthorizationFormatError: Invalid header format
            TokenValidationError: Token verification failed
            TokenExpiredMiddlewareError: Token has expired
        """
        # Extract token from Authorization header
        token = self._extract_token(event)
        
        # Verify token and get auth context
        try:
            auth_context = self.auth_service.get_auth_context(token)
            
            # Check if token is expired
            if auth_context.is_token_expired():
                raise TokenExpiredMiddlewareError()
            
            logger.info(
                "Request authenticated successfully",
                extra={
                    "user_id": auth_context.user_id,
                    "tenant_id": auth_context.tenant_id,
                    "tier": auth_context.tier.value
                }
            )
            
            return auth_context
            
        except TokenExpiredError:
            logger.warning("Token expired")
            raise TokenExpiredMiddlewareError()
        
        except InvalidTokenError as e:
            logger.warning(f"Invalid token: {str(e)}")
            raise TokenValidationError(f"Invalid token: {str(e)}")
        
        except AuthError as e:
            logger.warning(f"Authentication failed: {str(e)}")
            raise TokenValidationError(str(e))
    
    def authenticate_request(self, event: Dict[str, Any]) -> AuthenticatedRequest:
        """
        Authenticate a request and return an AuthenticatedRequest wrapper
        
        This method provides a convenient wrapper that includes both
        the original event and the authentication context.
        
        Args:
            event: API Gateway event dictionary
            
        Returns:
            AuthenticatedRequest with event and auth context
        """
        import uuid
        
        auth_context = self.authenticate(event)
        request_id = event.get('requestContext', {}).get('requestId', str(uuid.uuid4()))
        
        # Store auth context for later retrieval
        set_auth_context(request_id, auth_context)
        
        return AuthenticatedRequest(
            event=event,
            auth_context=auth_context,
            request_id=request_id
        )
    
    def authorize(
        self,
        auth_context: AuthContext,
        required_permission: str = None,
        resource_tenant_id: str = None,
        operation: Operation = None,
        resource: Resource = None
    ) -> bool:
        """
        Authorize an authenticated user for a specific action
        
        Args:
            auth_context: Authentication context from authenticate()
            required_permission: Optional permission to check (legacy)
            resource_tenant_id: Optional tenant ID of the resource being accessed
            operation: Optional Operation enum for operation-level authorization
            resource: Optional Resource for ownership checks
            
        Returns:
            True if authorized
            
        Raises:
            PermissionDeniedError: User lacks required permission
            ResourceAccessDeniedError: User cannot access resource
        """
        # Use new authorization service for comprehensive checks
        if operation:
            try:
                self.authorization_service.authorize(
                    auth_context=auth_context,
                    operation=operation,
                    resource_tenant_id=resource_tenant_id,
                    resource=resource
                )
                return True
            except TenantAccessDeniedError as e:
                raise ResourceAccessDeniedError(e.message)
            except OperationNotPermittedError as e:
                raise PermissionDeniedError(e.operation.value)
            except ResourceOwnershipError as e:
                raise ResourceAccessDeniedError(e.message)
        
        # Legacy authorization path for backward compatibility
        # Check resource tenant access
        if resource_tenant_id and auth_context.tenant_id != resource_tenant_id:
            logger.warning(
                "Cross-tenant access denied",
                extra={
                    "user_tenant": auth_context.tenant_id,
                    "resource_tenant": resource_tenant_id,
                    "user_id": auth_context.user_id
                }
            )
            raise ResourceAccessDeniedError(
                "Access denied: resource belongs to different tenant"
            )
        
        # Check permission
        if required_permission:
            if not auth_context.tenant_context.has_permission(required_permission):
                logger.warning(
                    "Permission denied",
                    extra={
                        "user_id": auth_context.user_id,
                        "required_permission": required_permission,
                        "user_permissions": auth_context.tenant_context.permissions
                    }
                )
                raise PermissionDeniedError(required_permission)
        
        return True
    
    def authorize_resource(
        self,
        auth_context: AuthContext,
        resource_tenant_id: str,
        resource: Resource = None
    ) -> bool:
        """
        Authorize access to a resource based on tenant isolation
        
        This is a convenience method for resource-level authorization.
        
        Args:
            auth_context: Authentication context
            resource_tenant_id: Tenant ID of the resource
            resource: Optional resource details
            
        Returns:
            True if authorized
            
        Raises:
            ResourceAccessDeniedError: Cross-tenant access denied
        """
        try:
            return self.authorization_service.authorize_resource_access(
                auth_context=auth_context,
                resource_tenant_id=resource_tenant_id,
                resource=resource
            )
        except TenantAccessDeniedError as e:
            raise ResourceAccessDeniedError(e.message)
    
    def authorize_operation(
        self,
        auth_context: AuthContext,
        operation: Operation
    ) -> bool:
        """
        Authorize an operation based on user role and tenant tier
        
        This is a convenience method for operation-level authorization.
        
        Args:
            auth_context: Authentication context
            operation: The operation being requested
            
        Returns:
            True if authorized
            
        Raises:
            PermissionDeniedError: Operation not permitted
        """
        try:
            return self.authorization_service.authorize_operation(
                auth_context=auth_context,
                operation=operation
            )
        except OperationNotPermittedError as e:
            raise PermissionDeniedError(e.operation.value)
    
    def _extract_token(self, event: Dict[str, Any]) -> str:
        """
        Extract JWT token from Authorization header
        
        Supports the Bearer authentication scheme:
        Authorization: Bearer <token>
        
        Args:
            event: API Gateway event dictionary
            
        Returns:
            JWT token string
            
        Raises:
            MissingAuthorizationError: No Authorization header
            InvalidAuthorizationFormatError: Invalid header format
        """
        headers = event.get('headers', {}) or {}
        
        # Headers may be case-insensitive in API Gateway
        auth_header = headers.get('Authorization') or headers.get('authorization')
        
        if not auth_header:
            logger.warning("Missing Authorization header")
            raise MissingAuthorizationError()
        
        # Parse Bearer token
        parts = auth_header.split(' ', 1)
        
        if len(parts) != 2:
            logger.warning(f"Invalid Authorization header format: {auth_header[:20]}...")
            raise InvalidAuthorizationFormatError()
        
        scheme, token = parts
        
        if scheme.lower() != self.BEARER_SCHEME.lower():
            logger.warning(f"Unsupported authorization scheme: {scheme}")
            raise InvalidAuthorizationFormatError(
                f"Unsupported authorization scheme: {scheme}. Expected: Bearer"
            )
        
        if not token:
            logger.warning("Empty token in Authorization header")
            raise InvalidAuthorizationFormatError("Token is empty")
        
        return token



# Decorator functions for easy integration

def require_auth(
    user_pool_id: str = None,
    client_id: str = None,
    region: str = None
) -> Callable[[F], F]:
    """
    Decorator to require authentication for a Lambda handler
    
    Usage:
        @require_auth()
        def lambda_handler(event, context, auth_context):
            # auth_context is automatically injected
            pass
    
    Args:
        user_pool_id: Cognito User Pool ID
        client_id: Cognito App Client ID
        region: AWS region
        
    Returns:
        Decorated function
    """
    def decorator(func: F) -> F:
        @wraps(func)
        def wrapper(event: Dict[str, Any], context: Any, *args, **kwargs):
            middleware = AuthMiddleware(
                user_pool_id=user_pool_id,
                client_id=client_id,
                region=region
            )
            
            try:
                auth_context = middleware.authenticate(event)
                return func(event, context, auth_context, *args, **kwargs)
            
            except AuthMiddlewareError as e:
                return _build_error_response(e.status_code, e.message)
        
        return wrapper
    
    return decorator


def require_permission(
    permission: str,
    user_pool_id: str = None,
    client_id: str = None,
    region: str = None
) -> Callable[[F], F]:
    """
    Decorator to require authentication and specific permission
    
    Usage:
        @require_permission('render')
        def lambda_handler(event, context, auth_context):
            # Only users with 'render' permission can access
            pass
    
    Args:
        permission: Required permission
        user_pool_id: Cognito User Pool ID
        client_id: Cognito App Client ID
        region: AWS region
        
    Returns:
        Decorated function
    """
    def decorator(func: F) -> F:
        @wraps(func)
        def wrapper(event: Dict[str, Any], context: Any, *args, **kwargs):
            middleware = AuthMiddleware(
                user_pool_id=user_pool_id,
                client_id=client_id,
                region=region
            )
            
            try:
                auth_context = middleware.authenticate(event)
                middleware.authorize(auth_context, required_permission=permission)
                return func(event, context, auth_context, *args, **kwargs)
            
            except AuthMiddlewareError as e:
                return _build_error_response(e.status_code, e.message)
        
        return wrapper
    
    return decorator


def _build_error_response(status_code: int, message: str) -> Dict[str, Any]:
    """
    Build an API Gateway error response
    
    Args:
        status_code: HTTP status code
        message: Error message
        
    Returns:
        API Gateway response dictionary
    """
    import json
    
    # Map status codes to error codes
    error_codes = {
        401: 'UNAUTHORIZED',
        403: 'FORBIDDEN',
        400: 'BAD_REQUEST',
        500: 'INTERNAL_ERROR'
    }
    
    return {
        'statusCode': status_code,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type,Authorization',
            'Access-Control-Allow-Methods': 'GET,POST,PUT,DELETE,OPTIONS'
        },
        'body': json.dumps({
            'success': False,
            'error': {
                'code': error_codes.get(status_code, 'ERROR'),
                'message': message
            }
        })
    }


# Utility functions for handler integration

def extract_tenant_filter(auth_context: AuthContext) -> Dict[str, Any]:
    """
    Extract tenant filter for DynamoDB queries
    
    Returns a filter expression that can be used to ensure
    queries only return data for the authenticated tenant.
    
    Args:
        auth_context: Authentication context
        
    Returns:
        Dictionary with filter expression components
    """
    return {
        'filter_expression': 'tenant_id = :tenant_id',
        'expression_values': {
            ':tenant_id': {'S': auth_context.tenant_id}
        }
    }


def inject_tenant_data(
    auth_context: AuthContext,
    data: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Inject tenant and user information into data
    
    Adds tenant_id and user_id to the data dictionary.
    Useful when creating new records.
    
    Args:
        auth_context: Authentication context
        data: Data dictionary to inject into
        
    Returns:
        Data dictionary with tenant info added
    """
    data['tenant_id'] = auth_context.tenant_id
    data['user_id'] = auth_context.user_id
    return data
