import logging
from fastapi import Query
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, func, desc, asc, and_, outerjoin
from sqlalchemy.orm import selectinload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.manage.claim_register_site import ClaimSiteRequest, RequestSiteStatus
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class ListClaimSiteForm(BaseModel):
    """Request model for retrieving a list of claim sites"""
    name        : Optional[str] = Field(None, description="Filter by name (partial match)")
    status      : Optional[str] = Field(None, description="Filter by status")
    tags        : Optional[List[str]] = Field(None, description="Filter by tags (must contain all specified tags)")
    notes       : Optional[str] = Field(None, description="Filter by notes (partial match)")
    pagination  : PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "name": "John Smith",
                "status": "new_request",
                "tags": ["urgent", "high-priority"],
                "notes": "follow up",
                "pagination": {
                    "page": 0,
                    "limit": 20,
                    "sort_by": "created_at",
                    "sort_dir": "desc"
                }
            }
        }
    }


class SiteLocationResponse(BaseModel):
    """Response model for a site location"""
    name: str
    address: Optional[str] = None
    address2: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    zip: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    country: Optional[str] = None
    hours_of_operation: Optional[Dict[str, str]] = None
    is_primary: Optional[bool] = None


class SiteInfoResponse(BaseModel):
    """Response model for site information"""
    site_id: int
    profile_id: str
    website_url: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    locations: List[SiteLocationResponse] = []


class ClaimSiteListItemResponse(BaseModel):
    """Response model for a claim register site list item"""
    id: int
    site_id: int
    name: str
    contact_email: str
    contact_phone: Optional[str] = None
    role: Optional[str] = None
    comment: Optional[str] = None
    status: str
    tags: List[str]
    notes: Optional[str] = None
    created_at: str
    updated_at: str
    site_info: SiteInfoResponse


async def handler(form: ListClaimSiteForm, db: DBSession):
    try:
        # Build base query with joins to get all data in one go
        query = (
            select(ClaimSiteRequest, KitsaSite, KitsaSiteNameLocation)
            .outerjoin(KitsaSite, ClaimSiteRequest.site_id == KitsaSite.id)
            .outerjoin(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
        )
        
        # Build count query (without joins for efficiency)
        count_query = select(func.count(ClaimSiteRequest.id))
        
        # Build filters list
        filters = []
        
        # Apply name filter if provided
        if form.name:
            filters.append(ClaimSiteRequest.name.ilike(f"%{form.name}%"))
        
        # Apply status filter if provided
        if form.status:
            try:
                status_enum = RequestSiteStatus(form.status)
                filters.append(ClaimSiteRequest.status == status_enum)
            except ValueError:
                # Invalid status value, skip this filter
                logger.warning(f"Invalid status filter value: {form.status}")
        
        # Apply tags filter if provided (must contain all specified tags)
        if form.tags:
            for tag in form.tags:
                filters.append(ClaimSiteRequest.tags.contains([tag]))
        
        # Apply notes filter if provided
        if form.notes:
            filters.append(ClaimSiteRequest.notes.ilike(f"%{form.notes}%"))
        
        # Apply all filters to both queries
        if filters:
            query = query.where(and_(*filters))
            count_query = count_query.where(and_(*filters))
        
        # Get total count for pagination
        total_result = await db.execute(count_query)
        total_claim_sites = total_result.scalar() or 0
        
        # Apply pagination
        offset = form.pagination.page * form.pagination.limit
        
        # Apply sorting
        sort_column = getattr(ClaimSiteRequest, form.pagination.sort_by, ClaimSiteRequest.created_at)
        if form.pagination.sort_dir.lower() == "desc":
            query = query.order_by(desc(sort_column))
        else:
            query = query.order_by(asc(sort_column))
        
        # Apply limit and offset
        query = query.limit(form.pagination.limit).offset(offset)
        
        # Execute query
        result = await db.execute(query)
        rows = result.all()
        
        # Process results and group by claim site
        claim_sites_data = {}
        site_locations = {}
        
        for row in rows:
            claim_site, site, location = row
            
            # Initialize claim site data if not exists
            if claim_site.id not in claim_sites_data:
                claim_sites_data[claim_site.id] = {
                    'claim_site': claim_site,
                    'site': site,
                    'locations': []
                }
            
            # Add location if exists
            if location:
                claim_sites_data[claim_site.id]['locations'].append(location)
        
        # Prepare response items
        items = []
        for claim_site_id, data in claim_sites_data.items():
            claim_site = data['claim_site']
            site = data['site']
            locations = data['locations']
            
            # Build location responses
            location_responses = []
            for location in locations:
                location_responses.append(SiteLocationResponse(
                    name=location.name,
                    address=location.address,
                    address2=location.address2,
                    city=location.city,
                    state=location.state,
                    zip=location.zip,
                    country=location.country,
                    latitude=float(location.latitude) if location.latitude else None,
                    longitude=float(location.longitude) if location.longitude else None,
                    is_primary=location.is_primary
                ))
            
            # Build site info response
            site_info = SiteInfoResponse(
                site_id=site.id if site else claim_site.site_id,
                profile_id=site.profile_id if site else "",
                website_url=site.website_url if site else None,
                phone=site.phone if site else None,
                email=site.email if site else None,
                locations=location_responses
            )
            
            # Build claim site item response
            item = ClaimSiteListItemResponse(
                id=claim_site.id,
                site_id=claim_site.site_id,
                name=claim_site.name,
                contact_email=claim_site.contact_email,
                contact_phone=claim_site.contact_phone,
                role=claim_site.role,
                comment=claim_site.comment,
                status=claim_site.status.value,
                tags=claim_site.tags or [],
                notes=claim_site.notes,
                created_at=claim_site.created_at.isoformat(),
                updated_at=claim_site.updated_at.isoformat(),
                site_info=site_info
            )
            items.append(item.model_dump())
        
        # Get pagination info
        pagination_info = get_pagination_dict(
            total_count=total_claim_sites,
            page=form.pagination.page,
            limit=form.pagination.limit
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Claim sites retrieved successfully",
            data={
                "items": items,
                "pagination": pagination_info
            }
        )
        
    except Exception as e:
        logger.error(f"Error retrieving claim sites: {str(e)}")
        
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to retrieve claim sites",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = ListClaimSiteForm(
        name="Dr. John",
        status="new_request",
        # tags=["urgent"],
        # notes="follow",
        pagination={
            "page": 0,
            "limit": 10,
            "sort_by": "created_at",
            "sort_dir": "desc"
        }
    )
    
    result = test_handler(handler, form, stage='dev')
    print(result)
