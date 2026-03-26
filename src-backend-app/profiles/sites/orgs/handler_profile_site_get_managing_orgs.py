import logging
from typing import List, Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, func, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.sites.site import KitsaSite, OrganizationSiteAssociation
from common.sqlalchemy_models.user.org import Organization, OrganizationContact


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class SiteManagingOrgsRequest(BaseModel):
    """Request model for retrieving organizations managing a site"""
    profile_id: str = Field(..., description="Profile ID of the site")
    page: int = Field(0, ge=0, description="Page number (0-based indexing)")
    limit: int = Field(20, ge=1, le=100, description="Number of items per page")
    public_only: bool = Field(True, description="If True, only return associations where is_public=True")

    model_config = {
        "json_schema_extra": {
            "example": {
                "profile_id": "mayo-clinic-rochester-mn",
                "page": 0,
                "limit": 20,
                "public_only": True
            }
        }
    }


class ManagingOrgResponse(BaseModel):
    """Response model for a single managing organization"""
    org_id: int
    profile_id: str
    org_uq_id: str
    org_type: str
    name: str
    description: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    profile_photo_thumbnail_url: Optional[str] = None
    website_url: Optional[str] = None
    # Association metadata
    tags: List[str] = Field(default_factory=list)
    notes: Optional[str] = None
    is_public: bool = True


async def handler(request: SiteManagingOrgsRequest, db: DBSession):
    """Get paginated list of organizations managing a site"""
    try:
        # Resolve profile_id to site_id
        site_result = await db.execute(
            select(KitsaSite.id).where(KitsaSite.profile_id == request.profile_id)
        )
        site_id = site_result.scalar_one_or_none()

        if not site_id:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site with profile_id '{request.profile_id}' not found",
                data=None
            )

        # Base filter conditions
        conditions = [OrganizationSiteAssociation.site_id == site_id]
        if request.public_only:
            conditions.append(OrganizationSiteAssociation.is_public == True)

        # Count total
        count_query = (
            select(func.count())
            .select_from(OrganizationSiteAssociation)
            .join(Organization, Organization.id == OrganizationSiteAssociation.org_id)
            .where(and_(*conditions))
        )
        total_count = (await db.execute(count_query)).scalar_one()

        # Fetch paginated orgs with association data
        offset = request.page * request.limit
        query = (
            select(
                Organization.id,
                Organization.profile_id,
                Organization.org_uq_id,
                Organization.org_type,
                Organization.name,
                Organization.description,
                Organization.city,
                Organization.state,
                Organization.country,
                Organization.profile_photo_thumbnail_url,
                OrganizationContact.website_url,
                OrganizationSiteAssociation.tags,
                OrganizationSiteAssociation.notes,
                OrganizationSiteAssociation.is_public
            )
            .join(Organization, Organization.id == OrganizationSiteAssociation.org_id)
            .outerjoin(OrganizationContact, OrganizationContact.org_id == Organization.id)
            .where(and_(*conditions))
            .order_by(Organization.name.asc())
            .offset(offset)
            .limit(request.limit)
        )
        rows = (await db.execute(query)).fetchall()

        orgs = [
            ManagingOrgResponse(
                org_id=row.id,
                profile_id=row.profile_id,
                org_uq_id=row.org_uq_id,
                org_type=row.org_type.value,
                name=row.name,
                description=row.description,
                city=row.city,
                state=row.state,
                country=row.country,
                profile_photo_thumbnail_url=row.profile_photo_thumbnail_url,
                website_url=row.website_url,
                tags=row.tags or [],
                notes=row.notes,
                is_public=row.is_public
            )
            for row in rows
        ]

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Managing organizations retrieved successfully",
            data={
                "orgs": [org.model_dump() for org in orgs],
                "pagination": get_pagination_dict(
                    total_count=total_count,
                    page=request.page,
                    limit=request.limit
                )
            }
        )

    except Exception as e:
        logger.error(f"Error retrieving managing orgs for site '{request.profile_id}': {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving managing organizations: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = SiteManagingOrgsRequest(
        profile_id="mayo-clinic-rochester-mn",
        page=0,
        limit=20,
        public_only=True
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
