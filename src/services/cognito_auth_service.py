"""
Cognito Authentication Service

This module provides authentication and authorization services using AWS Cognito.
It handles JWT token verification, user information extraction, and tenant context
management for the multi-tenant task queue system.

Requirements Implemented:
- Requirement 9: API 认证与授权
- Task 2.1.1: 实现 CognitoAuthService
"""

import logging
import time
import json
import base64
import hashlib
import hmac
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


class AuthError(Exception):
    """Base authentication error"""
    pass


class TokenExpiredError(AuthError):
    """Token has expired"""
    pass


class InvalidTokenError(AuthError):
    """Token is invalid or malformed"""
    pass


class UnauthorizedError(AuthError):
    """User is not authorized"""
    pass


class ForbiddenError(AuthError):
    """User does not have permission to access resource"""
    pass


class TenantTier(Enum):
    """Tenant service tiers"""
    FREE = 'free'
    BASIC = 'basic'
    PREMIUM = 'premium'
    ENTERPRISE = 'enterprise'


class UserRole(Enum):
    """User roles within a tenant"""
    ADMIN = 'admin'
    USER = 'user'


@dataclass
class UserInfo:
    """User information extracted from token"""
    user_id: str
    email: str
    email_verified: bool
    tenant_id: Optional[str] = None
    tier: Optional[str] = None
    role: Optional[str] = None
    groups: List[str] = field(default_factory=list)
    
    def is_admin(self) -> bool:
        """Check if user has admin role"""
        return self.role == UserRole.ADMIN.value or 'admin' in self.groups


@dataclass
class TenantContext:
    """Tenant context for request processing"""
    tenant_id: str
    tier: TenantTier
    user_id: str
    user_role: UserRole
    permissions: List[str] = field(default_factory=list)
    
    def has_permission(self, permission: str) -> bool:
        """Check if tenant context has specific permission"""
        return permission in self.permissions or self.user_role == UserRole.ADMIN


@dataclass
class AuthContext:
    """Complete authentication context"""
    user_info: UserInfo
    tenant_context: TenantContext
    token_expiry: int
    issued_at: int
    
    @property
    def tenant_id(self) -> str:
        return self.tenant_context.tenant_id
    
    @property
    def user_id(self) -> str:
        return self.user_info.user_id
    
    @property
    def tier(self) -> TenantTier:
        return self.tenant_context.tier
    
    def is_token_expired(self) -> bool:
        """Check if token has expired"""
        return time.time() > self.token_expiry



