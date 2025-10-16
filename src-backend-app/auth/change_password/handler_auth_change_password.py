"""
Enhanced Password Change Handler with Token Blacklisting

This version invalidates all existing user tokens when password is changed
for security purposes.
"""

import logging
from fastapi import HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from datetime import datetime, timezone
from typing import Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User
from common.auth.token_blacklist import blacklist_all_user_tokens
from common.auth.jwt_utils import create_token_pair, decode_token
from common.auth.password_utils import hash_password, verify_password

logger = logging.getLogger(__name__)

class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str
    user_id: int = None
    keep_current_session: bool = True  # Whether to keep current session active
    device_fingerprint: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None

async def handler(password_data: ChangePasswordRequest, db: DBSession):
    """
    Change a user's password with enhanced security:
    - Validates current password
    - Updates to new password
    - Invalidates all existing tokens for security
    - Optionally keeps current session active
    """
    try:
        user_id = password_data.user_id
        
        # Fetch the user by ID
        result = await db.execute(select(User).filter(User.id == user_id))
        user = result.scalars().first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Verify the current password
        if not verify_password(password_data.current_password, user.password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Current password is incorrect"
            )
        
        # Password complexity checks
        if len(password_data.new_password) < 8:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must be at least 8 characters long"
            )

        if not any(c.isupper() for c in password_data.new_password):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must contain at least one uppercase letter"
            )
        
        if not any(c.islower() for c in password_data.new_password):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must contain at least one lowercase letter"
            )
        
        if not any(c.isdigit() for c in password_data.new_password):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must contain at least one number"
            )
        
        special_chars = "!@#$%^&*()_+-=[]{}|;:,.<>?"
        if not any(c in special_chars for c in password_data.new_password):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must contain at least one special character (!@#$%^&*()_+-=[]{}|;:,.<>?)"
            )
        
        if (password_data.new_password == password_data.current_password):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password must be different from the current password"
            )

        # Hash the new password and update
        hashed_password = hash_password(password_data.new_password)
        user.password = hashed_password
        
        # Save password change first
        await db.commit()
        
        # SECURITY: Invalidate all existing tokens
        logger.info(f"Password changed for user {user_id}, invalidating all tokens")
        await blacklist_all_user_tokens(db, user_id, "password_change")
        
        response_data = {
            "message": "Password changed successfully",
            "security_action": "all_tokens_invalidated",
            "affected_sessions": "All other sessions have been logged out"
        }
        
        # Optionally provide new tokens for current session
        if password_data.keep_current_session:
            try:
                # Get device info from request model
                device_fingerprint = password_data.device_fingerprint
                ip_address = password_data.ip_address
                user_agent = password_data.user_agent
                
                # Get user's organization data for new tokens
                from common.auth.auth_service import get_user_active_org_data
                org_data = await get_user_active_org_data(db, user_id)
                
                token_data = {
                    "sub": str(user_id),
                    "email": user.email,
                    "active_org_id": org_data["active_org_id"],
                    "role": org_data["role"],
                    "org_type": org_data["org_type"],
                    "apps": org_data["apps"]
                }
                
                access_token, refresh_token, access_expires, refresh_expires = await create_token_pair(
                    data=token_data,
                    db=db,
                    device_fingerprint=device_fingerprint,
                    ip_address=ip_address,
                    user_agent=user_agent
                )
                
                response_data.update({
                    "new_session": {
                        "access_token": access_token,
                        "refresh_token": refresh_token,
                        "token_type": "bearer",
                        "expires_at": int(access_expires.timestamp()),
                        "refresh_expires_at": int(refresh_expires.timestamp()),
                        "device_fingerprint": device_fingerprint
                    },
                    "message": "Password changed successfully. New session created for current device."
                })
                
                logger.info(f"New session created for user {user_id} after password change")
                
            except Exception as e:
                logger.error(f"Error creating new session after password change: {str(e)}")
                response_data["warning"] = "Password changed but new session creation failed. Please log in again."
        
        # Create JSONResponse to allow setting cookies
        response = JSONResponse(
            content=StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Password changed successfully",
                data=response_data
            ).model_dump()
        )
        
        # Set auth cookies if new session was created
        if password_data.keep_current_session and "new_session" in response_data:
            from common.auth.jwt_utils import set_auth_cookies
            set_auth_cookies(response, access_token, refresh_token, access_expires, refresh_expires)
        
        return response
        
    except Exception as e:
        await db.rollback()
        
        if isinstance(e, HTTPException):
            raise
            
        logger.error(f"Unexpected error during password change: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while changing your password"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = ChangePasswordRequest(
        user_id=33,
        current_password="current_passord#",
        new_password="current_passord123!",
        keep_current_session=True
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)