import logging
from fastapi import HTTPException, status
from pydantic import BaseModel, EmailStr
from typing import Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.auth.auth_service import (
    create_user,
    get_user_by_email,
    create_verification_token,
)
from passlib.context import CryptContext

# Set up logging
logger = logging.getLogger(__name__)

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Define request model
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    name: Optional[str] = None

async def handler(user_data: RegisterRequest, db: DBSession):
    """
    Register a new user
    """
    try:
        # Check if email already exists
        db_user = await get_user_by_email(db, email=user_data.email)
        if db_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered"
            )
            
        # Hash the password
        hashed_password = pwd_context.hash(user_data.password)
        
        # Create new user
        user = await create_user(
            db=db,
            email=user_data.email,
            password=hashed_password,
            name=user_data.name
        )
        
        # Create verification token
        token = await create_verification_token(db, user.email)
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="User registered successfully",
            data={
                "id": user.id,
                "email": user.email,
                "name": user.name,
                "is_email_verified": user.is_email_verified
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

    request = RegisterRequest(
        email="test_user@example.com",
        password="securepassword123",
        name="Test User"
    )
    
    async def run_test():
        async with get_test_db() as session:
            return await handler(request, session)
    
    result = asyncio.run(run_test())
    print(result)