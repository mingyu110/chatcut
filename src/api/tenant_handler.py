"""
Tenant Handler

This module implements the tenant management API endpoints:
- GET /api/v1/tenant - Get current tenant information
- PUT /api/v1/tenant - Update tenant settings
- GET /api/v1/tenant/usage - Get tenant usage statistics
- GET /api/v1/tenant/quota - Get tenant quota information

Requirements Implemented:
- Task 5.2.1: 实现 GET /api/v1/tenant
  - 返回当前租户信息
  - 验收标准：API 返回正确数据
- Task 5.2.2: 实现 PUT /api/v1/tenant
  - 更新租户设置（Webhook URL 等）
  - 验收标准：设置更新成功
- Task 5.2.3: 实现 GET /api/v1/tenant/usage
  - 返回使用量统计
  - 支持日期范围查询
  - 验收标准：API 返回正确数据
- Task 5.2.4: 实现 GET /api/v1/tenant/quota
  - 返回配额信息和当前使用量
  - 验收标准：API 返回正确数据

Usage:
    GET /api/v1/tenant
    PUT /api/v1/tenant
    GET /api/v1/tenant/usage?start_date=2024-12-01&end_date=2024-12-17
    GET /api/v1/tenant/quota
"""

import json
import logging
import os
from dataclasses import dataclass
from typing import Dict, Any, Optional
from datetime import datetime, timezone, timedelta

import boto3
from botocore.exceptions import ClientError

from ..middleware.auth_middleware import (
    AuthMiddleware,
    AuthMiddlewareError,
)
from ..services.cognito_auth_service import AuthContext
from ..services.usage_service import UsageService
from ..services.quota_service import QuotaService


# Configure logging
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


@dataclass
class TenantUpdateRequest:
    """
    Tenant update request model
    
    Represents the allowed fields that can be updated for a tenant.
    """
    
    webhook_url: Optional[str] = None
    webhook_secret: Optional[str] = None
    settings: Optional[Dict[str, Any]] = None
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TenantUpdateRequest':
        """Create from dictionary"""
        return cls(
            webhook_url=data.get('webhook_url'),
            webhook_secret=data.get('webhook_secret'),
            settings=data.get('settings')
        )
    
    def validate(self) -> None:
        """
        Validate the update request
        
        Raises:
            ValueError: If validation fails
        """
        # Validate webhook_url if provided
        if self.webhook_url is not None and self.webhook_url != '':
            if not self.webhook_url.startswith(('http://', 'https://')):
                raise ValueError("webhook_url must be a valid HTTP/HTTPS URL")
        
        # Validate settings if provided
        if self.settings is not None:
            if not isinstance(self.settings, dict):
                raise ValueError("settings must be a dictionary")


