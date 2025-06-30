import logging
from fastapi import HTTPException, status
from pydantic import BaseModel
from passlib.context import CryptContext
from sqlalchemy import select

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User

# Set up logging
logger = logging.getLogger(__name__)

# Create password context for hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Define request model
class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str
    user_id: int = None

async def handler(password_data: ChangePasswordRequest, db: DBSession):
    """
    Change a user's password after verifying the current password
    """
    try:
        # Fetch the user by ID
        result = await db.execute(select(User).filter(User.id == password_data.user_id))
        user = result.scalars().first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Verify the current password
        if not pwd_context.verify(password_data.current_password, user.password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Current password is incorrect"
            )
        
        # Password complexity checks can be added here
        if len(password_data.new_password) < 8:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must be at least 8 characters long"
            )

        # Additional password complexity checks (optional)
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
        
        # Check for special characters
        special_chars = "!@#$%^&*()_+-=[]{}|;:,.<>?"
        if not any(c in special_chars for c in password_data.new_password):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must contain at least one special character (!@#$%^&*()_+-=[]{}|;:,.<>?)"
            )
        

        # Hash the new password and update
        hashed_password = pwd_context.hash(password_data.new_password)
        user.password = hashed_password
        
        # Save changes
        await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Password changed successfully",
            data={}
        )
        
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
        user_id=2,
        current_password="new_password123",
        new_password="xxxxx"
    )
    
    result = test_handler(handler, request, stage='stg')
    print(result)