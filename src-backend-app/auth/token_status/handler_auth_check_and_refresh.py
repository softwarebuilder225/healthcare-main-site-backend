"""
Optimized Auth Check and Refresh Handler
Fixed error handling, reduced redundant operations, and integrated with config
"""

import logging
import time
from fastapi import HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from typing import Optional, Any, Dict
from datetime import datetime, timezone

from common.auth.jwt_utils import refresh_access_token, decode_token
from common.auth.dependencies import create_device_fingerprint_from_request
from common.auth.config import TokenConstants, get_auth_config, is_debug_enabled
from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.config_settings import get_settings

logger = logging.getLogger(__name__)

class AuthCheckRequest(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)
    request: Optional[Any] = None
    force_refresh: bool = False

async def handler(auth_data: AuthCheckRequest, db: DBSession):
    """
    Optimized authentication handler with minimal DB operations
    """
    try:
        request = auth_data.request
        if not request:
            return _auth_failed_response("Missing request object")
        
        access_token = request.cookies.get("kitsa_access_token")
        refresh_token = request.cookies.get("kitsa_refresh_token")
        
        # CASE 1: No tokens at all → Fast path to login
        if not access_token and not refresh_token:
            return _auth_failed_response("No authentication tokens found")
        
        # CASE 2: Only refresh token → Immediate refresh
        if not access_token and refresh_token:
            return await _perform_token_refresh(request, refresh_token, db, TokenConstants.RefreshReason.MISSING_ACCESS_TOKEN)
        
        # CASE 3: Access token exists → Validate and possibly refresh
        token_result = _validate_access_token(access_token, auth_data.force_refresh)
        
        if token_result["status"] == TokenConstants.TokenStatus.VALID:
            # Token is valid and doesn't need refresh
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=TokenConstants.AUTH_SUCCESS_MESSAGE,  
                data={
                    "authenticated": True,
                    "needs_refresh": False,
                    "expires_in": token_result["expires_in"],
                    "user_context": token_result["user_context"],
                    "action": "continue",
                    "refresh_performed": False
                }
            )
        
        elif token_result["status"] == TokenConstants.TokenStatus.NEEDS_REFRESH:
            # Token valid but needs refresh → Use existing payload for optimization
            if refresh_token:
                return await _perform_token_refresh(
                    request, refresh_token, db, TokenConstants.RefreshReason.PROACTIVE_REFRESH, 
                    token_result["payload"]  # Pass existing payload
                )
            else:
                return _auth_failed_response("Access token needs refresh but no refresh token available")
        
        elif token_result["status"] == TokenConstants.TokenStatus.EXPIRED:
            # Token expired → Try refresh
            if refresh_token:
                return await _perform_token_refresh(request, refresh_token, db, TokenConstants.RefreshReason.ACCESS_TOKEN_EXPIRED)
            else:
                return _auth_failed_response("Access token expired and no refresh token available")
        
        else:  # TokenStatus.INVALID
            # Token invalid → Try refresh if available
            if refresh_token:
                return await _perform_token_refresh(request, refresh_token, db, TokenConstants.RefreshReason.INVALID_ACCESS_TOKEN)
            else:
                return _auth_failed_response("Invalid access token and no refresh token available")
        
    except Exception as e:
        logger.error(f"Auth check error: {str(e)}")
        return _auth_failed_response("Authentication check failed")

