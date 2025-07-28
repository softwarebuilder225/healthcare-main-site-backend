import secrets
import logging
from fastapi            import HTTPException, status
from pydantic           import BaseModel, EmailStr
from passlib.context    import CryptContext
from typing             import Optional

from common.db.dependencies                 import DBSession

from common.models.api_models               import StandardResponse, ResponseStatus
from common.auth.jwt_utils                  import create_access_token
from common.auth.auth_service               import verify_email_create_user, create_session

# Set up logging
logger = logging.getLogger(__name__)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Define request model
class VerifyEmailRequest(BaseModel):
    email   : EmailStr
    token   : str
    password: Optional[str] = None

async def handler(verification_data: VerifyEmailRequest, db: DBSession):
    """
    Verify user's email with token
    """
    try:
        # Verify email
        if verification_data.password:
            user = await verify_email_create_user(
                db=db,
                email=verification_data.email,
                token=verification_data.token,
                password=pwd_context.hash(verification_data.password)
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
            
        # Create access token
        access_token, expires = await create_access_token(
            data={"sub": str(user.id), "verified": True}
        )
        
        # Create session
        session_token = secrets.token_urlsafe(32)
        await create_session(
            db=db,
            user_id=user.id,
            session_token=session_token,
            expires=expires
        )

        logger.info(f"Email verified for user: {user.id}")

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Email verified successfully",
            data={
                "access_token": access_token,
                "token_type": "bearer",
                "expires_at": int(expires.timestamp()),
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "name": user.name,
                    "is_email_verified": True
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
    from common.utils.utils_test import test_handler

    request = VerifyEmailRequest(
        email="rohit+3@kitsa.ai",
        token="XRqibE8ZmqKROifQatkpIjZUiERjeSCzirg4UMF2Ryc",
        password="TestPassword123",  # Optional, can be None
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
