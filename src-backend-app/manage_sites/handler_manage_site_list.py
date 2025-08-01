import logging
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select, func, or_, and_
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation, OrganizationSiteAssociation
from common.sqlalchemy_models.sites.metrics import SiteStatistics
from common.sqlalchemy_models.user.saved_sites import UserSavedSite
from common.utils.pagination import get_pagination_dict

# Set up logging
logger = logging.getLogger(__name__)


class GetOrgSitesForm(BaseModel):
    page: int = Field(0, ge=0, description="Page number (0-based indexing)")
    limit: int = Field(20, ge=1, le=100, description="Number of items per page")
    search: Optional[str] = Field(None, description="Search in site name, address, or organization notes")
    city: Optional[str] = Field(None, description="Filter by city")
    state: Optional[str] = Field(None, description="Filter by state")
    country: Optional[str] = Field(None, description="Filter by country")

    org_id: Optional[int] = Field(default=None, description="Organization ID to get sites for")
    org_type: Optional[str] = Field(default=None, description="Organization Type to get sites for")
    user_id: Optional[int] = Field(default=None, description="User ID")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "org_id": 1,
                "page": 0,
                "limit": 20,
                "search": "cancer research",
                "city": "San Francisco",
                "state": "CA",
                "country": "USA"
            }
        }
    }


async def handler(form: GetOrgSitesForm, db: DBSession):
    """
    Get all sites for an organization with pagination and basic filtering
    
    Args:
        form (GetOrgSitesForm): Form containing org_id, pagination, and filter parameters
        db (DBSession): Database session
        user_id (Optional[int]): User ID for saved site information
    """
    try:
        org_id = form.org_id
        page = form.page
        limit = form.limit
        
        # Build base query for organization sites
        base_fields = [
            OrganizationSiteAssociation.id.label('association_id'),
            OrganizationSiteAssociation.tags.label('org_tags'),
            OrganizationSiteAssociation.notes.label('org_notes'),
            KitsaSite.id,
            KitsaSite.kitsa_id,
            KitsaSite.profile_id,
            KitsaSite.website_url,
            KitsaSite.phone,
            KitsaSite.email,
            KitsaSiteNameLocation.name,
            KitsaSiteNameLocation.address,
            KitsaSiteNameLocation.city,
            KitsaSiteNameLocation.state,
            KitsaSiteNameLocation.zip,
            KitsaSiteNameLocation.country,
            KitsaSiteNameLocation.latitude,
            KitsaSiteNameLocation.longitude,
            # Include statistics
            SiteStatistics.recruiting_trials_count,
            SiteStatistics.unique_sponsors_count,
            SiteStatistics.unique_conditions_count,
            SiteStatistics.total_trials_count,
            SiteStatistics.all_conditions,
            SiteStatistics.all_sponsors,
        ]
        
        # Add saved site info if user_id provided
        base_fields.append(
            func.bool(UserSavedSite.id != None).label("is_saved")
        )
        
        base_query = (
            select(*base_fields)
            .select_from(OrganizationSiteAssociation)
            .join(KitsaSite, OrganizationSiteAssociation.site_id == KitsaSite.id)
            .join(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
            .outerjoin(SiteStatistics, KitsaSite.id == SiteStatistics.site_id)
            .outerjoin(
                UserSavedSite,
                and_(
                    UserSavedSite.site_id == KitsaSite.id,
                    UserSavedSite.user_id == form.user_id
                )
            )
            .where(OrganizationSiteAssociation.org_id == org_id)
        )
        
        # Apply filters
        if form.search:
            search_term = f"%{form.search.lower()}%"
            base_query = base_query.filter(
                or_(
                    func.lower(KitsaSiteNameLocation.name).like(search_term),
                    func.lower(KitsaSiteNameLocation.address).like(search_term),
                    func.lower(OrganizationSiteAssociation.notes).like(search_term)
                )
            )
        
        if form.city:
            base_query = base_query.filter(
                func.lower(KitsaSiteNameLocation.city) == func.lower(form.city)
            )
            
        if form.state:
            base_query = base_query.filter(
                func.lower(KitsaSiteNameLocation.state) == func.lower(form.state)
            )
            
        if form.country:
            base_query = base_query.filter(
                func.lower(KitsaSiteNameLocation.country) == func.lower(form.country)
            )
        
        # Count total results for pagination
        count_query = select(func.count()).select_from(
            base_query.subquery()
        )
        count_result = await db.execute(count_query)
        total_count = count_result.scalar()
        
        # Apply sorting and pagination
        final_query = (
            base_query
            .order_by(KitsaSiteNameLocation.name)
            .offset(page * limit)
            .limit(limit)
        )
        
        # Execute query
        result = await db.execute(final_query)
        org_sites = result.all()
        
        # Format the response
        sites_data = []
        for site_result in org_sites:
            site_data = {
                "id": site_result.id,
                "kitsa_id": site_result.kitsa_id,
                "profile_id": site_result.profile_id,
                "website_url": site_result.website_url,
                "phone": site_result.phone,
                "email": site_result.email,
                "location": {
                    "name": site_result.name,
                    "address": site_result.address,
                    "city": site_result.city,
                    "state": site_result.state,
                    "zip": site_result.zip,
                    "country": site_result.country,
                    "latitude": float(site_result.latitude) if site_result.latitude else None,
                    "longitude": float(site_result.longitude) if site_result.longitude else None,
                },
                "statistics": {
                    "recruiting_trials_count": site_result.recruiting_trials_count or 0,
                    "total_trials_count": site_result.total_trials_count or 0,
                    "unique_sponsors_count": site_result.unique_sponsors_count or 0,
                    "unique_conditions_count": site_result.unique_conditions_count or 0,
                    "conditions": site_result.all_conditions or [],
                    "sponsors": site_result.all_sponsors or [],
                },
                "organization_association": {
                    "id": site_result.association_id,
                    "tags": site_result.org_tags or [],
                    "notes": site_result.org_notes
                },
                "is_saved": bool(site_result.is_saved)
            }
            
            sites_data.append(site_data)
        
        # Get pagination metadata
        pagination = get_pagination_dict(
            total_count=total_count,
            page=page,
            limit=limit
        )
        
        # Return response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Organization sites retrieved successfully",
            data={
                "sites": sites_data,
                "pagination": pagination
            }
        )
        
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving organization sites: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while processing your request"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error retrieving organization sites: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing your request"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetOrgSitesForm(
        org_id=3,
        user_id=1,
        page=0, 
        limit=5,
        # search="cancer research",
        # state="CA"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
