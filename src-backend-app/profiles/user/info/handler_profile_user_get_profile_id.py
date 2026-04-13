import logging
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy import select
from fastapi import HTTPException, status

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User

logger = logging.getLogger(__name__)


class UserProfileIdRequest(BaseModel):
    """Request model for getting user profile ID"""
    user_id: int = Field(..., description="User ID to get profile ID for")

    model_config = {
        "json_schema_extra": {
            "example": {"user_id": 123}
        }
    }


class UserProfileIdResponse(BaseModel):
    """Response model for user profile ID"""
    user_id:    int = Field(..., description="The requested user ID")
    profile_id: str = Field(..., description="The user's profile ID")
    user_uq_id: str = Field(..., description="The user's unique ID")


async def handler(request: UserProfileIdRequest, db: DBSession):
    """Get user profile_id and user_uq_id from user_id."""
    try:
        query = select(
            User.id,
            User.profile_id,
            User.user_uq_id
        ).where(User.id == request.user_id)

        result = await db.execute(query)
        user_data = result.first()

        if not user_data:
            logger.warning(f"User not found for user_id: {request.user_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User not found for user_id: {request.user_id}"
            )

        response_data = UserProfileIdResponse(
            user_id=user_data.id,
            profile_id=user_data.profile_id,
            user_uq_id=user_data.user_uq_id
        )

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="User profile ID retrieved successfully",
            data=response_data.model_dump()
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving user profile ID: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error retrieving user profile ID"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    result = test_handler(handler, UserProfileIdRequest(user_id=1), stage='dev')
    print(result)
