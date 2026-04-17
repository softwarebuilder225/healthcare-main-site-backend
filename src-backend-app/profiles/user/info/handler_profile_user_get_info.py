import logging
from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User, UserProfile, UserContact
from common.sqlalchemy_models.user.org import Organization, OrganizationMember
from sqlalchemy import and_
from common.utils.config_settings import get_settings
from common.utils.util_user_permissions import check_kitsa_admin_superadmin

logger = logging.getLogger(__name__)
settings = get_settings()


class UserDetailRequest(BaseModel):
    user_id:    Optional[int] = Field(None, description="User ID of the caller - Added by system")
    profile_id: Optional[str] = Field(None, description="User profile ID (URL slug)")

    model_config = {
        "json_schema_extra": {
            "example": {"profile_id": "john-doe-researcher"}
        }
    }


async def handler(request: UserDetailRequest, db: DBSession):
    """Get user profile information by profile_id or user_id."""
    try:
        user = None

        # Case 1: owner accessing their own data (user_id only, no profile_id)
        if request.user_id and not request.profile_id:
            result = await db.execute(select(User).where(User.id == request.user_id))
            user = result.scalars().first()
            if not user:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="User not found",
                    data=None
                )

        # Case 2 & 3: profile_id provided — resolve user from User.profile_id
        elif request.profile_id:
            result = await db.execute(select(User).where(User.profile_id == request.profile_id))
            user = result.scalars().first()
            if not user:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="User not found",
                    data=None
                )

        else:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Either user_id or profile_id must be provided",
                data=None
            )

        # Fetch profile row first so the visibility check can run before any DB writes.
        profile_result = await db.execute(select(UserProfile).where(UserProfile.user_id == user.id))
        profile = profile_result.scalars().first()

        # Enforce visibility: if the requester is not the owner, hide private profiles.
        # Return "not found" rather than "not visible" to avoid leaking existence.
        # QR generation intentionally placed AFTER this guard so that probing a private
        # profile never triggers a DB write.
        is_owner = request.user_id is not None and user.id == request.user_id
        if not is_owner:
            if not profile or not profile.is_profile_visible:
                is_admin = (
                    request.user_id is not None and
                    await check_kitsa_admin_superadmin(request.user_id, db)
                )
                if not is_admin:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message="User not found",
                        data=None
                    )

        # Generate QR code only after auth/visibility check passes.
        if not user.qr_code_url:
            from common.media.qrcode import generate_qr_code
            qr_code_url = await generate_qr_code(profile_type="user", profile_id=user.user_uq_id)
            user.qr_code_url = qr_code_url
            await db.commit()
        else:
            qr_code_url = user.qr_code_url

        contact_result = await db.execute(select(UserContact).where(UserContact.user_id == user.id))
        contact = contact_result.scalars().first()

        # Fetch public org memberships
        org_result = await db.execute(
            select(Organization, OrganizationMember.role, OrganizationMember.is_active)
            .join(
                OrganizationMember,
                and_(
                    OrganizationMember.org_id == Organization.id,
                    OrganizationMember.user_id == user.id,
                    OrganizationMember.is_public == True,
                )
            )
        )
        public_orgs = org_result.all()

        response_data = {
            "user_id":      user.id,
            "user_uq_id":   user.user_uq_id,
            "profile_id":   user.profile_id,
            "name":         user.name,
            "profile_photo_original_url": (
                settings.s3_key_to_datastore_url(user.profile_photo_original_url)
                if user.profile_photo_original_url else None
            ),
            "profile_photo_thumbnail_url": (
                settings.s3_key_to_datastore_url(user.profile_photo_thumbnail_url)
                if user.profile_photo_thumbnail_url else None
            ),
            "profile_photo_medium_url": (
                settings.s3_key_to_datastore_url(user.profile_photo_medium_url)
                if user.profile_photo_medium_url else None
            ),
            "qr_code_url": qr_code_url,
        }

        if profile:
            response_data.update({
                "date_of_birth":      profile.date_of_birth,
                "company_name":       profile.company_name,
                "is_profile_visible": profile.is_profile_visible,
            })

        if contact:
            response_data.update({
                "phone_primary":  contact.phone_primary,
                "address_line1":  contact.address_line1,
                "address_line2":  contact.address_line2,
                "city":           contact.city,
                "state":          contact.state,
                "postal_code":    contact.postal_code,
                "country":        contact.country,
            })

        response_data["associated_orgs"] = [
            {
                "id": org.id,
                "org_uq_id": org.org_uq_id,
                "name": org.name,
                "logo_url": org.logo_url,
                "role": role.value,
                "is_active": is_active,
                "is_public": True,
            }
            for org, role, is_active in public_orgs
        ]

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Profile retrieved successfully",
            data=response_data
        )

    except SQLAlchemyError as dbe:
        logger.error(f"Database error fetching user profile: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while retrieving user profile",
            data=None
        )
    except Exception as e:
        if isinstance(e, Exception) and hasattr(e, 'status_code'):
            raise
        logger.error(f"Unexpected error fetching user profile: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred retrieving user profile",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    result = test_handler(handler, UserDetailRequest(profile_id="john-doe-researcher"), stage='dev')
    print(result)
