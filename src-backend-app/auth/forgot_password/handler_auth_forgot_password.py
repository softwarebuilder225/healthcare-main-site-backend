import secrets
import logging
from fastapi import HTTPException, status
from pydantic import BaseModel, EmailStr
from datetime import datetime, timezone, timedelta
from sqlalchemy.future import select

from common.db.dependencies             import DBSession
from common.models.api_models           import StandardResponse, ResponseStatus
from common.auth.auth_service           import get_user_by_email, get_user_accounts
from common.sqlalchemy_models.user.user import User, PasswordResetToken
from common.auth.email_service          import EmailService

# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class ForgotPasswordRequest(BaseModel):
    email: EmailStr

async def handler(request_data: ForgotPasswordRequest, db: DBSession):
    """
    Generate and send password reset token to user's email
    """
    try:
        # Check if user exists with provided email
        user = await get_user_by_email(db, request_data.email)
        
        # Always return success even if email is not found (security best practice)
        # This prevents email enumeration attacks
        if not user:
            logger.info(f"Password reset requested for non-existent email: {request_data.email}")
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="If your email is registered, you will receive a password reset link"
            )

        # Get all OAuth accounts linked to this user
        user_accounts = await get_user_accounts(db, user.id)

        # Check user's authentication methods
        has_google_account = any(account.provider == 'google' for account in user_accounts)
        has_password = user.password is not None

        # Handle Google OAuth users who haven't set a password
        if has_google_account and not has_password:
            logger.info(f"Password reset requested for Google-only user without having password: {request_data.email}")

            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="You signed up with Google. Please use 'Sign in with Google' to access your account.",
            )
            
        # Generate secure token
        reset_token = secrets.token_urlsafe(32)
        
        # Set token expiration (24 hours)
        expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
        
        # Store token in database
        # Delete any existing tokens for this user
        query = select(PasswordResetToken).where(PasswordResetToken.user_id == user.id)
        result = await db.execute(query)
        existing_tokens = result.scalars().all()

        for token in existing_tokens:
            await db.delete(token)
        
        if existing_tokens:
            await db.commit()

        # Create new token
        new_token = PasswordResetToken(
            user_id=user.id,
            token=reset_token,
            expires_at=expires_at,
            created_at=datetime.now(timezone.utc)
        )
        db.add(new_token)
        await db.commit()
        
        # Send password reset email to user
        email_service = EmailService()
        await email_service.send_password_reset_email(
            email=user.email,
            name=user.name,
            token=reset_token
        )
        logger.info(f"Password reset email sent to: {user.email}")
        
        # For demo purposes, return the token in the response
        # In production, only return a success message without the token
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="If your email is registered, you will receive a password reset link",
        )
        
    except Exception as e:
        logger.error(f"Password reset error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing your request"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = ForgotPasswordRequest(
        email="rohit@kitsa.ai"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)