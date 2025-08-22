import logging
from fastapi import Query
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, func, desc, asc, and_, outerjoin

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.manage.claim_register_site import ClaimSiteRequest, RequestSiteStatus
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation, KitsaSiteContact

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
    is_verified: bool = False
    is_active: bool = True
    is_ehr_connected: bool = False
    profile_completion: float = 0.0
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
        # Build base query
        query = select(ClaimSiteRequest)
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
        
        # Apply all filters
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
        claim_sites = result.scalars().all()
        
        # Get site information for all claim sites
        site_ids = [claim_site.site_id for claim_site in claim_sites]
        sites_info = {}
        
        if site_ids:
            # Single query with LEFT JOIN to get sites, their contact info, and locations
            sites_locations_query = (
                select(
                    KitsaSite.id,
                    KitsaSite.profile_id,
                    KitsaSite.is_verified,
                    KitsaSite.is_active,
                    KitsaSite.is_ehr_connected,
                    KitsaSite.profile_completion,
                    KitsaSiteContact.website_url,
                    KitsaSiteContact.phone,
                    KitsaSiteContact.email,
                    KitsaSiteNameLocation.name.label('location_name'),
                    KitsaSiteNameLocation.address,
                    KitsaSiteNameLocation.address2,
                    KitsaSiteNameLocation.city,
                    KitsaSiteNameLocation.state,
                    KitsaSiteNameLocation.zip,
                    KitsaSiteNameLocation.country,
                    KitsaSiteNameLocation.latitude,
                    KitsaSiteNameLocation.longitude,
                    KitsaSiteNameLocation.is_primary
                )
                .outerjoin(KitsaSiteContact, KitsaSite.id == KitsaSiteContact.site_id)
                .outerjoin(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
                .where(KitsaSite.id.in_(site_ids))
                .order_by(KitsaSite.id, KitsaSiteNameLocation.is_primary.desc().nullslast())
            )
            
            sites_locations_result = await db.execute(sites_locations_query)
            sites_locations_rows = sites_locations_result.fetchall()
            
            # Group the results by site_id
            sites_info = {}
            for row in sites_locations_rows:
                site_id = row.id
                
                # Initialize site info if not already present
                if site_id not in sites_info:
                    sites_info[site_id] = SiteInfoResponse(
                        site_id=site_id,
                        profile_id=row.profile_id,
                        is_verified=row.is_verified or False,
                        is_active=row.is_active if row.is_active is not None else True,
                        is_ehr_connected=row.is_ehr_connected or False,
                        profile_completion=row.profile_completion or 0.0,
                        website_url=row.website_url,
                        phone=row.phone,
                        email=row.email,
                        locations=[]
                    )
                
                # Add location if it exists (LEFT JOIN might return sites without locations)
                if row.location_name:
                    location_response = SiteLocationResponse(
                        name=row.location_name,
                        address=row.address,
                        address2=row.address2,
                        city=row.city,
                        state=row.state,
                        zip=row.zip,
                        country=row.country,
                        latitude=float(row.latitude) if row.latitude else None,
                        longitude=float(row.longitude) if row.longitude else None,
                        is_primary=row.is_primary
                    )
                    sites_info[site_id].locations.append(location_response)
        
        # Prepare response items
        items = []
        for claim_site in claim_sites:
            site_info = sites_info.get(claim_site.site_id, SiteInfoResponse(
                site_id=claim_site.site_id,
                profile_id="",
                is_verified=False,
                is_active=True,
                is_ehr_connected=False,
                profile_completion=0.0,
                website_url=None,
                phone=None,
                email=None,
                locations=[]
            ))
            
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
        # name="Dr. John",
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
