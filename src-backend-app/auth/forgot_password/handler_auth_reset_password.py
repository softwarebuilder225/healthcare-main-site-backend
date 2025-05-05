import logging
from fastapi import HTTPException, status
from pydantic import BaseModel, EmailStr, constr
from passlib.context import CryptContext
from datetime import datetime, timezone
from sqlalchemy.future import select

from common.db.dependencies             import DBSession
from common.models.api_models           import StandardResponse, ResponseStatus
from common.auth.auth_service           import get_user_by_email
from common.sqlalchemy_models.user.user import User, PasswordResetToken

# Set up logging
logger = logging.getLogger(__name__)

# Create password context for hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Define request model - requiring a password of at least 8 characters
class ResetPasswordRequest(BaseModel):
    email: EmailStr
    token: str
    new_password: constr(min_length=8)

async def handler(request_data: ResetPasswordRequest, db: DBSession):
    """
    Reset user password using valid token
    """
    try:
        # Get user by email
        user = await get_user_by_email(db, request_data.email)
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid email or token"
            )
        
        now = datetime.now(timezone.utc)
        
        # Query for token
        query = select(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.token == request_data.token,
            PasswordResetToken.expires_at > now
        )
        result = await db.execute(query)
        token_record = result.scalars().first()
        
        # Check if token exists and is valid
        if not token_record:
            # Also delete any expired tokens
            expired_query = select(PasswordResetToken).where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.expires_at <= now
            )
            expired_result = await db.execute(expired_query)
            expired_tokens = expired_result.scalars().all()
            
            for expired_token in expired_tokens:
                await db.delete(expired_token)
            
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired token"
            )
        
        # Hash the new password
        hashed_password = pwd_context.hash(request_data.new_password)
        
        # Update user password
        user.password = hashed_password
        db.add(user)
        
        # Delete used token
        await db.delete(token_record)
        await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Password has been reset successfully",
            data={
                "email": user.email
            }
        )
        
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
            
        logger.error(f"Password reset error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing your request"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = ResetPasswordRequest(
        email="rohit@kitsa.ai",
        token="gATDaeRcZY845-WAiQ_376fxIdHNDB4Rc3R-cJsqG5k",
        new_password="newPassword123"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)