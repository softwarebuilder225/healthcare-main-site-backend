"""
Enhanced Logout Handler with Token Blacklisting

Provides options for:
- Single device logout (current session only)
- All devices logout (invalidate all user tokens)
- JWT token blacklisting for security
"""

import logging
from fastapi import HTTPException, status, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional
from datetime import datetime, timezone

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.auth.token_blacklist import blacklist_token, blacklist_all_user_tokens
from common.auth.jwt_utils import decode_token
from common.auth.dependencies import get_current_user_context
from common.utils.config_settings import get_settings

logger = logging.getLogger(__name__)

class LogoutRequest(BaseModel):
    session_token: str
    logout_all_devices: bool = False  # New option for security
    access_token: Optional[str] = None  # For JWT blacklisting

async def handler(request: Request, logout_data: LogoutRequest, db: DBSession):
    """
    Enhanced logout with token blacklisting support
    
    Options:
    - Single device logout: Blacklists current JWT
    - All devices logout: Blacklists all user tokens
    """
    try:
        response_data = {
            "logout_type": "all_devices" if logout_data.logout_all_devices else "single_device"
        }
        
        if logout_data.logout_all_devices:
            # Logout from all devices - invalidate all user tokens
            try:
                # Get user context to identify the user
                user_context = await get_current_user_context(request)
                user_id = user_context["user_id"]
                
                # Blacklist all tokens for this user
                tokens_blacklisted = await blacklist_all_user_tokens(db, user_id, "logout_all_devices")
                
                response_data.update({
                    "user_id": user_id,
                    "all_tokens_invalidated": True,
                    "tokens_blacklisted": tokens_blacklisted,
                    "message": "Logged out from all devices successfully"
                })
                
                logger.info(f"User {user_id} logged out from all devices")
                
            except Exception as e:
                logger.warning(f"Could not get user context for all-device logout: {str(e)}")
                response_data.update({
                    "all_tokens_invalidated": False,
                    "message": "Current session logged out. Could not invalidate other sessions.",
                    "warning": "Please change your password if you suspect account compromise"
                })
        
        else:
            # Single device logout - just blacklist current token
            if logout_data.access_token:
                try:
                    # Decode token to get JTI and user info
                    payload = decode_token(logout_data.access_token, verify_signature=False)
                    jti = payload.get("jti")
                    user_id = int(payload.get("sub", 0))
                    exp_timestamp = payload.get("exp")
                    
                    if jti and exp_timestamp:
                        exp_time = datetime.fromtimestamp(exp_timestamp, tz=timezone.utc)
                        
                        # Blacklist the current token
                        token_blacklisted = await blacklist_token(
                            db, jti, user_id, exp_time, "single_logout"
                        )
                        
                        response_data.update({
                            "token_blacklisted": token_blacklisted,
                            "jti": jti,
                            "message": "Logged out successfully"
                        })
                        
                        logger.info(f"Token {jti} blacklisted for user {user_id} (single logout)")
                    
                except Exception as e:
                    logger.warning(f"Could not blacklist token during logout: {str(e)}")
                    response_data.update({
                        "token_blacklisted": False,
                        "message": "Session logged out successfully"
                    })
            else:
                response_data["message"] = "Session logged out successfully"
        
        # Create response and clear cookies
        response = JSONResponse(
            StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=response_data["message"],
                data=response_data
            ).dict()
        )
        
        # Clear authentication cookies
        settings = get_settings()
        
        response.set_cookie(
            key="kitsa_access_token",
            value="",
            httponly=True,
            secure=False if settings.RUN_LOCAL else True,
            samesite="lax",
            max_age=0,  # Expire immediately
            path="/"
        )
        
        response.set_cookie(
            key="kitsa_refresh_token",
            value="",
            httponly=True,
            secure=False if settings.RUN_LOCAL else True,
            samesite="lax",
            max_age=0,  # Expire immediately
            path="/"
        )
        
        return response
        
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
            
        logger.error(f"Unexpected error during logout: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing your logout request"
        )

# Additional endpoint for emergency "logout all devices"
class EmergencyLogoutRequest(BaseModel):
    reason: str = "security_concern"

async def emergency_logout_all_handler(request: Request, logout_data: EmergencyLogoutRequest, db: DBSession):
    """
    Emergency endpoint to logout from all devices
    
    This can be called when user suspects account compromise
    """
    try:
        # Get user context
        user_context = await get_current_user_context(request)
        user_id = user_context["user_id"]
        
        # Blacklist all tokens
        tokens_blacklisted = await blacklist_all_user_tokens(db, user_id, f"emergency_{logout_data.reason}")
        
        logger.warning(f"Emergency logout for user {user_id}, reason: {logout_data.reason}")
        
        # Create response and clear cookies
        response = JSONResponse(
            StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Emergency logout completed. All devices have been logged out.",
                data={
                    "user_id": user_id,
                    "reason": logout_data.reason,
                    "tokens_blacklisted": tokens_blacklisted,
                    "next_steps": [
                        "Change your password immediately",
                        "Review recent account activity",
                        "Enable two-factor authentication if available"
                    ]
                }
            ).dict()
        )
        
        # Clear cookies
        settings = get_settings()
        
        for cookie_name in ["kitsa_access_token", "kitsa_refresh_token"]:
            response.set_cookie(
                key=cookie_name,
                value="",
                httponly=True,
                secure=False if settings.RUN_LOCAL else True,
                samesite="lax",
                max_age=0,
                path="/"
            )
        
        return response
        
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
            
        logger.error(f"Unexpected error during emergency logout: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing your emergency logout request"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test single device logout
    single_logout_request = LogoutRequest(
        session_token="session_token_to_revoke",
        logout_all_devices=False,
        access_token="jwt_access_token_here"
    )
    
    result = test_handler(handler, single_logout_request, stage='dev')
    print("Single logout result:", result)
    
    # Test all devices logout
    all_devices_logout_request = LogoutRequest(
        session_token="session_token_to_revoke",
        logout_all_devices=True
    )
    
    result = test_handler(handler, all_devices_logout_request, stage='dev')
    print("All devices logout result:", result)