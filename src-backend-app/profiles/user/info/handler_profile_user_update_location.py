import logging
from typing import Optional
from pydantic import BaseModel, Field, field_validator
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User, UserContact
from common.utils.util_user_permissions import check_kitsa_admin_superadmin

logger = logging.getLogger(__name__)


class UpdateUserLocationForm(BaseModel):
    """User location/contact update request model"""
    phone_primary   : Optional[str] = Field(None, max_length=50,  description="Primary phone number")
    address_line1   : Optional[str] = Field(None, max_length=255, description="Address line 1")
    address_line2   : Optional[str] = Field(None, max_length=255, description="Address line 2")
    city            : Optional[str] = Field(None, max_length=100, description="City")
    state           : Optional[str] = Field(None, max_length=100, description="State/Province")
    postal_code     : Optional[str] = Field(None, max_length=20,  description="Postal/ZIP code")
    country         : Optional[str] = Field(None, max_length=3,   description="ISO 3166-1 alpha-3 country code (e.g. USA, CAN)")

    # System fields – set by the route handler
    user_id     : Optional[int] = Field(None, description="User ID of the caller - Added by system")
    profile_id  : Optional[str] = Field(None, description="Profile ID - Added by system")

    @field_validator('country')
    @classmethod
    def validate_country_code(cls, v):
        if v is None:
            return v
        v = v.upper()
        if len(v) != 3 or not v.isalpha():
            raise ValueError("Country must be a valid ISO 3166-1 alpha-3 code (3 letters, e.g. USA)")
        return v

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "phone_primary": "+14155550100",
                "address_line1": "123 Research Drive",
                "address_line2": "Suite 400",
                "city": "San Francisco",
                "state": "CA",
                "postal_code": "94105",
                "country": "USA"
            }
        }
    }


async def handler(location_data: UpdateUserLocationForm, db: DBSession):
    """Update user location and contact information."""
    try:
        user_id = location_data.user_id
        profile_id = location_data.profile_id

        # 1. Resolve the target user
        user_query = select(User).where(User.profile_id == profile_id)
        user_result = await db.execute(user_query)
        user = user_result.scalars().first()

        if not user:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"User with profile_id '{profile_id}' not found",
                data=None
            )

        # 2. Permission check – owner or Kitsa admin
        is_kitsa_admin = await check_kitsa_admin_superadmin(user_id, db)
        if not is_kitsa_admin and user_id != user.id:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="You don't have permission to update this user's location",
                data=None
            )

        # 3. Build update dict
        contact_data: dict = {}
        for field in ["phone_primary", "address_line1", "address_line2",
                      "city", "state", "postal_code", "country"]:
            val = getattr(location_data, field)
            if val is not None:
                contact_data[field] = val

        if not contact_data:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No location data provided to update",
                data={"user_id": user.id}
            )

        # 4. Apply updates – upsert UserContact
        contact_result = await db.execute(
            select(UserContact).where(UserContact.user_id == user.id)
        )
        existing_contact = contact_result.scalars().first()

        if existing_contact:
            await db.execute(
                update(UserContact).where(UserContact.user_id == user.id).values(**contact_data)
            )
        else:
            contact_data["user_id"] = user.id
            db.add(UserContact(**contact_data))

        await db.commit()

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="User location updated successfully",
            data={"user_id": user.id, "profile_id": user.profile_id}
        )

    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating user location: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating user location"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating user location: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred updating user location"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    form = UpdateUserLocationForm(user_id=1, profile_id="john-doe", city="San Francisco", state="CA", country="USA")
    result = test_handler(handler, form, stage='dev')
    print(result)
