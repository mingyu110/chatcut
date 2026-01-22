"""
Auth Handler

This module implements the authentication API endpoints:
- POST /api/v1/auth/register - User registration
- POST /api/v1/auth/login - User login
- POST /api/v1/auth/refresh - Token refresh
- POST /api/v1/auth/logout - User logout

Requirements Implemented:
- Task 5.3.1: 实现 POST /api/v1/auth/register
  - 用户注册（调用 Cognito SignUp）
  - 自动关联 tenant_id
  - 验收标准：用户注册成功

Usage:
    POST /api/v1/auth/register
    POST /api/v1/auth/login
    POST /api/v1/auth/refresh
    POST /api/v1/auth/logout
"""

import json
import logging
import os
import secrets
from dataclasses import dataclass
from typing import Dict, Any, Optional
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError


# Configure logging
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


@dataclass
class RegisterRequest:
    """
    User registration request model
    
    Represents the data required for user registration.
    """
    
    email: str
    password: str
    tenant_name: str
    tier: str = 'free'
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'RegisterRequest':
        """Create from dictionary"""
        return cls(
            email=data.get('email', ''),
            password=data.get('password', ''),
            tenant_name=data.get('tenant_name', ''),
            tier=data.get('tier', 'free')
        )
    
    def validate(self) -> None:
        """
        Validate the registration request
        
        Raises:
            ValueError: If validation fails
        """
        # Validate email
        if not self.email or '@' not in self.email:
            raise ValueError("Valid email is required")
        
        # Validate password
        if not self.password or len(self.password) < 8:
            raise ValueError("Password must be at least 8 characters long")
        
        # Validate tenant_name
        if not self.tenant_name or len(self.tenant_name) < 1:
            raise ValueError("Tenant name is required")
        
        # Validate tier
        valid_tiers = ['free', 'basic', 'premium', 'enterprise']
        if self.tier not in valid_tiers:
            raise ValueError(f"Tier must be one of: {', '.join(valid_tiers)}")


@dataclass
class LoginRequest:
    """
    User login request model

    Represents the data required for user login.
    """

    email: str
    password: str

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'LoginRequest':
        """Create from dictionary"""
        return cls(
            email=data.get('email', ''),
            password=data.get('password', '')
        )

    def validate(self) -> None:
        """
        Validate the login request

        Raises:
            ValueError: If validation fails
        """
        # Validate email
        if not self.email or '@' not in self.email:
            raise ValueError("Valid email is required")

        # Validate password
        if not self.password:
            raise ValueError("Password is required")


@dataclass
class RefreshTokenRequest:
    """
    Token refresh request model

    Represents the data required for refreshing authentication tokens.
    """

    refresh_token: str

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'RefreshTokenRequest':
        """Create from dictionary"""
        return cls(
            refresh_token=data.get('refresh_token', '')
        )

    def validate(self) -> None:
        """
        Validate the refresh token request

        Raises:
            ValueError: If validation fails
        """
        if not self.refresh_token:
            raise ValueError("Refresh token is required")


@dataclass
class LogoutRequest:
    """
    User logout request model

    Represents the data required for user logout.
    """

    access_token: str

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'LogoutRequest':
        """Create from dictionary"""
        return cls(
            access_token=data.get('access_token', '')
        )

    def validate(self) -> None:
        """
        Validate the logout request

        Raises:
            ValueError: If validation fails
        """
        if not self.access_token:
            raise ValueError("Access token is required")


