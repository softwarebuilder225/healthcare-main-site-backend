import logging
from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User
from common.sqlalchemy_models.user.org import Organization, OrganizationMember

logger = logging.getLogger(__name__)


class UserPublicOrgsRequest(BaseModel):
    profile_id: Optional[str] = Field(None, description="User profile_id (URL slug)")


async def handler(request: UserPublicOrgsRequest, db: DBSession):
    """
    Return publicly-visible org memberships for a user profile.
    Only memberships with is_public=True are returned.
    """
    try:
        user_result = await db.execute(
            select(User).where(User.profile_id == request.profile_id)
        )
        user = user_result.scalars().first()
        if not user:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="User not found",
                data=None,
            )

        org_result = await db.execute(
            select(Organization, OrganizationMember.role, OrganizationMember.is_active)
            .join(
                OrganizationMember,
                and_(
                    OrganizationMember.org_id == Organization.id,
                    OrganizationMember.user_id == user.id,
                    OrganizationMember.is_public == True,
                ),
            )
        )
        rows = org_result.all()

        orgs = [
            {
                "id": org.id,
                "org_uq_id": org.org_uq_id,
                "profile_id": org.profile_id,
                "name": org.name,
                "logo_url": org.logo_url,
                "role": role.value,
                "is_active": is_active,
                "is_public": True,
            }
            for org, role, is_active in rows
        ]

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Public org memberships retrieved successfully",
            data={"orgs": orgs},
        )

    except SQLAlchemyError as dbe:
        logger.error(f"DB error fetching public orgs: {dbe}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred",
            data=None,
        )
    except Exception as e:
        logger.error(f"Unexpected error fetching public orgs: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred",
            data=None,
        )
