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
    logout_all_devices: Optional[bool] = False  # New option for security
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
                
                # REVOKE ALL ACTIVE SESSIONS FIRST
                sessions_revoked = 0
                try:
                    from common.sqlalchemy_models.user.auth_tokens import TokenSession
                    from sqlalchemy import update
                    
                    # Mark all active sessions as inactive
                    session_update = update(TokenSession).where(
                        TokenSession.user_id == user_id,
                        TokenSession.is_active == "active"
                    ).values(
                        is_active="inactive",
                        revoked_at=datetime.now(timezone.utc),
                        revoked_reason="logout_all_devices",
                        updated_at=datetime.now(timezone.utc)
                    )
                    
                    result = await db.execute(session_update)
                    sessions_revoked = result.rowcount
                    
                    logger.info(f"Revoked {sessions_revoked} active sessions for user {user_id}")
                    
                except Exception as session_error:
                    logger.error(f"Failed to revoke sessions for user {user_id}: {str(session_error)}")
                
                # Blacklist all tokens for this user
                tokens_blacklisted = await blacklist_all_user_tokens(db, user_id, "logout_all_devices")
                
                response_data.update({
                    "user_id": user_id,
                    "all_tokens_invalidated": True,
                    "sessions_revoked": sessions_revoked,
                    "tokens_blacklisted": tokens_blacklisted,
                    "message": "Logged out from all devices successfully"
                })
                
                logger.info(f"User {user_id} logged out from all devices - {sessions_revoked} sessions revoked, {tokens_blacklisted} tokens blacklisted")
                
            except Exception as e:
                logger.warning(f"Could not get user context for all-device logout: {str(e)}")
                response_data.update({
                    "all_tokens_invalidated": False,
                    "message": "Current session logged out. Could not invalidate other sessions.",
                    "warning": "Please change your password if you suspect account compromise"
                })
        
        else:
            # Single device logout - blacklist current token AND revoke session
            if logout_data.access_token:
                try:
                    # Decode token to get JTI and user info
                    payload = decode_token(logout_data.access_token, verify_signature=False)
                    jti = payload.get("jti")
                    user_id = int(payload.get("sub", 0))
                    exp_timestamp = payload.get("exp")
                    refresh_jti = payload.get("refresh_jti")  # Get linked refresh token JTI
                    
                    if jti and exp_timestamp:
                        exp_time = datetime.fromtimestamp(exp_timestamp, tz=timezone.utc)
                        
                        # Revoke the Active Session
                        session_revoked = False
                        try:
                            from common.sqlalchemy_models.user.auth_tokens import TokenSession
                            from sqlalchemy import select, update
                            
                            # Mark the session as inactive
                            session_update = update(TokenSession).where(
                                TokenSession.access_jti == jti,
                                TokenSession.is_active == "active"
                            ).values(
                                is_active="inactive",
                                revoked_at=datetime.now(timezone.utc),
                                revoked_reason="single_logout",
                                updated_at=datetime.now(timezone.utc)
                            )
                            
                            result = await db.execute(session_update)
                            session_revoked = result.rowcount > 0
                            
                            if session_revoked:
                                logger.info(f"Session revoked for access_jti: {jti}")
                            else:
                                logger.warning(f"No active session found for access_jti: {jti}")
                                
                        except Exception as session_error:
                            logger.error(f"Failed to revoke session for jti {jti}: {str(session_error)}")
                        
                        # Blacklist the current access token
                        token_blacklisted = await blacklist_token(
                            db, jti, user_id, exp_time, "single_logout"
                        )
                        
                        # Also blacklist the refresh token if we have it
                        refresh_blacklisted = False
                        if refresh_jti:
                            try:
                                # Calculate refresh token expiry (typically longer than access token)
                                from datetime import timedelta
                                refresh_exp_time = exp_time + timedelta(days=7)  # Assuming 7-day refresh token
                                
                                refresh_blacklisted = await blacklist_token(
                                    db, refresh_jti, user_id, refresh_exp_time, "single_logout", token_type="refresh"
                                )
                                
                                logger.info(f"Refresh token {refresh_jti} blacklisted for user {user_id}")
                                
                            except Exception as refresh_error:
                                logger.warning(f"Could not blacklist refresh token: {str(refresh_error)}")
                        
                        response_data.update({
                            "token_blacklisted": token_blacklisted,
                            "refresh_token_blacklisted": refresh_blacklisted,
                            "session_revoked": session_revoked,
                            "jti": jti,
                            "message": "Logged out successfully"
                        })
                        
                        logger.info(f"Token {jti} blacklisted and session revoked for user {user_id} (single logout)")
                    
                except Exception as e:
                    logger.warning(f"Could not blacklist token during logout: {str(e)}")
                    response_data.update({
                        "token_blacklisted": False,
                        "session_revoked": False,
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
            path="/",
            domain=None
        )
        
        response.set_cookie(
            key="kitsa_refresh_token",
            value="",
            httponly=True,
            secure=False if settings.RUN_LOCAL else True,
            samesite="lax",
            max_age=0,  # Expire immediately
            path="/",
            domain=None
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
        
        # REVOKE ALL ACTIVE SESSIONS FIRST
        sessions_revoked = 0
        try:
            from common.sqlalchemy_models.user.auth_tokens import TokenSession
            from sqlalchemy import update
            
            # Mark all active sessions as inactive
            session_update = update(TokenSession).where(
                TokenSession.user_id == user_id,
                TokenSession.is_active == "active"
            ).values(
                is_active="inactive",
                revoked_at=datetime.now(timezone.utc),
                revoked_reason=f"emergency_{logout_data.reason}",
                updated_at=datetime.now(timezone.utc)
            )
            
            result = await db.execute(session_update)
            sessions_revoked = result.rowcount
            
            logger.info(f"Emergency revoked {sessions_revoked} active sessions for user {user_id}")
            
        except Exception as session_error:
            logger.error(f"Failed to revoke sessions during emergency logout for user {user_id}: {str(session_error)}")
        
        # Blacklist all tokens
        tokens_blacklisted = await blacklist_all_user_tokens(db, user_id, f"emergency_{logout_data.reason}")
        
        logger.warning(f"Emergency logout for user {user_id}, reason: {logout_data.reason} - {sessions_revoked} sessions revoked, {tokens_blacklisted} tokens blacklisted")
        
        # Create response and clear cookies
        response = JSONResponse(
            StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Emergency logout completed. All devices have been logged out.",
                data={
                    "user_id": user_id,
                    "reason": logout_data.reason,
                    "sessions_revoked": sessions_revoked,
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
                path="/",
                domain=None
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
        logout_all_devices=False,
        access_token="jwt_access_token_here"
    )
    
    result = test_handler(handler, single_logout_request, stage='dev')
    print("Single logout result:", result)
    
    # Test all devices logout
    all_devices_logout_request = LogoutRequest(
        logout_all_devices=True
    )
    
    result = test_handler(handler, all_devices_logout_request, stage='dev')
    print("All devices logout result:", result)