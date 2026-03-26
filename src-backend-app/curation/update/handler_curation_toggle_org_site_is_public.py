import logging
from typing import Optional
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import update, select, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import OrganizationSiteAssociation, KitsaSite


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class ToggleOrgSiteIsPublicForm(BaseModel):
    """Request model for toggling is_public on an org-site association.
    Provide either site_id or profile_id to identify the site.
    """
    org_id: int = Field(..., description="ID of the organization")
    site_id: Optional[int] = Field(None, description="ID of the site (use this or profile_id)")
    profile_id: Optional[str] = Field(None, description="Profile ID of the site (use this or site_id)")
    is_public: bool = Field(..., description="Whether the association should be publicly visible")

    @model_validator(mode='after')
    def require_site_identifier(self):
        if self.site_id is None and self.profile_id is None:
            raise ValueError("Either site_id or profile_id must be provided")
        return self

    model_config = {
        "json_schema_extra": {
            "example": {
                "org_id": 1,
                "site_id": 123,
                "is_public": True
            }
        }
    }


class ToggleOrgSiteIsPublicResponse(BaseModel):
    """Response model for toggling is_public"""
    org_id: int = Field(..., description="Organization ID")
    site_id: int = Field(..., description="Site ID")
    is_public: bool = Field(..., description="Updated is_public value")


async def handler(form: ToggleOrgSiteIsPublicForm, db: DBSession):
    """Toggle the is_public flag on an org-site association"""
    try:
        site_id = form.site_id

        # Resolve profile_id to site_id if needed
        if site_id is None:
            result = await db.execute(
                select(KitsaSite.id).where(KitsaSite.profile_id == form.profile_id)
            )
            site_id = result.scalar_one_or_none()
            if site_id is None:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Site with profile_id '{form.profile_id}' not found",
                    data=None
                )

        result = await db.execute(
            update(OrganizationSiteAssociation)
            .where(
                and_(
                    OrganizationSiteAssociation.org_id == form.org_id,
                    OrganizationSiteAssociation.site_id == site_id
                )
            )
            .values(is_public=form.is_public)
        )

        if result.rowcount == 0:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"No association found for org_id={form.org_id} and site_id={site_id}",
                data=None
            )

        await db.commit()

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="is_public updated successfully",
            data=ToggleOrgSiteIsPublicResponse(
                org_id=form.org_id,
                site_id=site_id,
                is_public=form.is_public
            ).model_dump()
        )

    except Exception as e:
        await db.rollback()
        logger.error(f"Error toggling is_public for org_id={form.org_id}: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Failed to update is_public: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = ToggleOrgSiteIsPublicForm(
        org_id=1,
        site_id=123,
        is_public=True
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