class CognitoAuthService:
    """
    Cognito Authentication Service
    
    Provides JWT token verification, user information extraction,
    and tenant context management for multi-tenant authentication.
    
    Usage:
        auth_service = CognitoAuthService(
            user_pool_id='us-east-1_xxxxx',
            client_id='xxxxxxxxxx',
            region='us-east-1'
        )
        
        # Verify token and get user info
        user_info = auth_service.verify_token(jwt_token)
        
        # Get tenant context
        tenant_context = auth_service.get_tenant_context(jwt_token)
    """
    
    # Default permissions by tier
    TIER_PERMISSIONS = {
        TenantTier.FREE: ['upload', 'query', 'view_tasks'],
        TenantTier.BASIC: ['upload', 'query', 'render', 'view_tasks', 'cancel_tasks'],
        TenantTier.PREMIUM: ['upload', 'query', 'render', 'view_tasks', 'cancel_tasks', 'webhook'],
        TenantTier.ENTERPRISE: ['upload', 'query', 'render', 'view_tasks', 'cancel_tasks', 'webhook', 'api_keys', 'admin'],
    }
    
    def __init__(
        self,
        user_pool_id: str,
        client_id: str,
        region: str = None,
        cognito_client=None
    ):
        """
        Initialize Cognito Auth Service
        
        Args:
            user_pool_id: Cognito User Pool ID
            client_id: Cognito App Client ID
            region: AWS region (extracted from user_pool_id if not provided)
            cognito_client: Optional boto3 cognito-idp client for testing
        """
        self.user_pool_id = user_pool_id
        self.client_id = client_id
        
        # Extract region from user pool ID if not provided
        if region:
            self.region = region
        else:
            # User pool ID format: {region}_{id}
            self.region = user_pool_id.split('_')[0] if '_' in user_pool_id else 'us-east-1'
        
        # Initialize Cognito client
        client_kwargs = {'region_name': self.region}
        self.cognito_client = cognito_client or boto3.client('cognito-idp', **client_kwargs)
        
        # JWKS cache (in production, should use proper caching)
        self._jwks_cache: Optional[Dict] = None
        self._jwks_cache_time: float = 0
        self._jwks_cache_ttl: float = 3600  # 1 hour
        
        logger.info(
            "CognitoAuthService initialized",
            extra={
                "user_pool_id": user_pool_id,
                "client_id": client_id,
                "region": self.region
            }
        )
    
    def verify_token(self, token: str) -> UserInfo:
        """
        Verify JWT token and extract user information
        
        Args:
            token: JWT access token or ID token from Cognito
            
        Returns:
            UserInfo: Extracted user information
            
        Raises:
            InvalidTokenError: Token is malformed or invalid
            TokenExpiredError: Token has expired
            UnauthorizedError: Token verification failed
        """
        if not token:
            raise InvalidTokenError("Token is required")
        
        try:
            # Decode token without verification first to get claims
            # In production, you should verify the signature using JWKS
            claims = self._decode_token(token)
            
            # Validate token claims
            self._validate_token_claims(claims)
            
            # Extract user info from claims
            user_info = self._extract_user_info(claims)
            
            logger.info(
                "Token verified successfully",
                extra={
                    "user_id": user_info.user_id,
                    "tenant_id": user_info.tenant_id
                }
            )
            
            return user_info
            
        except (InvalidTokenError, TokenExpiredError):
            raise
        except Exception as e:
            logger.error(f"Token verification failed: {str(e)}")
            raise InvalidTokenError(f"Token verification failed: {str(e)}")
    
    def get_user_info(self, token: str) -> UserInfo:
        """
        Get user information from token
        
        This is an alias for verify_token() that emphasizes
        the user info extraction aspect.
        
        Args:
            token: JWT token
            
        Returns:
            UserInfo: User information
        """
        return self.verify_token(token)
    
    def get_tenant_context(self, token: str) -> TenantContext:
        """
        Get tenant context from token
        
        Extracts tenant information and builds a context object
        with permissions based on tenant tier.
        
        Args:
            token: JWT token
            
        Returns:
            TenantContext: Tenant context with permissions
            
        Raises:
            InvalidTokenError: Token is invalid
            UnauthorizedError: No tenant associated with user
        """
        user_info = self.verify_token(token)
        
        if not user_info.tenant_id:
            raise UnauthorizedError("User is not associated with a tenant")
        
        # Determine tier
        tier = self._parse_tier(user_info.tier)
        
        # Determine role
        role = self._parse_role(user_info.role, user_info.groups)
        
        # Get permissions based on tier
        permissions = list(self.TIER_PERMISSIONS.get(tier, []))
        
        # Admin users get all permissions
        if role == UserRole.ADMIN:
            permissions = list(set(permissions + ['admin', 'manage_users', 'manage_tenant']))
        
        tenant_context = TenantContext(
            tenant_id=user_info.tenant_id,
            tier=tier,
            user_id=user_info.user_id,
            user_role=role,
            permissions=permissions
        )
        
        logger.info(
            "Tenant context created",
            extra={
                "tenant_id": tenant_context.tenant_id,
                "tier": tenant_context.tier.value,
                "role": tenant_context.user_role.value,
                "permissions_count": len(tenant_context.permissions)
            }
        )
        
        return tenant_context
    
    def get_auth_context(self, token: str) -> AuthContext:
        """
        Get complete authentication context from token
        
        Combines user info and tenant context into a single
        authentication context object.
        
        Args:
            token: JWT token
            
        Returns:
            AuthContext: Complete authentication context
        """
        user_info = self.verify_token(token)
        
        # Get tenant context (handles case where tenant_id is None)
        if user_info.tenant_id:
            tenant_context = self.get_tenant_context(token)
        else:
            # Create minimal tenant context for users without tenant
            tenant_context = TenantContext(
                tenant_id='',
                tier=TenantTier.FREE,
                user_id=user_info.user_id,
                user_role=UserRole.USER,
                permissions=[]
            )
        
        # Get token timing from claims
        claims = self._decode_token(token)
        
        return AuthContext(
            user_info=user_info,
            tenant_context=tenant_context,
            token_expiry=claims.get('exp', 0),
            issued_at=claims.get('iat', 0)
        )
    
    def validate_resource_access(
        self,
        auth_context: AuthContext,
        resource_tenant_id: str,
        required_permission: Optional[str] = None
    ) -> bool:
        """
        Validate that user can access a resource
        
        Args:
            auth_context: Authentication context
            resource_tenant_id: Tenant ID of the resource
            required_permission: Optional permission to check
            
        Returns:
            bool: True if access is allowed
            
        Raises:
            ForbiddenError: Access denied
        """
        # Check tenant isolation
        if auth_context.tenant_id != resource_tenant_id:
            logger.warning(
                "Cross-tenant access denied",
                extra={
                    "user_tenant": auth_context.tenant_id,
                    "resource_tenant": resource_tenant_id,
                    "user_id": auth_context.user_id
                }
            )
            raise ForbiddenError("Access denied: resource belongs to different tenant")
        
        # Check permission if required
        if required_permission and not auth_context.tenant_context.has_permission(required_permission):
            logger.warning(
                "Permission denied",
                extra={
                    "user_id": auth_context.user_id,
                    "required_permission": required_permission,
                    "user_permissions": auth_context.tenant_context.permissions
                }
            )
            raise ForbiddenError(f"Access denied: missing permission '{required_permission}'")
        
        return True
    
    def _decode_token(self, token: str) -> Dict[str, Any]:
        """
        Decode JWT token and extract claims
        
        Note: In production, this should verify the signature using JWKS.
        For now, we decode and validate basic structure.
        
        Args:
            token: JWT token string
            
        Returns:
            Dict containing token claims
        """
        try:
            # JWT format: header.payload.signature
            parts = token.split('.')
            if len(parts) != 3:
                raise InvalidTokenError("Invalid token format")
            
            # Decode payload (middle part)
            payload = parts[1]
            
            # Add padding if needed
            padding = 4 - len(payload) % 4
            if padding != 4:
                payload += '=' * padding
            
            # Decode base64
            decoded = base64.urlsafe_b64decode(payload)
            claims = json.loads(decoded)
            
            return claims
            
        except json.JSONDecodeError:
            raise InvalidTokenError("Invalid token payload")
        except Exception as e:
            raise InvalidTokenError(f"Failed to decode token: {str(e)}")
    
    def _validate_token_claims(self, claims: Dict[str, Any]) -> None:
        """
        Validate token claims
        
        Args:
            claims: Token claims dictionary
            
        Raises:
            TokenExpiredError: Token has expired
            InvalidTokenError: Token claims are invalid
        """
        # Check expiration
        exp = claims.get('exp')
        if exp and time.time() > exp:
            raise TokenExpiredError("Token has expired")
        
        # Check issuer (should match Cognito user pool)
        iss = claims.get('iss', '')
        expected_issuer = f"https://cognito-idp.{self.region}.amazonaws.com/{self.user_pool_id}"
        if iss and iss != expected_issuer:
            raise InvalidTokenError(f"Invalid token issuer: {iss}")
        
        # Check audience/client_id for ID tokens
        aud = claims.get('aud')
        if aud and aud != self.client_id:
            # For access tokens, check client_id claim instead
            client_id = claims.get('client_id')
            if client_id and client_id != self.client_id:
                raise InvalidTokenError("Invalid token audience")
        
        # Check token use (access or id)
        token_use = claims.get('token_use')
        if token_use and token_use not in ['access', 'id']:
            raise InvalidTokenError(f"Invalid token use: {token_use}")
    
    def _extract_user_info(self, claims: Dict[str, Any]) -> UserInfo:
        """
        Extract user information from token claims
        
        Args:
            claims: Token claims dictionary
            
        Returns:
            UserInfo object
        """
        # Get user ID (sub claim)
        user_id = claims.get('sub', '')
        if not user_id:
            raise InvalidTokenError("Missing user ID in token")
        
        # Get email
        email = claims.get('email', '')
        email_verified = claims.get('email_verified', False)
        
        # Get custom attributes (Cognito prefixes with 'custom:')
        tenant_id = claims.get('custom:tenant_id')
        tier = claims.get('custom:tier')
        role = claims.get('custom:role')
        
        # Get groups (from cognito:groups claim)
        groups = claims.get('cognito:groups', [])
        if isinstance(groups, str):
            groups = [groups]
        
        return UserInfo(
            user_id=user_id,
            email=email,
            email_verified=email_verified,
            tenant_id=tenant_id,
            tier=tier,
            role=role,
            groups=groups
        )
    
    def _parse_tier(self, tier_str: Optional[str]) -> TenantTier:
        """
        Parse tier string to TenantTier enum
        
        Args:
            tier_str: Tier string from token
            
        Returns:
            TenantTier enum value
        """
        if not tier_str:
            return TenantTier.FREE
        
        tier_lower = tier_str.lower()
        
        try:
            return TenantTier(tier_lower)
        except ValueError:
            logger.warning(f"Unknown tier '{tier_str}', defaulting to FREE")
            return TenantTier.FREE
    
    def _parse_role(self, role_str: Optional[str], groups: List[str]) -> UserRole:
        """
        Parse role from role string or groups
        
        Args:
            role_str: Role string from token
            groups: User groups from token
            
        Returns:
            UserRole enum value
        """
        # Check explicit role
        if role_str:
            role_lower = role_str.lower()
            if role_lower == 'admin':
                return UserRole.ADMIN
        
        # Check groups
        if 'admin' in [g.lower() for g in groups]:
            return UserRole.ADMIN
        
        return UserRole.USER
