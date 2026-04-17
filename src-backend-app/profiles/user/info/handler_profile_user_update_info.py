import logging
from typing import Optional
from datetime import date
from pydantic import BaseModel, Field, field_validator
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User, UserProfile
from common.utils.util_user_permissions import check_kitsa_admin_superadmin

logger = logging.getLogger(__name__)


class UpdateUserInfoForm(BaseModel):
    """User basic information update request model"""
    name                : Optional[str]  = Field(None, max_length=255, description="User display name")
    date_of_birth       : Optional[date] = Field(None, description="Date of birth (must be 18+)")
    company_name        : Optional[str]  = Field(None, max_length=255, description="Company or organisation name")
    is_profile_visible  : Optional[bool] = Field(None, description="Whether the user profile is publicly visible")

    # System fields – set by the route handler
    user_id     : Optional[int] = Field(None, description="User ID of the caller - Added by system")
    profile_id  : Optional[str] = Field(None, description="Profile ID - Added by system")

    @field_validator('date_of_birth')
    @classmethod
    def validate_date_of_birth(cls, v):
        if v is None:
            return v
        if v > date.today():
            raise ValueError("Date of birth cannot be in the future")
        today = date.today()
        age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
        if age < 18:
            raise ValueError("User must be at least 18 years old")
        if age > 120:
            raise ValueError("Please enter a valid date of birth")
        return v

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "name": "Jane Doe",
                "date_of_birth": "1990-05-15",
                "company_name": "Kitsa Research",
                "is_profile_visible": True
            }
        }
    }


async def handler(info_data: UpdateUserInfoForm, db: DBSession):
    """Update user basic information (name, date_of_birth, company_name, visibility)."""
    try:
        user_id = info_data.user_id
        profile_id = info_data.profile_id

        # 1. Resolve the target user
        if profile_id:
            user_query = select(User).where(User.profile_id == profile_id)
        elif user_id:
            user_query = select(User).where(User.id == user_id)
        else:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Either profile_id or user_id must be provided",
                data=None
            )

        user_result = await db.execute(user_query)
        user = user_result.scalars().first()

        if not user:
            identifier = f"profile_id '{profile_id}'" if profile_id else f"user_id '{user_id}'"
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"User with {identifier} not found",
                data=None
            )

        # Populate profile_id on the form so the cache invalidation decorator can use it
        # to clear the profile_id-keyed cache entry (/{profile_id}/detail/info).
        info_data.profile_id = user.profile_id

        # 2. Permission check – owner or Kitsa admin
        is_kitsa_admin = await check_kitsa_admin_superadmin(user_id, db)
        if not is_kitsa_admin and user_id != user.id:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="You don't have permission to update this user's profile",
                data=None
            )

        # 3. Build update dicts
        user_data: dict = {}
        profile_data: dict = {}

        if info_data.name is not None:
            user_data["name"] = info_data.name
        if info_data.date_of_birth is not None:
            profile_data["date_of_birth"] = info_data.date_of_birth
        if info_data.company_name is not None:
            profile_data["company_name"] = info_data.company_name
        if info_data.is_profile_visible is not None:
            profile_data["is_profile_visible"] = info_data.is_profile_visible

        if not user_data and not profile_data:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No information provided to update",
                data={"user_id": user.id}
            )

        # 4. Apply updates
        if user_data:
            await db.execute(update(User).where(User.id == user.id).values(**user_data))

        if profile_data:
            profile_result = await db.execute(select(UserProfile).where(UserProfile.user_id == user.id))
            existing_profile = profile_result.scalars().first()
            if existing_profile:
                await db.execute(
                    update(UserProfile).where(UserProfile.user_id == user.id).values(**profile_data)
                )
            else:
                profile_data["user_id"] = user.id
                db.add(UserProfile(**profile_data))

        await db.commit()

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="User information updated successfully",
            data={"user_id": user.id, "profile_id": user.profile_id}
        )

    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating user info: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating user information"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating user info: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred updating user information"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    form = UpdateUserInfoForm(user_id=1, profile_id="john-doe", name="John Doe", is_profile_visible=True)
    result = test_handler(handler, form, stage='dev')
    print(result)