def _validate_access_token(access_token: str, force_refresh: bool = False) -> Dict[str, Any]:
    """
    Validate access token and return status without DB operations
    Returns: {"status": "valid|needs_refresh|expired|invalid", "payload": dict, "expires_in": int, "user_context": dict}
    """
    try:
        # Decode without signature verification for quick check
        payload = decode_token(access_token, expected_type="access", verify_signature=False)
        exp_timestamp = payload.get("exp")
        
        if not exp_timestamp:
            return {"status": TokenConstants.TokenStatus.INVALID, "payload": None}
        
        # Check expiry
        current_time = time.time()
        time_until_expiry = exp_timestamp - current_time
        expires_in = int(time_until_expiry)
        
        # Extract user context once with robust error handling
        try:
            user_context = _extract_user_context(payload)
        except (ValueError, KeyError, TypeError) as e:
            if is_debug_enabled():
                logger.debug(f"Invalid token payload structure: {e}")
            return {"status": TokenConstants.TokenStatus.INVALID, "payload": None}
        
        if time_until_expiry <= 0:
            return {"status": TokenConstants.TokenStatus.EXPIRED, "payload": payload, "user_context": user_context}
        
        # Get refresh window from config
        auth_config = get_auth_config()
        refresh_window = auth_config["refresh_window_seconds"]
        
        # Check if needs refresh (within window or forced)
        needs_refresh = time_until_expiry <= refresh_window or force_refresh
        
        if needs_refresh:
            return {
                "status": TokenConstants.TokenStatus.NEEDS_REFRESH, 
                "payload": payload, 
                "expires_in": expires_in,
                "user_context": user_context
            }
        else:
            return {
                "status": TokenConstants.TokenStatus.VALID, 
                "payload": payload, 
                "expires_in": expires_in,
                "user_context": user_context
            }
    
    except Exception as e:
        if is_debug_enabled():
            logger.debug(f"Token validation failed: {str(e)}")
        return {"status": TokenConstants.TokenStatus.INVALID, "payload": None}

