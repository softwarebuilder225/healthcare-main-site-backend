import secrets
import logging
from fastapi            import HTTPException, status
from fastapi.responses  import JSONResponse
from pydantic           import BaseModel, EmailStr, field_validator
from passlib.context    import CryptContext
from typing             import Optional

from common.db.dependencies                 import DBSession

from common.models.api_models               import StandardResponse, ResponseStatus
from common.auth.jwt_utils                  import create_token_pair
from common.auth.config                     import TokenConstants
from common.auth.auth_service               import validate_password, verify_email_create_user, get_user_active_org_data
from common.utils.config_settings           import get_settings

# Set up logging
logger = logging.getLogger(__name__)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Define request model
class VerifyEmailRequest(BaseModel):
    email   : EmailStr
    token   : str
    password: Optional[str] = None
    device_fingerprint: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None

    @field_validator('password')
    @classmethod
    def validate_password_field(cls, v: str | None) -> str | None:
        """Pydantic V2 field validator for password field"""
        if v is not None:
            # Remove leading/trailing whitespace
            v = v.strip()
            if v:  # Only validate if password is provided and not empty after strip
                validate_password(v)
        return v

async def handler(verification_data: VerifyEmailRequest, db: DBSession):
    """
    Verify user's email with token
    """
    try:

        device_fingerprint = verification_data.device_fingerprint

        if verification_data.password:
            hashed_password = pwd_context.hash(verification_data.password)
            user = await verify_email_create_user(
                db=db,
                email=verification_data.email,
                token=verification_data.token,
                password=hashed_password
            )
        else:
            user = await verify_email_create_user(
                db=db,
                email=verification_data.email,
                token=verification_data.token
            )
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired verification token"
            )
            
        # Get user's active organization data for JWT token
        org_data = await get_user_active_org_data(db, user.id)
            
        # Create access and refresh tokens
        token_data = {
            "sub": str(user.id),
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
            ip_address=verification_data.ip_address,
            user_agent=verification_data.user_agent
        )

        logger.info(f"Email verified for user: {user.id}")

        # Create response with cookies
        response_data = {
            "status": "success",
            "message": "Email verified successfully",
            "data": {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer",
                "expires_at": int(access_expires.timestamp()),
                "refresh_expires_at": int(refresh_expires.timestamp()),
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "name": user.name,
                    "is_email_verified": True
                },
                "device_fingerprint": device_fingerprint
            }
        }
        
        response = JSONResponse(response_data)
        settings = get_settings()
        
        # Set access token cookie
        response.set_cookie(
            key="kitsa_access_token",
            value=access_token,
            httponly=True,
            secure=False if settings.RUN_LOCAL else True,
            samesite="lax",
            max_age=TokenConstants.ACCESS_TOKEN_EXPIRE_MINUTES * 60,  # Now uses config
            path="/",
            domain=None
        )
        
        # Set refresh token cookie
        response.set_cookie(
            key="kitsa_refresh_token",
            value=refresh_token,
            httponly=True,
            secure=False if settings.RUN_LOCAL else True,
            samesite="lax", 
            max_age=7 * 24 * 60 * 60,  # 7 days in seconds
            path="/",
            domain=None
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

    request = VerifyEmailRequest(
        email="rohit+3@kitsa.ai",
        token="XRqibE8ZmqKROifQatkpIjZUiERjeSCzirg4UMF2Ryc",
        password="TestPassword123",  # Optional, can be None
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
