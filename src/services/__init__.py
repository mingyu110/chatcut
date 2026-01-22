"""
Services module - Core business logic services

This module contains the core services for video highlight analysis:
- HighlightAnalyzer: Nova VLM video analysis for highlight detection
"""

from .highlight_analyzer import (
    HighlightAnalyzer,
    HighlightSegment,
    HighlightAnalysisResult,
    HighlightAnalysisError,
)

from .metrics_service import (
    MetricsService,
    MetricUnit,
    PreAnalysisMetrics,
    QueryMetrics as QueryMetricsData,
    DynamoDBMetrics,
    RenderMetrics as RenderMetricsData,
    LambdaMetrics,
)

from .cognito_auth_service import (
    CognitoAuthService,
    AuthError,
    TokenExpiredError,
    InvalidTokenError,
    UnauthorizedError,
    ForbiddenError,
    TenantTier,
    UserRole,
    UserInfo,
    TenantContext,
    AuthContext,
)

from .authorization_service import (
    AuthorizationService,
    AuthorizationError,
    TenantAccessDeniedError,
    OperationNotPermittedError,
    ResourceOwnershipError,
    Operation,
    ResourceType,
    Resource,
)

__all__ = [
    # Highlight Analyzer
    'HighlightAnalyzer',
    'HighlightSegment',
    'HighlightAnalysisResult',
    'HighlightAnalysisError',
    # Metrics Service
    'MetricsService',
    'MetricUnit',
    'PreAnalysisMetrics',
    'QueryMetricsData',
    'DynamoDBMetrics',
    'RenderMetricsData',
    'LambdaMetrics',
    # Cognito Auth Service
    'CognitoAuthService',
    'AuthError',
    'TokenExpiredError',
    'InvalidTokenError',
    'UnauthorizedError',
    'ForbiddenError',
    'TenantTier',
    'UserRole',
    'UserInfo',
    'TenantContext',
    'AuthContext',
    # Authorization Service
    'AuthorizationService',
    'AuthorizationError',
    'TenantAccessDeniedError',
    'OperationNotPermittedError',
    'ResourceOwnershipError',
    'Operation',
    'ResourceType',
    'Resource',
]