class AuthHandler:
    """
    Handler for authentication API
    
    Provides endpoints for user registration, login, token refresh, and logout.
    """
    
    def __init__(
        self,
        cognito_client=None,
        dynamodb_client=None,
        user_pool_id: str = None,
        client_id: str = None,
        tenants_table_name: str = None,
        region_name: str = None,
        endpoint_url: str = None
    ):
        """
        Initialize the handler
        
        Args:
            cognito_client: Boto3 Cognito IDP client (optional)
            dynamodb_client: Boto3 DynamoDB client (optional)
            user_pool_id: Cognito User Pool ID (optional, uses env var or default)
            client_id: Cognito App Client ID (optional, uses env var or default)
            tenants_table_name: Tenants table name (optional, uses env var or default)
            region_name: AWS region (optional, uses env var or default)
            endpoint_url: Endpoint URL for local testing (optional)
        """
        self.region_name = region_name or os.environ.get('AWS_REGION', 'us-east-1')
        self.endpoint_url = endpoint_url or os.environ.get('DYNAMODB_ENDPOINT_URL')
        self.user_pool_id = user_pool_id or os.environ.get('COGNITO_USER_POOL_ID', '')
        self.client_id = client_id or os.environ.get('COGNITO_CLIENT_ID', '')
        self.tenants_table_name = tenants_table_name or os.environ.get('TENANTS_TABLE_NAME', 'Tenants')
        
        # Initialize Cognito client
        cognito_kwargs = {'region_name': self.region_name}
        self.cognito = cognito_client or boto3.client('cognito-idp', **cognito_kwargs)
        
        # Initialize DynamoDB client
        dynamodb_kwargs = {'region_name': self.region_name}
        if self.endpoint_url:
            dynamodb_kwargs['endpoint_url'] = self.endpoint_url
        
        self.dynamodb = dynamodb_client or boto3.client('dynamodb', **dynamodb_kwargs)
        
        logger.info(
            "AuthHandler initialized",
            extra={
                "user_pool_id": self.user_pool_id,
                "client_id": self.client_id,
                "tenants_table": self.tenants_table_name,
                "region": self.region_name
            }
        )
    
    def register_user(self, register_request: RegisterRequest) -> Dict[str, Any]:
        """
        Register a new user with Cognito and create tenant
        
        This method:
        1. Creates a new tenant in DynamoDB
        2. Registers the user in Cognito with tenant_id as custom attribute
        3. Returns the user_id and tenant_id
        
        Args:
            register_request: Registration request with user details
            
        Returns:
            Dict containing user_id, tenant_id, and email
            
        Raises:
            ValueError: If validation fails
            UserAlreadyExistsError: If user already exists
            RegistrationError: If registration fails
        """
        logger.info(
            "Registering new user",
            extra={
                "email": register_request.email,
                "tenant_name": register_request.tenant_name,
                "tier": register_request.tier
            }
        )
        
        # Validate the request
        try:
            register_request.validate()
        except ValueError as e:
            logger.warning(
                "Registration validation failed",
                extra={
                    "email": register_request.email,
                    "error": str(e)
                }
            )
            raise
        
        try:
            # Step 1: Create tenant in DynamoDB
            tenant_id = self._create_tenant(
                tenant_name=register_request.tenant_name,
                tier=register_request.tier
            )
            
            logger.info(
                "Tenant created successfully",
                extra={
                    "tenant_id": tenant_id,
                    "tenant_name": register_request.tenant_name
                }
            )
            
            # Step 2: Register user in Cognito with tenant_id
            try:
                user_sub = self._register_cognito_user(
                    email=register_request.email,
                    password=register_request.password,
                    tenant_id=tenant_id,
                    tier=register_request.tier
                )
                
                logger.info(
                    "User registered successfully in Cognito",
                    extra={
                        "user_sub": user_sub,
                        "email": register_request.email,
                        "tenant_id": tenant_id
                    }
                )
                
                return {
                    'user_id': user_sub,
                    'tenant_id': tenant_id,
                    'email': register_request.email,
                    'tier': register_request.tier,
                    'message': 'User registered successfully. Please check your email for verification code.'
                }
                
            except Exception as cognito_error:
                # Rollback: Delete the tenant if Cognito registration fails
                logger.error(
                    "Cognito registration failed, rolling back tenant creation",
                    extra={
                        "tenant_id": tenant_id,
                        "error": str(cognito_error)
                    }
                )
                try:
                    self._delete_tenant(tenant_id)
                except Exception as rollback_error:
                    logger.error(
                        "Failed to rollback tenant creation",
                        extra={
                            "tenant_id": tenant_id,
                            "error": str(rollback_error)
                        }
                    )
                raise
            
        except ValueError:
            raise
        except UserAlreadyExistsError:
            raise
        except Exception as e:
            logger.error(
                "User registration failed",
                extra={
                    "email": register_request.email,
                    "error": str(e)
                }
            )
            raise RegistrationError(f"Registration failed: {str(e)}")
    
    def _create_tenant(self, tenant_name: str, tier: str) -> str:
        """
        Create a new tenant in DynamoDB
        
        Args:
            tenant_name: Name of the tenant
            tier: Service tier (free, basic, premium, enterprise)
            
        Returns:
            tenant_id: Generated tenant ID
            
        Raises:
            Exception: If tenant creation fails
        """
        # Generate unique tenant_id
        tenant_id = f"tenant_{secrets.token_urlsafe(16)}"
        
        # Current timestamp
        now = datetime.now(timezone.utc).isoformat()
        
        # Create tenant item
        try:
            self.dynamodb.put_item(
                TableName=self.tenants_table_name,
                Item={
                    'tenant_id': {'S': tenant_id},
                    'name': {'S': tenant_name},
                    'tier': {'S': tier},
                    'status': {'S': 'active'},
                    'created_at': {'S': now},
                    'updated_at': {'S': now}
                },
                ConditionExpression='attribute_not_exists(tenant_id)'
            )
            
            logger.info(
                "Tenant created in DynamoDB",
                extra={
                    "tenant_id": tenant_id,
                    "tenant_name": tenant_name,
                    "tier": tier
                }
            )
            
            return tenant_id
            
        except ClientError as e:
            if e.response['Error']['Code'] == 'ConditionalCheckFailedException':
                # Tenant already exists (very unlikely with random ID)
                logger.error(
                    "Tenant ID collision",
                    extra={"tenant_id": tenant_id}
                )
                raise Exception("Failed to create tenant: ID collision")
            else:
                logger.error(
                    "Failed to create tenant in DynamoDB",
                    extra={
                        "tenant_name": tenant_name,
                        "error": str(e)
                    }
                )
                raise
    
    def _delete_tenant(self, tenant_id: str) -> None:
        """
        Delete a tenant from DynamoDB (for rollback)
        
        Args:
            tenant_id: Tenant ID to delete
        """
        try:
            self.dynamodb.delete_item(
                TableName=self.tenants_table_name,
                Key={'tenant_id': {'S': tenant_id}}
            )
            
            logger.info(
                "Tenant deleted (rollback)",
                extra={"tenant_id": tenant_id}
            )
            
        except Exception as e:
            logger.error(
                "Failed to delete tenant during rollback",
                extra={
                    "tenant_id": tenant_id,
                    "error": str(e)
                }
            )
            raise
    
    def _register_cognito_user(
        self,
        email: str,
        password: str,
        tenant_id: str,
        tier: str
    ) -> str:
        """
        Register user in Cognito with custom attributes
        
        Args:
            email: User email
            password: User password
            tenant_id: Tenant ID to associate with user
            tier: Service tier
            
        Returns:
            user_sub: Cognito user sub (user ID)
            
        Raises:
            UserAlreadyExistsError: If user already exists
            Exception: If registration fails
        """
        try:
            # Sign up user with custom attributes
            response = self.cognito.sign_up(
                ClientId=self.client_id,
                Username=email,
                Password=password,
                UserAttributes=[
                    {
                        'Name': 'email',
                        'Value': email
                    },
                    {
                        'Name': 'custom:tenant_id',
                        'Value': tenant_id
                    },
                    {
                        'Name': 'custom:tier',
                        'Value': tier
                    },
                    {
                        'Name': 'custom:role',
                        'Value': 'admin'  # First user in tenant is admin
                    }
                ]
            )
            
            user_sub = response['UserSub']
            
            logger.info(
                "User signed up in Cognito",
                extra={
                    "user_sub": user_sub,
                    "email": email,
                    "tenant_id": tenant_id,
                    "user_confirmed": response.get('UserConfirmed', False)
                }
            )
            
            return user_sub
            
        except ClientError as e:
            error_code = e.response['Error']['Code']
            
            if error_code == 'UsernameExistsException':
                logger.warning(
                    "User already exists",
                    extra={"email": email}
                )
                raise UserAlreadyExistsError(f"User with email {email} already exists")
            
            elif error_code == 'InvalidPasswordException':
                logger.warning(
                    "Invalid password",
                    extra={"email": email}
                )
                raise ValueError("Password does not meet requirements")
            
            elif error_code == 'InvalidParameterException':
                logger.warning(
                    "Invalid parameter",
                    extra={
                        "email": email,
                        "error": str(e)
                    }
                )
                raise ValueError(f"Invalid parameter: {str(e)}")
            
            else:
                logger.error(
                    "Cognito sign up failed",
                    extra={
                        "email": email,
                        "error_code": error_code,
                        "error": str(e)
                    }
                )
                raise Exception(f"Cognito sign up failed: {str(e)}")

    def login_user(self, login_request: LoginRequest) -> Dict[str, Any]:
        """
        Authenticate user with Cognito and return JWT tokens

        This method:
        1. Validates the login request
        2. Calls Cognito InitiateAuth with USER_PASSWORD_AUTH flow
        3. Returns access token, ID token, and refresh token

        Args:
            login_request: Login request with email and password

        Returns:
            Dict containing:
                - access_token: JWT access token
                - id_token: JWT ID token
                - refresh_token: Refresh token for token renewal
                - expires_in: Token expiration time in seconds
                - token_type: Token type (Bearer)

        Raises:
            ValueError: If validation fails
            AuthenticationError: If authentication fails
            UserNotConfirmedError: If user has not confirmed email
        """
        logger.info(
            "User login attempt",
            extra={"email": login_request.email}
        )

        # Validate the request
        try:
            login_request.validate()
        except ValueError as e:
            logger.warning(
                "Login validation failed",
                extra={
                    "email": login_request.email,
                    "error": str(e)
                }
            )
            raise

        try:
            # Call Cognito InitiateAuth
            response = self.cognito.initiate_auth(
                ClientId=self.client_id,
                AuthFlow='USER_PASSWORD_AUTH',
                AuthParameters={
                    'USERNAME': login_request.email,
                    'PASSWORD': login_request.password
                }
            )

            # Extract authentication result
            auth_result = response.get('AuthenticationResult', {})

            if not auth_result:
                # This might happen if additional challenges are required
                challenge_name = response.get('ChallengeName')
                if challenge_name:
                    logger.warning(
                        "Authentication challenge required",
                        extra={
                            "email": login_request.email,
                            "challenge": challenge_name
                        }
                    )
                    raise AuthenticationError(
                        f"Authentication challenge required: {challenge_name}"
                    )
                raise AuthenticationError("Authentication failed: no result returned")

            logger.info(
                "User logged in successfully",
                extra={"email": login_request.email}
            )

            return {
                'access_token': auth_result.get('AccessToken'),
                'id_token': auth_result.get('IdToken'),
                'refresh_token': auth_result.get('RefreshToken'),
                'expires_in': auth_result.get('ExpiresIn', 3600),
                'token_type': auth_result.get('TokenType', 'Bearer')
            }

        except ClientError as e:
            error_code = e.response['Error']['Code']
            error_message = e.response['Error'].get('Message', str(e))

            if error_code == 'NotAuthorizedException':
                logger.warning(
                    "Invalid credentials",
                    extra={"email": login_request.email}
                )
                raise AuthenticationError("Invalid email or password")

            elif error_code == 'UserNotFoundException':
                logger.warning(
                    "User not found",
                    extra={"email": login_request.email}
                )
                # Return same error as invalid credentials to prevent user enumeration
                raise AuthenticationError("Invalid email or password")

            elif error_code == 'UserNotConfirmedException':
                logger.warning(
                    "User not confirmed",
                    extra={"email": login_request.email}
                )
                raise UserNotConfirmedError(
                    "Email not verified. Please check your email for verification code."
                )

            elif error_code == 'PasswordResetRequiredException':
                logger.warning(
                    "Password reset required",
                    extra={"email": login_request.email}
                )
                raise AuthenticationError(
                    "Password reset required. Please reset your password."
                )

            elif error_code == 'TooManyRequestsException':
                logger.warning(
                    "Too many requests",
                    extra={"email": login_request.email}
                )
                raise AuthenticationError(
                    "Too many login attempts. Please try again later."
                )

            else:
                logger.error(
                    "Cognito authentication failed",
                    extra={
                        "email": login_request.email,
                        "error_code": error_code,
                        "error": error_message
                    }
                )
                raise AuthenticationError(f"Authentication failed: {error_message}")

        except AuthenticationError:
            raise
        except UserNotConfirmedError:
            raise
        except Exception as e:
            logger.error(
                "Unexpected error during login",
                extra={
                    "email": login_request.email,
                    "error": str(e)
                }
            )
            raise AuthenticationError(f"Login failed: {str(e)}")

    def refresh_token(self, refresh_request: RefreshTokenRequest) -> Dict[str, Any]:
        """
        Refresh authentication tokens using a refresh token

        This method:
        1. Validates the refresh token request
        2. Calls Cognito InitiateAuth with REFRESH_TOKEN_AUTH flow
        3. Returns new access token and ID token

        Args:
            refresh_request: Refresh token request

        Returns:
            Dict containing:
                - access_token: New JWT access token
                - id_token: New JWT ID token
                - expires_in: Token expiration time in seconds
                - token_type: Token type (Bearer)

        Note: Cognito does not return a new refresh token when refreshing.
        The original refresh token remains valid until it expires.

        Raises:
            ValueError: If validation fails
            AuthenticationError: If token refresh fails
        """
        logger.info("Token refresh attempt")

        # Validate the request
        try:
            refresh_request.validate()
        except ValueError as e:
            logger.warning(
                "Refresh token validation failed",
                extra={"error": str(e)}
            )
            raise

        try:
            # Call Cognito InitiateAuth with REFRESH_TOKEN_AUTH
            response = self.cognito.initiate_auth(
                ClientId=self.client_id,
                AuthFlow='REFRESH_TOKEN_AUTH',
                AuthParameters={
                    'REFRESH_TOKEN': refresh_request.refresh_token
                }
            )

            # Extract authentication result
            auth_result = response.get('AuthenticationResult', {})

            if not auth_result:
                raise AuthenticationError("Token refresh failed: no result returned")

            logger.info("Token refreshed successfully")

            return {
                'access_token': auth_result.get('AccessToken'),
                'id_token': auth_result.get('IdToken'),
                'expires_in': auth_result.get('ExpiresIn', 3600),
                'token_type': auth_result.get('TokenType', 'Bearer')
            }

        except ClientError as e:
            error_code = e.response['Error']['Code']
            error_message = e.response['Error'].get('Message', str(e))

            if error_code == 'NotAuthorizedException':
                logger.warning("Invalid or expired refresh token")
                raise AuthenticationError("Invalid or expired refresh token")

            elif error_code == 'UserNotFoundException':
                logger.warning("User not found during token refresh")
                raise AuthenticationError("User not found")

            elif error_code == 'UserNotConfirmedException':
                logger.warning("User not confirmed during token refresh")
                raise UserNotConfirmedError(
                    "Email not verified. Please verify your email first."
                )

            elif error_code == 'TooManyRequestsException':
                logger.warning("Too many refresh requests")
                raise AuthenticationError(
                    "Too many requests. Please try again later."
                )

            else:
                logger.error(
                    "Cognito token refresh failed",
                    extra={
                        "error_code": error_code,
                        "error": error_message
                    }
                )
                raise AuthenticationError(f"Token refresh failed: {error_message}")

        except AuthenticationError:
            raise
        except UserNotConfirmedError:
            raise
        except Exception as e:
            logger.error(
                "Unexpected error during token refresh",
                extra={"error": str(e)}
            )
            raise AuthenticationError(f"Token refresh failed: {str(e)}")

    def logout_user(self, logout_request: LogoutRequest) -> Dict[str, Any]:
        """
        Logout user by invalidating all tokens (global sign out)

        This method:
        1. Validates the logout request
        2. Calls Cognito GlobalSignOut to invalidate all user tokens
        3. Returns a success message

        Args:
            logout_request: Logout request with access token

        Returns:
            Dict containing success message

        Note: GlobalSignOut invalidates all tokens issued to the user.
        This includes the current access token and all refresh tokens.
        The user will need to re-authenticate to get new tokens.

        Raises:
            ValueError: If validation fails
            AuthenticationError: If logout fails
        """
        logger.info("User logout attempt")

        # Validate the request
        try:
            logout_request.validate()
        except ValueError as e:
            logger.warning(
                "Logout validation failed",
                extra={"error": str(e)}
            )
            raise

        try:
            # Call Cognito GlobalSignOut
            self.cognito.global_sign_out(
                AccessToken=logout_request.access_token
            )

            logger.info("User logged out successfully")

            return {
                'message': 'Logged out successfully'
            }

        except ClientError as e:
            error_code = e.response['Error']['Code']
            error_message = e.response['Error'].get('Message', str(e))

            if error_code == 'NotAuthorizedException':
                logger.warning("Invalid or expired access token for logout")
                raise AuthenticationError("Invalid or expired access token")

            elif error_code == 'TooManyRequestsException':
                logger.warning("Too many logout requests")
                raise AuthenticationError(
                    "Too many requests. Please try again later."
                )

            else:
                logger.error(
                    "Cognito global sign out failed",
                    extra={
                        "error_code": error_code,
                        "error": error_message
                    }
                )
                raise AuthenticationError(f"Logout failed: {error_message}")

        except AuthenticationError:
            raise
        except Exception as e:
            logger.error(
                "Unexpected error during logout",
                extra={"error": str(e)}
            )
            raise AuthenticationError(f"Logout failed: {str(e)}")


