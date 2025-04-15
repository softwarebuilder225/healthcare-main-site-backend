import secrets
import logging
from fastapi import HTTPException, status
from pydantic import BaseModel, EmailStr
from datetime import datetime

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.auth.jwt_utils import create_access_token
from common.auth.auth_service import (
    authenticate_user,
    create_session
)

# Set up logging
logger = logging.getLogger(__name__)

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
            password=login_data.password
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
            
        # Create access token
        access_token, expires = create_access_token(
            data={"sub": str(user.id), "verified": True}
        )
        
        # Create session
        session_token = secrets.token_urlsafe(32)
        session = await create_session(
            db=db,
            user_id=user.id,
            session_token=session_token,
            expires=expires
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Login successful",
            data={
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
        
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
            
        logger.error(f"Unexpected error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing your request"
        )

if __name__ == "__main__":
    import asyncio
    import os
    os.environ["STAGE"] = "dev"
    from common.utils.utils_test import get_test_db

    request = LoginRequest(
        email="user@example.com",
        password="password123"
    )
    
    async def run_test():
        async with get_test_db() as session:
            return await handler(request, session)
    
    result = asyncio.run(run_test())
    print(result)