import logging
import re
from pydantic import BaseModel, Field, field_validator
from typing import Optional
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User
from common.utils.util_user_permissions import check_kitsa_admin_superadmin
from common.cache.route_cache import invalidate_cache_for_entities


logger = logging.getLogger(__name__)


# Define update request model
class UpdateUserProfileIdForm(BaseModel):
    """User profile_id update request model"""
    profile_id: str = Field(..., min_length=1, max_length=255, description="User profile ID (URL slug)")

    @field_validator('profile_id')
    @classmethod
    def validate_profile_id(cls, v: str) -> str:
        """Validate that profile_id contains only alphanumeric characters, hyphens, and underscores"""
        if not re.match(r'^[a-zA-Z0-9_-]+$', v):
            raise ValueError(
                "Profile ID can only contain alphanumeric characters (a-z, A-Z, 0-9), hyphens (-), and underscores (_). "
                "Special characters and Unicode characters are not allowed."
            )
        return v

    # System fields - will be set by the route handler
    user_id             : Optional[int] = Field(None, description="User ID making the request - Added by system")
    current_profile_id  : Optional[str] = Field(None, description="Current Profile ID - Added by system")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "profile_id": "john-doe-researcher"
            }
        }
    }


async def handler(profile_data: UpdateUserProfileIdForm, db: DBSession):
    """
    Update profile_id for a user.
    Users can update their own profile_id.
    Kitsa admins/superadmins can update any user's profile_id.

    Note: profile_id must be unique across all users.
    """
    try:
        user_id = profile_data.user_id
        current_profile_id = profile_data.current_profile_id
        new_profile_id = profile_data.profile_id

        # 1. Check if user exists
        user_query = select(User).where(User.profile_id == current_profile_id)
        user_result = await db.execute(user_query)
        user = user_result.scalars().first()

        if not user:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"User profile with ID '{current_profile_id}' not found",
                data=None
            )

        # 2. Check if new profile_id is already in use by another user
        if new_profile_id != user.profile_id:
            existing_profile_query = select(User).where(User.profile_id == new_profile_id)
            existing_profile_result = await db.execute(existing_profile_query)
            existing_user = existing_profile_result.scalars().first()

            if existing_user:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Profile ID '{new_profile_id}' is already in use by another user",
                    data=None
                )

        # 3. Check permissions
        is_kitsa_admin = await check_kitsa_admin_superadmin(user_id, db)

        if not is_kitsa_admin:
            # Regular users can only update their own profile_id
            if user_id != user.id:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="You don't have permission to update another user's profile ID",
                    data=None
                )

        # 4. Update profile_id
        old_profile_id = user.profile_id

        update_stmt = update(User).where(
            User.id == user.id
        ).values(profile_id=new_profile_id)

        await db.execute(update_stmt)
        await db.commit()

        # 5. Fetch updated user
        updated_user_query = select(User).where(User.id == user.id)
        updated_user_result = await db.execute(updated_user_query)
        updated_user = updated_user_result.scalars().first()

        # Invalidate the QR redirect cache for this user — the old redirect entry
        # in Redis points to the old slug URL and must be evicted.
        try:
            await invalidate_cache_for_entities(
                keys=["profile/user/qr_redirect"],
                invalidation_params={"user_uq_id": updated_user.user_uq_id},
            )
        except Exception as cache_err:
            logger.warning(f"Cache invalidation error after slug update: {cache_err}")

        # 6. Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"User profile_id updated successfully from '{old_profile_id}' to '{new_profile_id}'",
            data={
                "user_id": user.id,
                "user_uq_id": updated_user.user_uq_id,
                "old_profile_id": old_profile_id,
                "new_profile_id": updated_user.profile_id
            }
        )

    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating user profile ID: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while updating user profile ID",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error updating user profile ID: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred while updating user profile ID",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = UpdateUserProfileIdForm(
        user_id=5,
        current_profile_id="old-profile-id",
        profile_id="john-doe-researcher"
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
