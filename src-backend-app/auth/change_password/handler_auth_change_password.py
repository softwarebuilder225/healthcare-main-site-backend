import logging
from fastapi import HTTPException, status
from pydantic import BaseModel
from passlib.context import CryptContext
from sqlalchemy import select

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.models.db_models import User

# Set up logging
logger = logging.getLogger(__name__)

# Create password context for hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Define request model
class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

async def handler(password_data: ChangePasswordRequest, user_id: int, db: DBSession):
    """
    Change a user's password after verifying the current password
    """
    try:
        # Fetch the user by ID
        result = await db.execute(select(User).filter(User.id == user_id))
        user = result.scalars().first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Verify the current password
        if not pwd_context.verify(password_data.current_password, user.hashed_password):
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
        
        # Hash the new password and update
        hashed_password = pwd_context.hash(password_data.new_password)
        user.hashed_password = hashed_password
        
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
        current_password="existing_password",
        new_password="new_password123"
    )
    
    result = test_handler(handler, request, user_id=1, stage='dev')
    print(result)