def _extract_user_context(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Extract user context from token payload with robust error handling
    """
    # Validate required fields exist
    if not isinstance(payload, dict):
        raise ValueError("Token payload must be a dictionary")
    
    if "sub" not in payload:
        raise KeyError("Missing required 'sub' field in token payload")
    
    # Validate user ID
    try:
        user_id = int(payload["sub"])
        if user_id <= 0:
            raise ValueError("User ID must be positive")
    except (ValueError, TypeError):
        raise ValueError(f"Invalid user ID format: {payload.get('sub')}")
    
    return {
        "user_id": user_id,
        "active_org_id": payload.get("active_org_id"),
        "role": payload.get("role"),
        "org_type": payload.get("org_type")
    }

async def _perform_token_refresh(
    request, 
    refresh_token: str, 
    db: DBSession, 
    reason: str, 
    existing_payload: Dict[str, Any] = None
) -> JSONResponse:
    """
    Perform token refresh with proper error handling and optimization
    """
    try:
        device_fingerprint = create_device_fingerprint_from_request(request)
        
        # SINGLE DB OPERATION: Refresh tokens
        refresh_result = await refresh_access_token(
            refresh_token=refresh_token,
            db=db,
            device_fingerprint=device_fingerprint
        )
        
        if not refresh_result:
            logger.warning("Token refresh failed - invalid refresh token")
            return _auth_failed_response("Token refresh failed - invalid refresh token")
        
        new_access_token, same_refresh_token, access_expires, refresh_expires = refresh_result
        
        # Calculate expiration times
        current_time = datetime.now(timezone.utc)
        expires_in_seconds = int((access_expires - current_time).total_seconds())
        
        # FIXED: Better optimization with single fallback
        user_context = None
        
        # Try existing payload first (optimization)
        if existing_payload:
            try:
                user_context = _extract_user_context(existing_payload)
                if is_debug_enabled():
                    logger.debug("Used existing payload for user context - optimization applied")
            except (ValueError, KeyError, TypeError) as e:
                if is_debug_enabled():
                    logger.debug(f"Existing payload invalid: {e}, falling back to new token")
                # Continue to fallback - don't set existing_payload = None
        
        # Fallback: decode new token only if needed
        if user_context is None:
            try:
                new_payload = decode_token(new_access_token, expected_type="access", verify_signature=False)
                user_context = _extract_user_context(new_payload)
                if is_debug_enabled():
                    logger.debug("Decoded new token for user context")
            except Exception as e:
                logger.error(f"Could not extract user context from new token: {e}")
                # Continue with None user_context - the client can handle this
        
        # Build response
        response_data = {
            "authenticated": True,
            "needs_refresh": False,
            "expires_in": expires_in_seconds,
            "expires_at": access_expires.isoformat(),
            "user_context": user_context,
            "action": "continue",
            "refresh_performed": True,
            "refresh_reason": reason
        }
        
        response = JSONResponse(
            content=StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=TokenConstants.AUTH_REFRESH_SUCCESS_MESSAGE,
                data=response_data
            ).dict()
        )
        
        # Set cookies with proper expiration
        _set_auth_cookies(response, new_access_token, same_refresh_token, 
                         expires_in_seconds, refresh_expires, current_time)
        
        # Add headers for client awareness
        response.headers["X-Token-Refreshed"] = "true"
        response.headers["X-Token-Expires-In"] = str(expires_in_seconds)
        response.headers["X-Refresh-Reason"] = reason
        
        logger.info(f"Token refresh successful - reason: {reason}, expires in: {expires_in_seconds}s")
        return response
        
    except ValueError as e:
        logger.warning(f"Token refresh validation failed: {str(e)}")
        return _auth_failed_response("Authentication validation failed")
    except Exception as e:
        logger.error(f"Token refresh failed: {str(e)}")
        return _auth_failed_response("Token refresh failed - please log in again")

def _set_auth_cookies(response: JSONResponse, access_token: str, refresh_token: str, 
                     access_expires_in: int, refresh_expires: datetime, current_time: datetime):
    """Helper to set authentication cookies properly"""
    settings = get_settings()
    
    # Set access token cookie
    response.set_cookie(
        key="kitsa_access_token",
        value=access_token,
        max_age=access_expires_in,
        httponly=True,
        secure=False if settings.RUN_LOCAL else True,
        samesite="lax",
        path="/",
    )
    
    # Set refresh token cookie  
    refresh_expires_in = int((refresh_expires - current_time).total_seconds())
    response.set_cookie(
        key="kitsa_refresh_token",
        value=refresh_token,
        max_age=refresh_expires_in,
        httponly=True,
        secure=False if settings.RUN_LOCAL else True,
        samesite="lax",
        path="/",
    )

def _auth_failed_response(message: str) -> StandardResponse:
    """Helper for consistent auth failure responses"""
    return StandardResponse(
        status=ResponseStatus.ERROR,
        message=message,
        data={
            "authenticated": False, 
            "needs_login": True,
            "action": "redirect_to_login"
        }
    )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    from unittest.mock import Mock
    
    # Test 1: No cookies (should return needs_login)
    mock_request = Mock()
    mock_request.cookies = {}
    
    request = AuthCheckRequest(request=mock_request)
    result = test_handler(handler, request, stage='dev')
    print("No cookies result:", result)
    
    # Test 2: Only refresh token (should attempt refresh)
    mock_request_refresh = Mock()
    mock_request_refresh.cookies = {"kitsa_refresh_token": "sample_refresh_token"}
    mock_request_refresh.headers = {"user-agent": "test"}
    mock_request_refresh.client = Mock()
    mock_request_refresh.client.host = "127.0.0.1"
    
    request_refresh = AuthCheckRequest(request=mock_request_refresh)
    try:
        result = test_handler(handler, request_refresh, stage='dev')
        print("Refresh token result:", result)
    except Exception as e:
        print("Expected refresh failure (invalid token):", str(e))
    
    # Test 3: Force refresh
    request_force = AuthCheckRequest(request=mock_request_refresh, force_refresh=True)
    try:
        result = test_handler(handler, request_force, stage='dev')
        print("Force refresh result:", result)
    except Exception as e:
        print("Expected force refresh failure:", str(e))