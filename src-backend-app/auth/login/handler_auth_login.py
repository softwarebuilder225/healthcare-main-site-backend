import secrets
import logging
from typing import Dict, Any, Optional, List
from fastapi import HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr
from passlib.context import CryptContext

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.auth.jwt_utils import create_token_pair, ACCESS_TOKEN_EXPIRE_MINUTES
from common.auth.auth_service import (
    authenticate_user,
    create_session,
    get_user_active_org_data
)
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)

# Create password context for hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Define request model
class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    device_fingerprint: Optional[str] = None

async def handler(login_data: LoginRequest, db: DBSession):
    """
    Log in a user with email and password
    """
    try:

        device_fingerprint = login_data.device_fingerprint

        # Authenticate user
        user = await authenticate_user(
            db=db,
            email=login_data.email,
            password=login_data.password,
            pwd_context=pwd_context
        )
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password"
            )
            
        # Check if email is verified
        if not user.is_email_verified:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Email not verified"
            )
            
        # Get user's active organization data for JWT token
        org_data = await get_user_active_org_data(db, user.id)
            
        # Create access and refresh tokens for the authenticated user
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
            device_fingerprint=device_fingerprint
        )
        
        # Create session
        session_token = secrets.token_urlsafe(32)
        session = await create_session(
            db=db,
            user_id=user.id,
            session_token=session_token,
            expires=access_expires
        )
        
        response = JSONResponse(
            {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer",
                "expires_at": int(access_expires.timestamp()),
                "refresh_expires_at": int(refresh_expires.timestamp()),
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "name": user.name,
                    "is_email_verified": user.is_email_verified
                },
                "session_token": session_token,
                "device_fingerprint": device_fingerprint
            }
        )
        settings = get_settings()
        
        # Set access token cookie
        response.set_cookie(
            key="kitsa_access_token",
            value=access_token,
            httponly=True,
            secure=False if settings.RUN_LOCAL else True,  # Set to False for local dev if not using HTTPS
            samesite="lax",
            max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,  # 15 minutes in seconds
            path="/"
        )
        
        # Set refresh token cookie
        response.set_cookie(
            key="kitsa_refresh_token",
            value=refresh_token,
            httponly=True,
            secure=False if settings.RUN_LOCAL else True,
            samesite="lax", 
            max_age=7 * 24 * 60 * 60,  # 7 days in seconds
            path="/"
        )
        return response
        
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
            
        logger.error(f"Unexpected error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing your request"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = LoginRequest(
        email="rohit@kitsa.ai",
        password="newPassword123"
    )
        
    result = test_handler(handler, request, stage='dev')
    print(result)