import logging
from fastapi import HTTPException, status
from typing import Optional
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import OrganizationMember
from sqlalchemy.future import select
from sqlalchemy import and_
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)


class UpdateOrgProfileVisibilityForm(BaseModel):
    """Request body for updating org visibility on user's public profile"""
    user_id: Optional[int] = Field(None, description="Injected from auth context")
    org_id:  Optional[int] = Field(None, description="Injected from path parameter")
    is_public: bool = Field(..., description="Whether to show this org on the user's public profile")


async def handler(form: UpdateOrgProfileVisibilityForm, db: DBSession):
    """
    Toggle whether an org membership is shown on the user's public profile.

    Only the member themselves can change their own visibility flag; the org
    membership row must already exist.
    """
    if form.user_id is None or form.org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="user_id and org_id are required",
        )

    try:
        # Fetch the membership row
        result = await db.execute(
            select(OrganizationMember).where(
                and_(
                    OrganizationMember.org_id  == form.org_id,
                    OrganizationMember.user_id == form.user_id,
                )
            )
        )
        membership = result.scalars().first()

        if not membership:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization membership not found for this user",
            )

        membership.is_public = form.is_public
        await db.commit()
        await db.refresh(membership)

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization profile visibility updated successfully",
            data={
                "org_id":    membership.org_id,
                "user_id":   membership.user_id,
                "is_public": membership.is_public,
            },
        )

    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"DB error updating org profile visibility: {dbe}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating visibility",
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        await db.rollback()
        logger.error(f"Unexpected error updating org profile visibility: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while updating visibility",
        )