@dataclass
class TenantInfo:
    """
    Tenant information model
    
    Based on design document Tenants table schema.
    """
    
    tenant_id: str
    name: str
    tier: str
    status: str
    webhook_url: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    settings: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON response"""
        result = {
            'tenant_id': self.tenant_id,
            'name': self.name,
            'tier': self.tier,
            'status': self.status,
        }
        
        if self.webhook_url:
            result['webhook_url'] = self.webhook_url
        
        if self.created_at:
            result['created_at'] = self.created_at
        
        if self.updated_at:
            result['updated_at'] = self.updated_at
        
        if self.settings:
            result['settings'] = self.settings
        
        return result


class TenantHandler:
    """
    Handler for tenant management API
    
    Provides endpoints for querying and managing tenant information.
    """
    
    def __init__(
        self,
        dynamodb_client=None,
        table_name: str = None,
        region_name: str = None,
        endpoint_url: str = None
    ):
        """
        Initialize the handler
        
        Args:
            dynamodb_client: Boto3 DynamoDB client (optional)
            table_name: Tenants table name (optional, uses env var or default)
            region_name: AWS region (optional, uses env var or default)
            endpoint_url: Endpoint URL for local testing (optional)
        """
        self.region_name = region_name or os.environ.get('AWS_REGION', 'us-east-1')
        self.endpoint_url = endpoint_url or os.environ.get('DYNAMODB_ENDPOINT_URL')
        self.table_name = table_name or os.environ.get('TENANTS_TABLE_NAME', 'Tenants')
        
        # Initialize DynamoDB client
        client_kwargs = {'region_name': self.region_name}
        if self.endpoint_url:
            client_kwargs['endpoint_url'] = self.endpoint_url
        
        self.dynamodb = dynamodb_client or boto3.client('dynamodb', **client_kwargs)
        
        logger.info(
            "TenantHandler initialized",
            extra={
                "table_name": self.table_name,
                "region": self.region_name
            }
        )
    
    def get_tenant(self, auth_context: AuthContext) -> TenantInfo:
        """
        Get current tenant information
        
        Retrieves tenant information for the authenticated user's tenant.
        
        Args:
            auth_context: Authentication context with tenant_id
            
        Returns:
            TenantInfo: Tenant information
            
        Raises:
            TenantNotFoundError: If tenant is not found
            TenantGetError: If retrieval fails
        """
        tenant_id = auth_context.tenant_id
        
        logger.info(
            "Getting tenant information",
            extra={
                "tenant_id": tenant_id,
                "user_id": auth_context.user_id
            }
        )
        
        try:
            # Get tenant from DynamoDB
            response = self.dynamodb.get_item(
                TableName=self.table_name,
                Key={'tenant_id': {'S': tenant_id}}
            )
            
            # Check if tenant exists
            if 'Item' not in response:
                logger.warning(
                    "Tenant not found",
                    extra={
                        "tenant_id": tenant_id,
                        "user_id": auth_context.user_id
                    }
                )
                raise TenantNotFoundError(f"Tenant not found: {tenant_id}")
            
            # Parse tenant info
            tenant_info = self._parse_tenant_item(response['Item'])
            
            logger.info(
                "Tenant information retrieved successfully",
                extra={
                    "tenant_id": tenant_id,
                    "tier": tenant_info.tier,
                    "status": tenant_info.status
                }
            )
            
            return tenant_info
            
        except TenantNotFoundError:
            raise
        except Exception as e:
            logger.error(
                "Failed to get tenant information",
                extra={
                    "tenant_id": tenant_id,
                    "error": str(e)
                }
            )
            raise TenantGetError(f"Failed to get tenant information: {str(e)}")
    
    def _parse_tenant_item(self, item: Dict[str, Any]) -> TenantInfo:
        """
        Parse DynamoDB item to TenantInfo object
        
        Args:
            item: DynamoDB item dictionary
            
        Returns:
            TenantInfo object
        """
        tenant_id = item.get('tenant_id', {}).get('S', '')
        name = item.get('name', {}).get('S', '')
        tier = item.get('tier', {}).get('S', 'free')
        status = item.get('status', {}).get('S', 'active')
        
        # Optional fields
        webhook_url = item.get('webhook_url', {}).get('S')
        created_at = item.get('created_at', {}).get('S')
        updated_at = item.get('updated_at', {}).get('S')
        
        # Parse settings (Map type)
        settings = None
        if 'settings' in item and 'M' in item['settings']:
            settings = self._parse_dynamodb_map(item['settings']['M'])
        
        return TenantInfo(
            tenant_id=tenant_id,
            name=name,
            tier=tier,
            status=status,
            webhook_url=webhook_url,
            created_at=created_at,
            updated_at=updated_at,
            settings=settings
        )
    
    def _parse_dynamodb_map(self, dynamodb_map: Dict[str, Any]) -> Dict[str, Any]:
        """
        Parse DynamoDB Map type to Python dictionary
        
        Args:
            dynamodb_map: DynamoDB Map structure
            
        Returns:
            Python dictionary
        """
        result = {}
        
        for key, value in dynamodb_map.items():
            if 'S' in value:
                result[key] = value['S']
            elif 'N' in value:
                result[key] = float(value['N']) if '.' in value['N'] else int(value['N'])
            elif 'BOOL' in value:
                result[key] = value['BOOL']
            elif 'M' in value:
                result[key] = self._parse_dynamodb_map(value['M'])
            elif 'L' in value:
                result[key] = [self._parse_dynamodb_value(v) for v in value['L']]
            elif 'NULL' in value:
                result[key] = None
        
        return result
    
    def _parse_dynamodb_value(self, value: Dict[str, Any]) -> Any:
        """
        Parse a single DynamoDB value
        
        Args:
            value: DynamoDB value structure
            
        Returns:
            Python value
        """
        if 'S' in value:
            return value['S']
        elif 'N' in value:
            return float(value['N']) if '.' in value['N'] else int(value['N'])
        elif 'BOOL' in value:
            return value['BOOL']
        elif 'M' in value:
            return self._parse_dynamodb_map(value['M'])
        elif 'L' in value:
            return [self._parse_dynamodb_value(v) for v in value['L']]
        elif 'NULL' in value:
            return None
        return None
    
    def update_tenant(
        self,
        auth_context: AuthContext,
        update_request: TenantUpdateRequest
    ) -> TenantInfo:
        """
        Update tenant settings
        
        Updates tenant settings such as webhook URL, webhook secret, and custom settings.
        Only the authenticated tenant can update their own settings.
        
        Args:
            auth_context: Authentication context with tenant_id
            update_request: Update request with fields to update
            
        Returns:
            TenantInfo: Updated tenant information
            
        Raises:
            TenantNotFoundError: If tenant is not found
            TenantUpdateError: If update fails
            ValueError: If validation fails
        """
        tenant_id = auth_context.tenant_id
        
        logger.info(
            "Updating tenant settings",
            extra={
                "tenant_id": tenant_id,
                "user_id": auth_context.user_id,
                "has_webhook_url": update_request.webhook_url is not None,
                "has_webhook_secret": update_request.webhook_secret is not None,
                "has_settings": update_request.settings is not None
            }
        )
        
        # Validate the update request
        try:
            update_request.validate()
        except ValueError as e:
            logger.warning(
                "Tenant update validation failed",
                extra={
                    "tenant_id": tenant_id,
                    "error": str(e)
                }
            )
            raise
        
        try:
            # First, verify tenant exists
            get_response = self.dynamodb.get_item(
                TableName=self.table_name,
                Key={'tenant_id': {'S': tenant_id}}
            )
            
            if 'Item' not in get_response:
                logger.warning(
                    "Tenant not found for update",
                    extra={
                        "tenant_id": tenant_id,
                        "user_id": auth_context.user_id
                    }
                )
                raise TenantNotFoundError(f"Tenant not found: {tenant_id}")
            
            # Build update expression
            update_expression_parts = []
            expression_attribute_names = {}
            expression_attribute_values = {}
            
            # Update webhook_url if provided
            if update_request.webhook_url is not None:
                if update_request.webhook_url == '':
                    # Remove webhook_url if empty string
                    update_expression_parts.append("REMOVE webhook_url")
                else:
                    update_expression_parts.append("#webhook_url = :webhook_url")
                    expression_attribute_names["#webhook_url"] = "webhook_url"
                    expression_attribute_values[":webhook_url"] = {'S': update_request.webhook_url}
            
            # Update webhook_secret if provided
            if update_request.webhook_secret is not None:
                if update_request.webhook_secret == '':
                    # Remove webhook_secret if empty string
                    update_expression_parts.append("REMOVE webhook_secret")
                else:
                    update_expression_parts.append("#webhook_secret = :webhook_secret")
                    expression_attribute_names["#webhook_secret"] = "webhook_secret"
                    expression_attribute_values[":webhook_secret"] = {'S': update_request.webhook_secret}
            
            # Update settings if provided
            if update_request.settings is not None:
                if update_request.settings:
                    update_expression_parts.append("#settings = :settings")
                    expression_attribute_names["#settings"] = "settings"
                    expression_attribute_values[":settings"] = {
                        'M': self._convert_to_dynamodb_map(update_request.settings)
                    }
                else:
                    # Remove settings if empty dict
                    update_expression_parts.append("REMOVE settings")
            
            # Always update updated_at timestamp
            update_expression_parts.append("#updated_at = :updated_at")
            expression_attribute_names["#updated_at"] = "updated_at"
            expression_attribute_values[":updated_at"] = {
                'S': datetime.now(timezone.utc).isoformat()
            }
            
            # Build final update expression
            set_parts = [p for p in update_expression_parts if not p.startswith("REMOVE")]
            remove_parts = [p.replace("REMOVE ", "") for p in update_expression_parts if p.startswith("REMOVE")]
            
            update_expression = ""
            if set_parts:
                update_expression += "SET " + ", ".join(set_parts)
            if remove_parts:
                if update_expression:
                    update_expression += " "
                update_expression += "REMOVE " + ", ".join(remove_parts)
            
            # Perform update
            update_params = {
                'TableName': self.table_name,
                'Key': {'tenant_id': {'S': tenant_id}},
                'UpdateExpression': update_expression,
                'ReturnValues': 'ALL_NEW'
            }
            
            if expression_attribute_names:
                update_params['ExpressionAttributeNames'] = expression_attribute_names
            
            if expression_attribute_values:
                update_params['ExpressionAttributeValues'] = expression_attribute_values
            
            response = self.dynamodb.update_item(**update_params)
            
            # Parse updated tenant info
            tenant_info = self._parse_tenant_item(response['Attributes'])
            
            logger.info(
                "Tenant settings updated successfully",
                extra={
                    "tenant_id": tenant_id,
                    "user_id": auth_context.user_id
                }
            )
            
            return tenant_info
            
        except TenantNotFoundError:
            raise
        except ValueError:
            raise
        except Exception as e:
            logger.error(
                "Failed to update tenant settings",
                extra={
                    "tenant_id": tenant_id,
                    "error": str(e)
                }
            )
            raise TenantUpdateError(f"Failed to update tenant settings: {str(e)}")
    
    def _convert_to_dynamodb_map(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert Python dictionary to DynamoDB Map structure
        
        Args:
            data: Python dictionary
            
        Returns:
            DynamoDB Map structure
        """
        result = {}
        
        for key, value in data.items():
            result[key] = self._convert_to_dynamodb_value(value)
        
        return result
    
    def _convert_to_dynamodb_value(self, value: Any) -> Dict[str, Any]:
        """
        Convert Python value to DynamoDB value structure
        
        Args:
            value: Python value
            
        Returns:
            DynamoDB value structure
        """
        if value is None:
            return {'NULL': True}
        elif isinstance(value, bool):
            return {'BOOL': value}
        elif isinstance(value, str):
            return {'S': value}
        elif isinstance(value, (int, float)):
            return {'N': str(value)}
        elif isinstance(value, dict):
            return {'M': self._convert_to_dynamodb_map(value)}
        elif isinstance(value, list):
            return {'L': [self._convert_to_dynamodb_value(v) for v in value]}
        else:
            # Default to string representation
            return {'S': str(value)}


