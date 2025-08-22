import logging
import logging
from typing import Optional, List, Dict, Any
from fastapi import HTTPException, status
from sqlalchemy import select, func, or_, and_
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation, KitsaSiteContact, OrganizationSiteAssociation
from common.sqlalchemy_models.sites.metrics import SiteStatistics
from common.sqlalchemy_models.user.saved_sites import UserSavedSite
from common.utils.pagination import get_pagination_dict
from common.utils.site_filter_processor import SiteFilterProcessor

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class GetOrgSitesForm(BaseModel):
    page: int = Field(0, ge=0, description="Page number (0-based indexing)")
    limit: int = Field(20, ge=1, le=100, description="Number of items per page")
    
    # Organization site specific filters
    search: Optional[str] = Field(None, description="Search in site name, address, or organization notes")
    tags: Optional[List[str]] = Field(None, description="Filter by organization tags (finds records containing any of these tags)")
    
    # Location filters
    city: Optional[str] = Field(None, description="Filter by city")
    state: Optional[str] = Field(None, description="Filter by state")
    zip: Optional[str] = Field(None, description="Filter by ZIP code")
    country: Optional[str] = Field(None, description="Filter by country")
    
    # Trial-centric filters (same as saved sites)
    nlq: Optional[str] = Field(None, description="Natural language query for filtering sites")
    conditions: Optional[List[str]] = Field(None, description="List of medical conditions to filter by")
    sponsors: Optional[List[str]] = Field(None, description="List of sponsors to filter by")
    recruit_status: Optional[str] = Field(None, description="Trial recruitment status to filter by")
    facility_name: Optional[str] = Field(None, description="Filter by facility name (partial match)")
    nct_id: Optional[str] = Field(None, description="Filter by NCT ID (partial match)")

    org_id: Optional[int] = Field(default=None, description="Organization ID to get sites for")
    user_id: Optional[int] = Field(default=None, description="User ID")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "org_id": 1,
                "page": 0,
                "limit": 20,
                "search": "cancer research",
                "tags": ["high-priority", "oncology"],
                "city": "San Francisco",
                "state": "CA",
                "country": "USA",
                "nlq": "find breast cancer trials from Pfizer",
                "conditions": ["breast cancer"],
                "sponsors": ["Pfizer"],
                "recruit_status": "RECRUITING",
                "facility_name": "Mayo Clinic",
                "nct_id": "NCT04567890"
            }
        }
    }


class OrgSiteFilter:
    """Helper class to apply organization-specific site filters"""
    
    def __init__(self, db: DBSession):
        self.db = db
    
    async def apply_org_site_filters(self, query, filters: Dict[str, Any]):
        """Apply organization-specific filters (search and tags)"""
        if not filters:
            return query
            
        # Apply search filter - search in site name, address, or organization notes
        if search := filters.get("search"):
            search_term = f"%{search.lower()}%"
            query = query.filter(
                or_(
                    func.lower(KitsaSiteNameLocation.name).like(search_term),
                    func.lower(KitsaSiteNameLocation.address).like(search_term),
                    func.lower(OrganizationSiteAssociation.notes).like(search_term)
                )
            )
        
        # Apply tags filter - find records that contain any of the specified tags
        if tags := filters.get("tags"):
            if isinstance(tags, list) and tags:
                # Create OR conditions for each tag using simple array-to-string conversion
                tag_conditions = []
                for tag in tags:
                    # Convert array to delimited string and check for exact matches
                    # Use a unique delimiter to avoid partial matches
                    tag_conditions.append(
                        func.array_to_string(OrganizationSiteAssociation.tags, '§§§').ilike(f'%{tag}%')
                    )
                
                # Use OR to find records that match any of the specified tags
                if tag_conditions:
                    query = query.filter(or_(*tag_conditions))
            
        return query


async def handler(form: GetOrgSitesForm, db: DBSession):
    """
    Get all sites for an organization with pagination and advanced filtering
    
    Args:
        form (GetOrgSitesForm): Form containing org_id, pagination, and filter parameters
        db (DBSession): Database session
    """
    try:
        org_id = form.org_id
        page = form.page
        limit = form.limit
        
        # Build filters dictionary from form fields
        filters = {}
        if form.search:
            filters["search"] = form.search
        if form.tags:
            filters["tags"] = form.tags
        if form.nlq:
            filters["nlq"] = form.nlq
        if form.conditions:
            filters["conditions"] = form.conditions
        if form.sponsors:
            filters["sponsors"] = form.sponsors
        if form.recruit_status:
            filters["recruit_status"] = form.recruit_status
        if form.state:
            filters["state"] = form.state
        if form.city:
            filters["city"] = form.city
        if form.zip:
            filters["zip"] = form.zip
        if form.country:
            filters["country"] = form.country
        if form.facility_name:
            filters["facility_name"] = form.facility_name
        if form.nct_id:
            filters["nct_id"] = form.nct_id
        
        # Create filter processor for trial-centric filters
        site_filter_processor = SiteFilterProcessor(db)
        org_filter_processor = OrgSiteFilter(db)
        
        # Process trial-centric filters
        processed_filters = await site_filter_processor.process_filters(filters)
        
        # Build base query for organization sites
        base_fields = [
            OrganizationSiteAssociation.id.label('association_id'),
            OrganizationSiteAssociation.tags.label('org_tags'),
            OrganizationSiteAssociation.notes.label('org_notes'),
            KitsaSite.id,
            KitsaSite.kitsa_id,
            KitsaSite.profile_id,
            KitsaSite.is_verified,
            KitsaSite.is_active,
            KitsaSite.is_ehr_connected,
            KitsaSite.profile_completion,
            KitsaSiteContact.website_url,
            KitsaSiteContact.phone,
            KitsaSiteContact.email,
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
            .outerjoin(KitsaSiteContact, KitsaSite.id == KitsaSiteContact.site_id)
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
        
        # Apply organization-specific filters (search, tags)
        base_query = await org_filter_processor.apply_org_site_filters(base_query, processed_filters)
        
        # Apply trial-centric filters using SiteFilterProcessor
        base_query = await site_filter_processor.apply_filters(base_query, processed_filters)
        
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
                "is_verified": site_result.is_verified,
                "is_active": site_result.is_active,
                "is_ehr_connected": site_result.is_ehr_connected,
                "profile_completion": site_result.profile_completion,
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
                }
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
                "filters": processed_filters,  # Return processed filters so client knows what was applied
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
        org_id=1,
        user_id=1,
        page=0, 
        limit=5,
        search="test",
        # tags=["sample"],
        # conditions=["Lymphoma"],
        # state="CA"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
