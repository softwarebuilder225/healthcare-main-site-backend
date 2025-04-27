import logging
from typing import Optional
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy import update
from datetime import datetime

from common.db.dependencies             import DBSession
from common.models.api_models           import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User  # Import your User model
# Import any other models related to user data

# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class UserDataDeletionForm(BaseModel):
    """User data deletion request model"""
    reason: Optional[str] = Field(None, description="Reason for data deletion")
    delete_all: bool = Field(False, description="Delete all user data completely")
    feedback: Optional[str] = Field(None, description="User feedback on service")

async def handler(deletion_data: UserDataDeletionForm, user_id: int, db: DBSession):
    """
    Process user data deletion request
    """
    try:
        # Check if user exists
        user_query = select(User).where(User.id == user_id)
        result = await db.execute(user_query)
        user = result.scalars().first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        deletion_requested_at = datetime.utcnow()
        
        # Mark for deletion (scheduled task will handle actual deletion)
        await db.execute(
            update(User)
            .where(User.id == user_id)
            .values(
                marked_for_deletion=True,
                deletion_requested_at=deletion_requested_at,
                deletion_reason=deletion_data.reason,
                deletion_feedback=deletion_data.feedback
            )
        )
        
        # If immediate deletion is requested, anonymize the data
        if deletion_data.delete_all:
            await anonymize_user_data(user_id, db)
        
        await db.commit()
        
        # Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Data deletion request processed successfully",
            data={
                "user_id": user_id,
                "delete_all": deletion_data.delete_all,
                "deletion_requested_at": deletion_requested_at.isoformat(),
                "data_retention_period_days": 30
            }
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error processing data deletion: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing your request"
        )

async def anonymize_user_data(user_id: int, db: DBSession):
    """Anonymize user's personal data"""
    await db.execute(
        update(User)
        .where(User.id == user_id)
        .values(
            email=f"deleted_{user_id}@example.com",
            full_name="Deleted User",
            display_name="Deleted User",
            bio=None,
            avatar_url=None,
            phone_number=None,
            # Add other fields to anonymize
        )
    )
    # Anonymize data in other related tables if needed

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    request = UserDataDeletionForm(
        reason="No longer using the service",
        delete_all=True,
        feedback="Great service but no longer needed"
    )
    result = test_handler(handler, request, user_id=1, stage='dev')
    print(result)