class TenantNotFoundError(Exception):
    """Exception raised when tenant is not found"""
    pass


class TenantGetError(Exception):
    """Exception raised for tenant get processing errors"""
    pass


class TenantUpdateError(Exception):
    """Exception raised for tenant update processing errors"""
    pass


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for GET /api/v1/tenant
    
    Returns current tenant information for the authenticated user.
    
    Requirements:
    - Task 5.2.1: 实现 GET /api/v1/tenant
      - 返回当前租户信息
      - 验收标准：API 返回正确数据
    
    Args:
        event: API Gateway event
        context: Lambda context
        
    Returns:
        API Gateway response with tenant information
    """
    logger.info("Lambda handler invoked", extra={"event": event})
    
    try:
        # Initialize auth middleware
        auth_middleware = AuthMiddleware()
        
        # Authenticate the request
        try:
            auth_context = auth_middleware.authenticate(event)
        except AuthMiddlewareError as e:
            logger.warning(
                "Authentication failed",
                extra={"error": str(e), "status_code": e.status_code}
            )
            return _build_error_response(e.status_code, str(e))
        
        # Create handler and get tenant info
        handler = TenantHandler()
        tenant_info = handler.get_tenant(auth_context)
        
        return _build_success_response(tenant_info.to_dict())
        
    except TenantNotFoundError as e:
        logger.warning("Tenant not found", extra={"error": str(e)})
        return _build_error_response(404, str(e))
    
    except TenantGetError as e:
        logger.error("Tenant get error", extra={"error": str(e)})
        return _build_error_response(500, str(e))
    
    except ClientError as e:
        logger.error("DynamoDB error", extra={"error": str(e)})
        return _build_error_response(500, "Database error")
    
    except Exception as e:
        logger.error("Unexpected error", extra={"error": str(e)})
        return _build_error_response(500, "Internal server error")


def lambda_handler_put(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for PUT /api/v1/tenant
    
    Updates tenant settings for the authenticated user.
    
    Requirements:
    - Task 5.2.2: 实现 PUT /api/v1/tenant
      - 更新租户设置（Webhook URL 等）
      - 验收标准：设置更新成功
    
    Args:
        event: API Gateway event
        context: Lambda context
        
    Returns:
        API Gateway response with updated tenant information
    """
    logger.info("Lambda PUT handler invoked", extra={"event": event})
    
    try:
        # Initialize auth middleware
        auth_middleware = AuthMiddleware()
        
        # Authenticate the request
        try:
            auth_context = auth_middleware.authenticate(event)
        except AuthMiddlewareError as e:
            logger.warning(
                "Authentication failed",
                extra={"error": str(e), "status_code": e.status_code}
            )
            return _build_error_response(e.status_code, str(e))
        
        # Parse request body
        try:
            body = json.loads(event.get('body', '{}'))
            update_request = TenantUpdateRequest.from_dict(body)
        except json.JSONDecodeError as e:
            logger.warning("Invalid JSON in request body", extra={"error": str(e)})
            return _build_error_response(400, "Invalid JSON in request body")
        except Exception as e:
            logger.warning("Failed to parse request body", extra={"error": str(e)})
            return _build_error_response(400, f"Invalid request body: {str(e)}")
        
        # Create handler and update tenant
        handler = TenantHandler()
        tenant_info = handler.update_tenant(auth_context, update_request)
        
        return _build_success_response(tenant_info.to_dict())
        
    except TenantNotFoundError as e:
        logger.warning("Tenant not found", extra={"error": str(e)})
        return _build_error_response(404, str(e))
    
    except ValueError as e:
        logger.warning("Validation error", extra={"error": str(e)})
        return _build_error_response(400, str(e))
    
    except TenantUpdateError as e:
        logger.error("Tenant update error", extra={"error": str(e)})
        return _build_error_response(500, str(e))
    
    except ClientError as e:
        logger.error("DynamoDB error", extra={"error": str(e)})
        return _build_error_response(500, "Database error")
    
    except Exception as e:
        logger.error("Unexpected error", extra={"error": str(e)})
        return _build_error_response(500, "Internal server error")


