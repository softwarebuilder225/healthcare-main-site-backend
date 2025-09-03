import secrets
import logging
from fastapi import HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr
from passlib.context import CryptContext

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.auth.jwt_utils import create_access_token
from common.auth.auth_service import (
    authenticate_user,
    create_session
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

async def handler(login_data: LoginRequest, db: DBSession):
    """
    Log in a user with email and password
    """
    try:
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
            
        # Create access token with org data
        access_token, expires = await create_access_token(
            data={"sub": str(user.id), "verified": user.is_email_verified},
            db=db
        )
        
        # Create session
        session_token = secrets.token_urlsafe(32)
        session = await create_session(
            db=db,
            user_id=user.id,
            session_token=session_token,
            expires=expires
        )
        
        response = JSONResponse(
            {
                "access_token": access_token,
                "token_type": "bearer",
                "expires_at": int(expires.timestamp()),
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "name": user.name,
                    "is_email_verified": user.is_email_verified
                },
                "session_token": session_token
            }
        )
        settings = get_settings()
        response.set_cookie(
            key="access_token",
            value=access_token,
            httponly=True,
            secure=False if settings.RUN_LOCAL else True,  # Set to False for local dev if not using HTTPS
            samesite="lax",
            max_age=3600 * 10,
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