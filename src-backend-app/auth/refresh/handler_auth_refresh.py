import logging
from typing import Optional
from fastapi import HTTPException, status, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from common.db.dependencies import DBSession
from common.auth.jwt_utils import refresh_access_token, refresh_token_pair, decode_token
from common.auth.dependencies import create_device_fingerprint_from_request
from common.utils.config_settings import get_settings

logger = logging.getLogger(__name__)

class RefreshTokenRequest(BaseModel):
    """Request model for token refresh"""
    refresh_token: Optional[str] = None  # Optional since it can come from cookie
    force_new_refresh: bool = False  # For security events that require new refresh token

async def handler(request: Request, refresh_data: RefreshTokenRequest, db: DBSession):
    """
    Refresh access token using refresh token
    
    By default, only generates a new access token and keeps the same refresh token.
    Set force_new_refresh=True for security events that require a new refresh token.
    """
    try:
        # Extract refresh token from request body or cookie
        refresh_token = refresh_data.refresh_token
        if not refresh_token:
            refresh_token = request.cookies.get("kitsa_refresh_token")
        
        if not refresh_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="No refresh token provided"
            )
        
        # Create device fingerprint for verification
        device_fingerprint = create_device_fingerprint_from_request(request)
        
        # Choose refresh strategy based on force_new_refresh flag
        if refresh_data.force_new_refresh:
            logger.info("Performing full token pair refresh (security event)")
            new_access_token, new_refresh_token, access_expires, refresh_expires = await refresh_token_pair(
                refresh_token=refresh_token,
                db=db,
                device_fingerprint=device_fingerprint,
                force_new_refresh=True
            )
        else:
            logger.info("Performing access token refresh (normal refresh)")
            new_access_token, new_refresh_token, access_expires, refresh_expires = await refresh_access_token(
                refresh_token=refresh_token,
                db=db,
                device_fingerprint=device_fingerprint
            )
        
        # Decode the new access token to get user info for response
        access_payload = decode_token(new_access_token, expected_type="access", verify_signature=False)
        
        response_data = {
            "access_token": new_access_token,
            "refresh_token": new_refresh_token,
            "token_type": "bearer",
            "expires_at": int(access_expires.timestamp()),
            "refresh_expires_at": int(refresh_expires.timestamp()),
            "user": {
                "id": int(access_payload["sub"]),
                "email": access_payload.get("email"),
                "active_org_id": access_payload.get("active_org_id"),
                "role": access_payload.get("role"),
                "org_type": access_payload.get("org_type")
            },
            "device_fingerprint": device_fingerprint,
            "refreshed_at": int(access_expires.timestamp()) - (15 * 60)  # Current time
        }
        
        response = JSONResponse(response_data)
        settings = get_settings()
        
        # Update access token cookie
        response.set_cookie(
            key="kitsa_access_token",
            value=new_access_token,
            httponly=True,
            secure=False if settings.RUN_LOCAL else True,
            samesite="lax",
            max_age=15 * 60,  # 15 minutes
            path="/",
            domain=None
        )
        
        # Update refresh token cookie only if we generated a new one
        if refresh_data.force_new_refresh:
            response.set_cookie(
                key="kitsa_refresh_token",
                value=new_refresh_token,
                httponly=True,
                secure=False if settings.RUN_LOCAL else True,
                samesite="lax",
                max_age=7 * 24 * 60 * 60,  # 7 days
                path="/",
                domain=None
            )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Token refresh error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test normal refresh (access token only)
    refresh_request = RefreshTokenRequest(
        refresh_token="your_refresh_token_here",
        force_new_refresh=False
    )
    
    result = test_handler(handler, refresh_request, stage='dev')
    print("Normal refresh result:", result)
    
    # Test security refresh (both tokens)
    security_refresh_request = RefreshTokenRequest(
        refresh_token="your_refresh_token_here",
        force_new_refresh=True
    )
    
    result = test_handler(handler, security_refresh_request, stage='dev')
    print("Security refresh result:", result)