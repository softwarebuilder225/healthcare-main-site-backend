"""
Token Status and Manual Refresh Handler

Provides endpoints for checking token status and manual token refresh operations.
"""

import logging
from typing import Optional
from fastapi import APIRouter, Request, Depends, HTTPException, status
from fastapi.responses import JSONResponse

from common.auth.dependencies import get_current_user_context, extract_token_from_request
from common.auth.middleware import check_token_expiry
from common.auth.jwt_utils import refresh_access_token
from common.auth.dependencies import create_device_fingerprint_from_request
from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/token-status")
async def get_token_status(
    request: Request,
    user_context: dict = Depends(get_current_user_context)
):
    """
    Get current token status including expiration info.
    
    Returns:
        Token status with expiration details
    """
    try:
        # Check token expiry status
        expiry_info = await check_token_expiry(request)
        
        if not expiry_info:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="No valid token found"
            )
        
        return StandardResponse(
            success=True,
            message="Token status retrieved successfully",
            data={
                "user_id": user_context["user_id"],
                "expires_at": expiry_info["expires_at"],
                "time_until_expiry": expiry_info["time_until_expiry"],
                "needs_refresh": expiry_info["needs_refresh"],
                "is_expired": expiry_info["is_expired"],
                "auto_refresh_enabled": True  # Indicates middleware is handling auto-refresh
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting token status: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get token status"
        )

@router.post("/manual-refresh")
async def manual_token_refresh(
    request: Request,
    db: DBSession
):
    """
    Manually refresh access token using refresh token.
    
    This endpoint provides manual refresh capability when auto-refresh
    middleware is disabled or for client-side refresh requests.
    
    Returns:
        New access token and expiration info
    """
    try:
        # Get refresh token from cookies
        refresh_token = request.cookies.get("kitsa_refresh_token")
        if not refresh_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="No refresh token provided"
            )
        
        # Create device fingerprint for security
        device_fingerprint = create_device_fingerprint_from_request(request)
        
        # Perform token refresh
        refresh_result = await refresh_access_token(
            db=db,
            refresh_token=refresh_token,
            device_fingerprint=device_fingerprint
        )
        
        if not refresh_result:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token refresh failed"
            )
        
        new_access_token, expires_in = refresh_result
        
        # Create response with new token
        response_data = {
            "message": "Token refreshed successfully",
            "expires_in": expires_in,
            "token_type": "Bearer"
        }
        
        response = JSONResponse(
            content=StandardResponse(
                success=True,
                message="Token refreshed successfully",
                data=response_data
            ).dict()
        )
        
        # Set new access token cookie
        response.set_cookie(
            key="kitsa_access_token",
            value=new_access_token,
            max_age=expires_in,
            httponly=True,
            secure=True,
            samesite="strict",
            path="/",
            domain=None
        )
        
        # Add refresh headers
        response.headers["X-Token-Refreshed"] = "true"
        response.headers["X-Token-Expires-In"] = str(expires_in)
        
        logger.info("Manual token refresh completed successfully")
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Manual token refresh failed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Manual token refresh failed"
        )

@router.get("/refresh-status")
async def get_refresh_status(request: Request):
    """
    Get auto-refresh middleware status and configuration.
    
    Returns:
        Information about auto-refresh settings
    """
    try:
        from common.auth.config import (
            is_auto_refresh_enabled, 
            get_refresh_window, 
            is_debug_enabled
        )
        
        # Check current token expiry if authenticated
        expiry_info = await check_token_expiry(request)
        
        return StandardResponse(
            success=True,
            message="Refresh status retrieved successfully",
            data={
                "auto_refresh_enabled": is_auto_refresh_enabled(),
                "refresh_window_seconds": get_refresh_window(),
                "debug_enabled": is_debug_enabled(),
                "current_token_status": expiry_info,
                "manual_refresh_available": True
            }
        )
        
    except Exception as e:
        logger.error(f"Error getting refresh status: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get refresh status"
        )

@router.post("/validate-token")
async def validate_current_token(
    request: Request,
    user_context: dict = Depends(get_current_user_context)
):
    """
    Validate current token and return user context.
    
    This endpoint can be used by frontend to validate token
    after auto-refresh or manual refresh operations.
    
    Returns:
        Current user context and token validation status
    """
    try:
        # Get current token
        current_token = extract_token_from_request(request)
        if not current_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="No token provided"
            )
        
        # Check token expiry
        expiry_info = await check_token_expiry(request)
        
        return StandardResponse(
            success=True,
            message="Token validated successfully",
            data={
                "user_context": {
                    "user_id": user_context["user_id"],
                    "active_org_id": user_context.get("active_org_id"),
                    "role": user_context.get("role"),
                    "org_type": user_context.get("org_type")
                },
                "token_status": expiry_info,
                "is_valid": True
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Token validation failed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Token validation failed"
        )