class UserAlreadyExistsError(Exception):
    """Exception raised when user already exists"""
    pass


class RegistrationError(Exception):
    """Exception raised for registration processing errors"""
    pass


class AuthenticationError(Exception):
    """Exception raised when authentication fails"""
    pass


class UserNotConfirmedError(Exception):
    """Exception raised when user email is not confirmed"""
    pass


def lambda_handler_register(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for POST /api/v1/auth/register
    
    Registers a new user with Cognito and creates a tenant.
    
    Requirements:
    - Task 5.3.1: 实现 POST /api/v1/auth/register
      - 用户注册（调用 Cognito SignUp）
      - 自动关联 tenant_id
      - 验收标准：用户注册成功
    
    Request Body:
        {
            "email": "user@example.com",
            "password": "SecurePass123!",
            "tenant_name": "My Company",
            "tier": "free"  // optional, defaults to "free"
        }
    
    Args:
        event: API Gateway event
        context: Lambda context
        
    Returns:
        API Gateway response with registration result
    """
    logger.info("Lambda register handler invoked", extra={"event": event})
    
    try:
        # Parse request body
        try:
            body = json.loads(event.get('body', '{}'))
            register_request = RegisterRequest.from_dict(body)
        except json.JSONDecodeError as e:
            logger.warning("Invalid JSON in request body", extra={"error": str(e)})
            return _build_error_response(400, "Invalid JSON in request body")
        except Exception as e:
            logger.warning("Failed to parse request body", extra={"error": str(e)})
            return _build_error_response(400, f"Invalid request body: {str(e)}")
        
        # Create handler and register user
        handler = AuthHandler()
        result = handler.register_user(register_request)
        
        return _build_success_response(result, status_code=201)
        
    except ValueError as e:
        logger.warning("Validation error", extra={"error": str(e)})
        return _build_error_response(400, str(e))
    
    except UserAlreadyExistsError as e:
        logger.warning("User already exists", extra={"error": str(e)})
        return _build_error_response(409, str(e))
    
    except RegistrationError as e:
        logger.error("Registration error", extra={"error": str(e)})
        return _build_error_response(500, str(e))
    
    except ClientError as e:
        logger.error("AWS service error", extra={"error": str(e)})
        return _build_error_response(500, "Service error")
    
    except Exception as e:
        logger.error("Unexpected error", extra={"error": str(e)})
        return _build_error_response(500, "Internal server error")


def lambda_handler_login(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for POST /api/v1/auth/login

    Authenticates user with Cognito and returns JWT tokens.

    Requirements:
    - Task 5.3.2: 实现 POST /api/v1/auth/login
      - 用户登录（调用 Cognito InitiateAuth）
      - 返回 JWT tokens
      - 验收标准：登录成功返回 token

    Request Body:
        {
            "email": "user@example.com",
            "password": "SecurePass123!"
        }

    Response (200 OK):
        {
            "access_token": "eyJ...",
            "id_token": "eyJ...",
            "refresh_token": "eyJ...",
            "expires_in": 3600,
            "token_type": "Bearer"
        }

    Error Responses:
        - 400: Invalid request (validation error)
        - 401: Invalid credentials
        - 403: Email not verified
        - 429: Too many requests
        - 500: Internal server error

    Args:
        event: API Gateway event
        context: Lambda context

    Returns:
        API Gateway response with authentication tokens
    """
    logger.info("Lambda login handler invoked")

    try:
        # Parse request body
        try:
            body = json.loads(event.get('body', '{}'))
            login_request = LoginRequest.from_dict(body)
        except json.JSONDecodeError as e:
            logger.warning("Invalid JSON in request body", extra={"error": str(e)})
            return _build_error_response(400, "Invalid JSON in request body")
        except Exception as e:
            logger.warning("Failed to parse request body", extra={"error": str(e)})
            return _build_error_response(400, f"Invalid request body: {str(e)}")

        # Create handler and login user
        handler = AuthHandler()
        result = handler.login_user(login_request)

        return _build_success_response(result)

    except ValueError as e:
        logger.warning("Validation error", extra={"error": str(e)})
        return _build_error_response(400, str(e))

    except UserNotConfirmedError as e:
        logger.warning("User not confirmed", extra={"error": str(e)})
        return _build_error_response(403, str(e))

    except AuthenticationError as e:
        logger.warning("Authentication failed", extra={"error": str(e)})
        return _build_error_response(401, str(e))

    except ClientError as e:
        logger.error("AWS service error", extra={"error": str(e)})
        return _build_error_response(500, "Service error")

    except Exception as e:
        logger.error("Unexpected error", extra={"error": str(e)})
        return _build_error_response(500, "Internal server error")


def lambda_handler_refresh(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for POST /api/v1/auth/refresh

    Refreshes authentication tokens using a refresh token.

    Requirements:
    - Task 5.3.3: 实现 POST /api/v1/auth/refresh
      - 刷新 token（调用 Cognito RefreshToken）
      - 验收标准：token 刷新成功

    Request Body:
        {
            "refresh_token": "eyJ..."
        }

    Response (200 OK):
        {
            "access_token": "eyJ...",
            "id_token": "eyJ...",
            "expires_in": 3600,
            "token_type": "Bearer"
        }

    Note: The refresh token is not returned as Cognito does not issue
    a new refresh token during the refresh flow. The original refresh
    token remains valid until it expires.

    Error Responses:
        - 400: Invalid request (validation error)
        - 401: Invalid or expired refresh token
        - 403: Email not verified
        - 500: Internal server error

    Args:
        event: API Gateway event
        context: Lambda context

    Returns:
        API Gateway response with new authentication tokens
    """
    logger.info("Lambda refresh handler invoked")

    try:
        # Parse request body
        try:
            body = json.loads(event.get('body', '{}'))
            refresh_request = RefreshTokenRequest.from_dict(body)
        except json.JSONDecodeError as e:
            logger.warning("Invalid JSON in request body", extra={"error": str(e)})
            return _build_error_response(400, "Invalid JSON in request body")
        except Exception as e:
            logger.warning("Failed to parse request body", extra={"error": str(e)})
            return _build_error_response(400, f"Invalid request body: {str(e)}")

        # Create handler and refresh token
        handler = AuthHandler()
        result = handler.refresh_token(refresh_request)

        return _build_success_response(result)

    except ValueError as e:
        logger.warning("Validation error", extra={"error": str(e)})
        return _build_error_response(400, str(e))

    except UserNotConfirmedError as e:
        logger.warning("User not confirmed", extra={"error": str(e)})
        return _build_error_response(403, str(e))

    except AuthenticationError as e:
        logger.warning("Token refresh failed", extra={"error": str(e)})
        return _build_error_response(401, str(e))

    except ClientError as e:
        logger.error("AWS service error", extra={"error": str(e)})
        return _build_error_response(500, "Service error")

    except Exception as e:
        logger.error("Unexpected error", extra={"error": str(e)})
        return _build_error_response(500, "Internal server error")


def lambda_handler_logout(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for POST /api/v1/auth/logout

    Logs out user by invalidating all tokens (global sign out).

    Requirements:
    - Task 5.3.4: 实现 POST /api/v1/auth/logout
      - 用户登出（调用 Cognito GlobalSignOut）
      - 验收标准：登出成功

    Request Body:
        {
            "access_token": "eyJ..."
        }

    Response (200 OK):
        {
            "message": "Logged out successfully"
        }

    Note: GlobalSignOut invalidates all tokens issued to the user,
    including refresh tokens. The user must re-authenticate to get
    new tokens.

    Error Responses:
        - 400: Invalid request (validation error)
        - 401: Invalid or expired access token
        - 500: Internal server error

    Args:
        event: API Gateway event
        context: Lambda context

    Returns:
        API Gateway response with logout result
    """
    logger.info("Lambda logout handler invoked")

    try:
        # Parse request body
        try:
            body = json.loads(event.get('body', '{}'))
            logout_request = LogoutRequest.from_dict(body)
        except json.JSONDecodeError as e:
            logger.warning("Invalid JSON in request body", extra={"error": str(e)})
            return _build_error_response(400, "Invalid JSON in request body")
        except Exception as e:
            logger.warning("Failed to parse request body", extra={"error": str(e)})
            return _build_error_response(400, f"Invalid request body: {str(e)}")

        # Create handler and logout user
        handler = AuthHandler()
        result = handler.logout_user(logout_request)

        return _build_success_response(result)

    except ValueError as e:
        logger.warning("Validation error", extra={"error": str(e)})
        return _build_error_response(400, str(e))

    except AuthenticationError as e:
        logger.warning("Logout failed", extra={"error": str(e)})
        return _build_error_response(401, str(e))

    except ClientError as e:
        logger.error("AWS service error", extra={"error": str(e)})
        return _build_error_response(500, "Service error")

    except Exception as e:
        logger.error("Unexpected error", extra={"error": str(e)})
        return _build_error_response(500, "Internal server error")


def _build_success_response(
    data: Dict[str, Any],
    status_code: int = 200
) -> Dict[str, Any]:
    """Build successful API Gateway response"""
    return {
        'statusCode': status_code,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type,Authorization',
            'Access-Control-Allow-Methods': 'POST,OPTIONS'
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
            'Access-Control-Allow-Methods': 'POST,OPTIONS'
        },
        'body': json.dumps({
            'error': message
        })
    }
