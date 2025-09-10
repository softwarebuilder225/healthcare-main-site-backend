import logging
import secrets
from fastapi import HTTPException, status, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional
from urllib.parse import urlparse

from common.db.dependencies     import DBSession
from common.models.api_models   import StandardResponse, ResponseStatus
from common.auth.jwt_utils      import create_token_pair
from common.auth.config         import TokenConstants
from common.auth.oauth_config   import get_oauth_config, SUPPORTED_PROVIDERS
from common.auth.auth_service   import (
    get_user_by_email,
    get_user_by_id,
    create_user,
    link_oauth_account,
    get_oauth_state,
    delete_oauth_state,
    get_account_by_provider_id,
    get_user_active_org_data
)
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)

class OAuthCallbackRequest(BaseModel):
    provider: str
    code: str
    state: str
    device_fingerprint: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    base_url: Optional[str] = "http://localhost:8000"  # For creating request object

async def handler(request_data: OAuthCallbackRequest, db: DBSession):
    """
    Process OAuth callback - handles both signup and login via OAuth
    """
    try:
        provider = request_data.provider
        code = request_data.code
        state = request_data.state
        device_fingerprint = request_data.device_fingerprint
        
        # Parse the base URL to get scheme and netloc
        if request_data.base_url:
            parsed_url = urlparse(request_data.base_url)
            scheme = parsed_url.scheme or "http"
            host = parsed_url.netloc or "localhost:8000"
        else:
            scheme = "http"
            host = "localhost:8000"
            
        host_parts = host.split(":")
        server_host = host_parts[0]
        server_port = int(host_parts[1]) if len(host_parts) > 1 else 8000
        
        # Create a Request object for OAuth providers that need it
        mock_request = Request(scope={
            "type": "http",
            "headers": [],
            "path": f"/auth/oauth/{provider}/callback",
            "query_string": b"",
            "method": "GET",
            "scheme": scheme,
            "server": (server_host, server_port),
            "client": ("127.0.0.1", 12345),
        })
        
        # Instead of trying to set base_url, we're creating the Request with the correct scheme and server
        
        # Check if provider is supported
        if provider not in SUPPORTED_PROVIDERS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported OAuth provider: {provider}"
            )
        
        # Parse state and nonce for replay protection
        try:
            if ':' in state:
                base_state, received_nonce = state.split(':', 1)
            else:
                base_state = state
                received_nonce = None
        except ValueError:
            logger.warning(f"Invalid state format: {state}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid authorization session format"
            )
        
        # Validate state token with enhanced security checks
        state_data = await get_oauth_state(db, base_state)
        if not state_data:
            logger.warning(f"Invalid or expired OAuth state token: {base_state}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired authorization session"
            )
        
        # Validate nonce for replay protection
        if received_nonce is None or len(received_nonce) != 32:  # 16 bytes = 32 hex chars
            logger.warning(f"Invalid or missing nonce in state")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid authorization session - security check failed"
            )
        
        # Validate nonce matches stored nonce (if available)
        if hasattr(state_data, 'nonce') and state_data.nonce:
            if state_data.nonce != received_nonce:
                logger.warning(f"Nonce mismatch: expected {state_data.nonce}, got {received_nonce}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid authorization session - nonce mismatch"
                )
        
        # Provider-specific validation
        if state_data.provider != provider:
            logger.warning(f"Provider mismatch: expected {state_data.provider}, got {provider}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provider mismatch in OAuth callback"
            )
        
        # Additional timestamp validation (beyond database expires check)
        from datetime import datetime, timezone, timedelta
        max_oauth_session_duration = timedelta(minutes=10)  # 10 minutes max
        if (datetime.now(timezone.utc) - state_data.created_at) > max_oauth_session_duration:
            logger.warning(f"OAuth session too old: {datetime.now(timezone.utc) - state_data.created_at}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OAuth session expired"
            )
            
        # Get redirect URI from state
        redirect_uri = state_data.redirect_uri
        
        # Clean up used state token
        await delete_oauth_state(db, base_state)
        
        # Get OAuth configuration and exchange code for tokens
        oauth_config = get_oauth_config(provider)
        tokens = await oauth_config.exchange_code(code, mock_request)
        
        # Get user profile from provider
        user_info = await oauth_config.get_user_info(tokens['access_token'])
        
        provider_account_id = user_info['provider_account_id']
        email               = user_info.get('email')
        name                = user_info.get('name')
        picture             = user_info.get('picture')
        
        # Check if email was provided and verified by provider
        email_verified = user_info.get('email_verified', True)  # This is set to True by default
        
        if not email:
            logger.warning(f"OAuth provider {provider} did not provide email")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Email not provided by {provider}. Cannot proceed with authentication."
            )
        
        # First, check if OAuth account already exists
        existing_account = await get_account_by_provider_id(db, provider, provider_account_id)
        
        user = None
        is_new_user = False
        
        if existing_account:
            # User is logging in with previously connected OAuth account
            user_id = existing_account.user_id
            user = await get_user_by_id(db, user_id)
            
        elif email:
            # Check if user exists with this email
            user = await get_user_by_email(db, email)
            
            if not user:
                # Create new user with OAuth data
                user = await create_user(
                    db=db,
                    email=email,
                    name=name,
                    image=picture,
                    is_email_verified=email_verified
                )
                is_new_user = True
            
            # Link OAuth account to user (new or existing)
            await link_oauth_account(
                db=db,
                user_id=user.id,
                provider=provider,
                provider_account_id=provider_account_id,
                type="oauth",
                refresh_token=tokens.get('refresh_token'),
                access_token=tokens['access_token'],
                expires_at=tokens.get('expires_at'),
                token_type=tokens.get('token_type'),
                scope=tokens.get('scope')
            )
        else:
            # Should not happen since we check for email above
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unable to authenticate with OAuth provider. Missing required information."
            )
        
        # Check if user has password set for direct login
        has_password = user.password is not None
        
        # Get user's active organization data for JWT token
        try:
            org_data = await get_user_active_org_data(db, user.id)
        except Exception as org_error:
            logger.error(f"Error getting user org data: {str(org_error)}")
            # Fallback to no org
            org_data = {
                "active_org_id": None,
                "role": None,
                "org_type": None
            }
        
        # Create JWT access and refresh tokens
        token_data = {
            "sub": str(user.id),
            "email": user.email,
            "active_org_id": org_data["active_org_id"],
            "role": org_data["role"],
            "org_type": org_data["org_type"]
        }
        
        access_token, refresh_token, access_expires, refresh_expires = await create_token_pair(
            data=token_data,
            db=db,
            device_fingerprint=device_fingerprint,
            ip_address=request_data.ip_address,
            user_agent=request_data.user_agent
        )
        
        # Create response with cookies
        response_data = {
            "status": "success",
            "message": f"Successfully authenticated with {provider}",
            "data": {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer",
                "expires_at": int(access_expires.timestamp()),
                "refresh_expires_at": int(refresh_expires.timestamp()),
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "name": user.name,
                    "image": user.image,
                    "is_email_verified": user.is_email_verified,
                },
                "is_new_user": is_new_user,
                "provider": provider,
                "redirect_uri": redirect_uri,
                "has_password": has_password,
                "device_fingerprint": device_fingerprint
            }
        }
        
        response = JSONResponse(response_data)
        settings = get_settings()
        
        # Set access token cookie
        response.set_cookie(
            key="kitsa_access_token",
            value=access_token,
            httponly=True,
            secure=False if settings.RUN_LOCAL else True,
            samesite="lax",
            max_age=TokenConstants.ACCESS_TOKEN_EXPIRE_MINUTES * 60,  # Now uses config
            path="/",
            domain=None
        )
        
        # Set refresh token cookie
        response.set_cookie(
            key="kitsa_refresh_token",
            value=refresh_token,
            httponly=True,
            secure=False if settings.RUN_LOCAL else True,
            samesite="lax", 
            max_age=7 * 24 * 60 * 60,  # 7 days in seconds
            path="/",
            domain=None
        )
        
        return response
        
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
            
        logger.error(f"OAuth callback error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing the OAuth callback"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = OAuthCallbackRequest(
        provider="google",
        code="4/0AVMBsJhTkLEyCNUnvc0w9hFU223g1bJBw3dPz4Rx1JfDtBQvhp8_7qe0LRz-7o5W8obI6g&state=oHigjt0GLp4s5a9cNFzrKMc8dVCwbfo77wclN_gIF0U",
        state="IzvkNtbnsFaIMFrQl2XFZODlzYmU-Wn8kH-Px2ieYd4"
    )
    
    # This won't work in testing as it requires real OAuth codes
    # Use only for development guide
    result = test_handler(handler, request, stage='dev')
    print(result)