def lambda_handler_usage(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for GET /api/v1/tenant/usage
    
    Returns usage statistics for the authenticated tenant.
    Supports date range queries via query parameters.
    
    Requirements:
    - Task 5.2.3: 实现 GET /api/v1/tenant/usage
      - 返回使用量统计
      - 支持日期范围查询
      - 验收标准：API 返回正确数据
    
    Query Parameters:
        start_date (optional): Start date in YYYY-MM-DD format (default: 30 days ago)
        end_date (optional): End date in YYYY-MM-DD format (default: today)
    
    Args:
        event: API Gateway event
        context: Lambda context
        
    Returns:
        API Gateway response with usage statistics
    """
    logger.info("Lambda usage handler invoked", extra={"event": event})
    
    try:
        # Initialize auth middleware
        auth_middleware = AuthMiddleware()
        
        # Authenticate the request
        try:
            auth_context = auth_middleware.authenticate(event)
        except AuthMiddlewareError as e:
            logger.warning(
                "Authentication failed",
                extra={"error": str(e), "status_code": e.status_code}
            )
            return _build_error_response(e.status_code, str(e))
        
        # Parse query parameters
        query_params = event.get('queryStringParameters') or {}
        
        # Get date range (default: last 30 days)
        end_date = query_params.get('end_date')
        start_date = query_params.get('start_date')
        
        # Validate and set defaults
        try:
            if end_date:
                # Validate end_date format
                end_date_dt = datetime.strptime(end_date, '%Y-%m-%d')
            else:
                # Default to today
                end_date_dt = datetime.now(timezone.utc)
                end_date = end_date_dt.strftime('%Y-%m-%d')
            
            if start_date:
                # Validate start_date format
                datetime.strptime(start_date, '%Y-%m-%d')
            else:
                # Default to 30 days before end_date
                start_date = (
                    end_date_dt - timedelta(days=30)
                ).strftime('%Y-%m-%d')
            
            # Validate that start_date <= end_date
            if start_date > end_date:
                logger.warning(
                    "Invalid date range: start_date > end_date",
                    extra={"start_date": start_date, "end_date": end_date}
                )
                return _build_error_response(
                    400,
                    "Invalid date range: start_date must be before or equal to end_date"
                )
            
        except ValueError as e:
            logger.warning("Invalid date format", extra={"error": str(e)})
            return _build_error_response(
                400,
                "Invalid date format. Use YYYY-MM-DD format (e.g., 2024-12-17)"
            )
        
        # Initialize usage service
        usage_service = UsageService(
            dynamodb_client=boto3.client(
                'dynamodb',
                region_name=os.environ.get('AWS_REGION', 'us-east-1'),
                endpoint_url=os.environ.get('DYNAMODB_ENDPOINT_URL')
            ),
            table_name=os.environ.get('TENANT_USAGE_TABLE_NAME', 'TenantUsage')
        )
        
        # Get usage summary
        usage_summary = usage_service.get_usage_summary(
            tenant_id=auth_context.tenant_id,
            start_date=start_date,
            end_date=end_date
        )
        
        logger.info(
            "Usage statistics retrieved successfully",
            extra={
                "tenant_id": auth_context.tenant_id,
                "start_date": start_date,
                "end_date": end_date,
                "days_count": usage_summary['days_count']
            }
        )
        
        return _build_success_response(usage_summary)
        
    except ClientError as e:
        logger.error("DynamoDB error", extra={"error": str(e)})
        return _build_error_response(500, "Database error")
    
    except Exception as e:
        logger.error("Unexpected error", extra={"error": str(e)})
        return _build_error_response(500, "Internal server error")


def lambda_handler_quota(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for GET /api/v1/tenant/quota
    
    Returns quota information and current usage for the authenticated tenant.
    
    Requirements:
    - Task 5.2.4: 实现 GET /api/v1/tenant/quota
      - 返回配额信息和当前使用量
      - 验收标准：API 返回正确数据
    
    Args:
        event: API Gateway event
        context: Lambda context
        
    Returns:
        API Gateway response with quota information
    """
    logger.info("Lambda quota handler invoked", extra={"event": event})
    
    try:
        # Initialize auth middleware
        auth_middleware = AuthMiddleware()
        
        # Authenticate the request
        try:
            auth_context = auth_middleware.authenticate(event)
        except AuthMiddlewareError as e:
            logger.warning(
                "Authentication failed",
                extra={"error": str(e), "status_code": e.status_code}
            )
            return _build_error_response(e.status_code, str(e))
        
        # Initialize tenant handler to get tenant info
        tenant_handler = TenantHandler()
        tenant_info = tenant_handler.get_tenant(auth_context)
        
        # Initialize services for quota checking
        dynamodb_client = boto3.client(
            'dynamodb',
            region_name=os.environ.get('AWS_REGION', 'us-east-1'),
            endpoint_url=os.environ.get('DYNAMODB_ENDPOINT_URL')
        )
        
        # Create simple repository implementations for QuotaService
        from ..services.quota_service import Tenant
        
        class SimpleTenantRepository:
            """Simple tenant repository for quota service"""
            def __init__(self, tenant_info: TenantInfo):
                self.tenant_info = tenant_info
            
            def get(self, tenant_id: str):
                return Tenant(
                    tenant_id=self.tenant_info.tenant_id,
                    name=self.tenant_info.name,
                    tier=self.tenant_info.tier,
                    status=self.tenant_info.status,
                    webhook_url=self.tenant_info.webhook_url,
                    settings=self.tenant_info.settings or {}
                )
        
        # Initialize usage service
        usage_service = UsageService(
            dynamodb_client=dynamodb_client,
            table_name=os.environ.get('TENANT_USAGE_TABLE_NAME', 'TenantUsage')
        )
        
        # Initialize task repository for active task count
        from ..services.task_queue_service import TaskQueueService
        task_queue_service = TaskQueueService(
            dynamodb_client=dynamodb_client,
            sqs_client=boto3.client(
                'sqs',
                region_name=os.environ.get('AWS_REGION', 'us-east-1'),
                endpoint_url=os.environ.get('SQS_ENDPOINT_URL')
            ),
            task_table_name=os.environ.get('TASK_QUEUE_TABLE_NAME', 'TaskQueue')
        )
        
        # Initialize quota service
        quota_service = QuotaService(
            tenant_repository=SimpleTenantRepository(tenant_info),
            usage_repository=usage_service,
            task_repository=task_queue_service
        )
        
        # Get quota status
        quota_status = quota_service.get_quota_status(
            tenant_id=auth_context.tenant_id,
            tenant=Tenant(
                tenant_id=tenant_info.tenant_id,
                name=tenant_info.name,
                tier=tenant_info.tier,
                status=tenant_info.status,
                webhook_url=tenant_info.webhook_url,
                settings=tenant_info.settings or {}
            )
        )
        
        logger.info(
            "Quota information retrieved successfully",
            extra={
                "tenant_id": auth_context.tenant_id,
                "tier": tenant_info.tier
            }
        )
        
        return _build_success_response(quota_status)
        
    except TenantNotFoundError as e:
        logger.warning("Tenant not found", extra={"error": str(e)})
        return _build_error_response(404, str(e))
    
    except TenantGetError as e:
        logger.error("Tenant get error", extra={"error": str(e)})
        return _build_error_response(500, str(e))
    
    except ClientError as e:
        logger.error("AWS service error", extra={"error": str(e)})
        return _build_error_response(500, "Service error")
    
    except Exception as e:
        logger.error("Unexpected error", extra={"error": str(e)})
        return _build_error_response(500, "Internal server error")


def _build_success_response(data: Dict[str, Any]) -> Dict[str, Any]:
    """Build successful API Gateway response"""
    return {
        'statusCode': 200,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type,Authorization',
            'Access-Control-Allow-Methods': 'GET,PUT,OPTIONS'
        },
        'body': json.dumps(data)
    }


def _build_error_response(status_code: int, message: str) -> Dict[str, Any]:
    """Build error API Gateway response"""
    return {
        'statusCode': status_code,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type,Authorization',
            'Access-Control-Allow-Methods': 'GET,PUT,OPTIONS'
        },
        'body': json.dumps({
            'error': message
        })
    }
