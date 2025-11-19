"""
Handler for retrieving paginated list of sites associated with an organization.
Returns all sites that the organization can manage with comprehensive details.
"""

import logging
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, func, desc, asc, or_
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.utils.pagination import get_pagination_dict
from common.utils.config_settings import get_settings
from common.sqlalchemy_models.user.org import Organization
from common.sqlalchemy_models.sites.site import (
    KitsaSite, 
    OrganizationSiteAssociation, 
    KitsaSiteNameLocation,
    SiteMedia
)
from common.sqlalchemy_models.sites.enums import MediaType
from common.sqlalchemy_models.sites.metrics import SiteStatistics

logger = logging.getLogger(__name__)


class OrgSitesListRequest(BaseModel):
    """Request model for retrieving organization's sites list with pagination"""
    profile_id: str = Field(..., description="Profile ID of the organization")
    
    # Pagination
    page: int = Field(0, ge=0, description="Page number (0-based)")
    limit: int = Field(20, ge=1, le=100, description="Number of items per page")
    
    # Sorting
    sort_by: str = Field("name", description="Field to sort by")
    sort_dir: str = Field("asc", description="Sort direction (asc or desc)")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "profile_id": "example-org-profile-id",
                "page": 0,
                "limit": 20,
                "sort_by": "name",
                "sort_dir": "asc"
            }
        }
    }


async def handler(request: OrgSitesListRequest, db: DBSession):
    """
    Get paginated list of sites for an organization.
    Returns simplified site card information for display.
    """
    try:
        settings = get_settings()
        
        # 1. First, get the organization to validate it exists
        org_query = select(Organization).where(Organization.profile_id == request.profile_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Organization with profile_id {request.profile_id} not found",
                data=None
            )
        
        org_id = org.id
        
        # 2. Build base query for sites with primary location data only
        base_query = select(
            KitsaSite.id,
            KitsaSite.kitsa_id,
            KitsaSite.profile_id,
            KitsaSiteNameLocation.name,
            KitsaSiteNameLocation.city,
            KitsaSiteNameLocation.state,
            KitsaSiteNameLocation.zip,
            KitsaSiteNameLocation.latitude,
            KitsaSiteNameLocation.longitude,
            SiteMedia.url.label('primary_photo_url')
        ).join(
            OrganizationSiteAssociation,
            OrganizationSiteAssociation.site_id == KitsaSite.id
        ).outerjoin(
            KitsaSiteNameLocation,
            and_(
                KitsaSite.id == KitsaSiteNameLocation.site_id,
                KitsaSiteNameLocation.is_primary == True
            )
        ).outerjoin(
            SiteMedia,
            and_(
                SiteMedia.site_id == KitsaSite.id,
                SiteMedia.is_primary == True,
                SiteMedia.media_type == MediaType.PHOTO
            )
        ).where(
            OrganizationSiteAssociation.org_id == org_id
        )
        
        # 3. Get total count for pagination
        count_query = select(func.count(func.distinct(KitsaSite.id))).select_from(
            KitsaSite
        ).join(
            OrganizationSiteAssociation,
            OrganizationSiteAssociation.site_id == KitsaSite.id
        ).where(
            OrganizationSiteAssociation.org_id == org_id
        )
        count_result = await db.execute(count_query)
        total_count = count_result.scalar() or 0
        
        # 4. Apply sorting
        if request.sort_by == "name":
            if request.sort_dir.lower() == "desc":
                base_query = base_query.order_by(desc(KitsaSiteNameLocation.name))
            else:
                base_query = base_query.order_by(asc(KitsaSiteNameLocation.name))
        else:
            # Sort by site fields directly
            sort_column = getattr(KitsaSite, request.sort_by, KitsaSite.id)
            if request.sort_dir.lower() == "desc":
                base_query = base_query.order_by(desc(sort_column))
            else:
                base_query = base_query.order_by(asc(sort_column))
        
        # 5. Apply pagination
        offset = request.page * request.limit
        base_query = base_query.offset(offset).limit(request.limit)
        
        # 6. Execute query to get site IDs and basic info
        sites_result = await db.execute(base_query)
        site_rows = sites_result.all()
        
        if not site_rows:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No sites found for this organization",
                data={
                    "org_id": org_id,
                    "org_profile_id": request.profile_id,
                    "sites": [],
                    "pagination": get_pagination_dict(
                        total_count=total_count,
                        page=request.page,
                        limit=request.limit
                    )
                }
            )
        
        site_ids = [row.id for row in site_rows]
        
        # 7. Batch fetch statistics for all sites
        stats_map = {}
        
        # Fetch statistics
        stats_q = select(SiteStatistics).where(SiteStatistics.site_id.in_(site_ids))
        stats = (await db.execute(stats_q)).scalars().all()
        for s in stats:
            stats_map[s.site_id] = s
        
        # 8. Build response data
        sites_data = []
        for site_row in site_rows:
            site_stats = stats_map.get(site_row.id)
            
            site_dict = {
                "id": site_row.id,
                "kitsa_id": site_row.kitsa_id,
                "profile_id": site_row.profile_id,
                "name": site_row.name,
                "city": site_row.city,
                "state": site_row.state,
                "zip": site_row.zip,
                "latitude": float(site_row.latitude) if site_row.latitude else None,
                "longitude": float(site_row.longitude) if site_row.longitude else None,
                "primary_photo_url": (
                    settings.s3_key_to_datastore_url(site_row.primary_photo_url)
                    if site_row.primary_photo_url else None
                ),
                "statistics": {
                    "recruiting_trials_count": site_stats.recruiting_trials_count if site_stats else 0,
                    "total_trials_count": site_stats.total_trials_count if site_stats else 0,
                    "unique_sponsors_count": site_stats.unique_sponsors_count if site_stats else 0,
                    "unique_conditions_count": site_stats.unique_conditions_count if site_stats else 0,
                },
            }
            sites_data.append(site_dict)
        
        # 9. Build pagination metadata
        pagination = get_pagination_dict(
            total_count=total_count,
            page=request.page,
            limit=request.limit
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization sites retrieved successfully",
            data={
                "org_id": org_id,
                "org_profile_id": request.profile_id,
                "org_name": org.name,
                "sites": sites_data,
                "pagination": pagination
            }
        )
        
    except Exception as e:
        logger.error(f"Error retrieving organization sites: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving organization sites: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test retrieval
    request = OrgSitesListRequest(
        profile_id="kitsa",
        page=0,
        limit=20,
        sort_by="name",
        sort_dir="asc"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
