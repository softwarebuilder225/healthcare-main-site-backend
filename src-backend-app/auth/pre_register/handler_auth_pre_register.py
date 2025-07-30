import boto3
from botocore.exceptions import ClientError
import os
import logging
from pydantic import BaseModel, Field, EmailStr, field_validator
from typing import Optional, Dict
from fastapi import APIRouter, Depends, HTTPException, status
from passlib.context import CryptContext

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.auth.auth_service import validate_password, get_user_by_email, create_verification_token
from common.auth.email_service import EmailService


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# Set up logging
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# Define Pydantic model for PreRegisterRequest
class PreRegisterRequest(BaseModel):
    email: EmailStr
    password: str
    name: Optional[str] = None
    
    @field_validator('email')
    @classmethod  # This is required for field_validator
    def normalize_email_field(cls, v):
        return v.lower() if v else v
    
    @field_validator('password')
    @classmethod
    def validate_password_field(cls, v: str) -> str:
        """Validate password according to security requirements"""
        if v:
            # Strip whitespace and validate
            v = v.strip()
            if v:
                validate_password(v)
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Password cannot be empty"
                )
        return v


async def handler(user_data: PreRegisterRequest, db: DBSession):
    """
    First step of registration - verify email ownership
    """
    try:
        # Check if email is already in use by a verified account
        db_user = await get_user_by_email(db, email=user_data.email)
        if db_user and db_user.email_verified_dt:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered"
            )
        
        # Hash the password for secure storage
        hashed_password = pwd_context.hash(user_data.password)
        
        # Store details in the verification token
        user_info = {
            "name": user_data.name,
            "password": hashed_password,
        }
        
        # Create verification token with user data
        token = await create_verification_token(db, user_data.email, user_info)
        
        # Send verification email - track success
        email_sent = False
        email_service = EmailService()
        try:
            response = email_service.send_verification_email(user_data.email, token.token)
            email_sent = True
        except Exception as e:
            logger.error(f"Failed to send verification email: {e}")
            # Don't expose error to client but log it
        
        # Return standardized response with correct message
        if email_sent:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Verification email sent. Please verify your email to complete registration.",
                data={
                    "email": user_data.email,
                    "expires_in": "24 hours"  # Or calculate from token settings
                }
            )
        else:
            # Still report success since the user registration data is saved
            # But indicate that there was an issue with email delivery
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Registration initiated, but there was an issue sending the verification email. Please contact support.",
                data={
                    "email": user_data.email,
                    "expires_in": "24 hours",
                    "email_status": "delivery_failed"
                }
            )
    
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
            
        # Otherwise log it and convert to 500 error
        logger.error(f"Unexpected error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing your request"
        )
    
if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = PreRegisterRequest(
        email="ROHIT+3@kitsa.ai",
        password="xxxxxx",
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)