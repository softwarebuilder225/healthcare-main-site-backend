import logging
from enum import Enum
from typing import Optional
from datetime import datetime
from fastapi import HTTPException, status
from sqlalchemy import select, func, or_, and_, desc, asc
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field
from math import ceil

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.manage.claim_register_site import RegisterSiteRequest, RequestSiteStatus


# Set up logging
logger = logging.getLogger(__name__)


class RequestSiteStatusFilter(str, Enum):
    """Status filter options for site registration requests"""
    NEW_REQUEST = "new_request"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    ALL = "all"


class SiteRegistrationListFiltersForm(BaseModel):
    """Form for filtering site registration requests list"""
    
    # Pagination
    page: int = Field(default=1, ge=1, description="Page number")
    page_size: int = Field(default=20, ge=1, le=100, description="Items per page")
    
    # Filters
    status: Optional[RequestSiteStatusFilter] = Field(default=None, description="Filter by request status")
    contact_email: Optional[str] = Field(default=None, description="Filter by contact email")
    site_name: Optional[str] = Field(default=None, description="Search in site name")
    site_city: Optional[str] = Field(default=None, description="Filter by site city")
    site_state: Optional[str] = Field(default=None, description="Filter by site state")
    site_country: Optional[str] = Field(default=None, description="Filter by site country")
    
    # Date filters
    created_after: Optional[datetime] = Field(default=None, description="Filter requests created after this date")
    created_before: Optional[datetime] = Field(default=None, description="Filter requests created before this date")
    
    # Search
    search_query: Optional[str] = Field(default=None, min_length=3, description="Search across site name, contact name, and email")
    
    # Sorting
    sort_by: Optional[str] = Field(default="created_at", description="Field to sort by")
    sort_order: Optional[str] = Field(default="desc", pattern="^(asc|desc)$", description="Sort order")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "page": 1,
                "page_size": 20,
                "status": "new_request",
                "site_city": "Boston",
                "site_state": "Massachusetts",
                "created_after": "2025-07-01T00:00:00Z",
                "search_query": "memorial",
                "sort_by": "created_at",
                "sort_order": "desc"
            }
        }
    }


async def handler(
    filters: SiteRegistrationListFiltersForm, 
    db: DBSession, 
    user_id: Optional[int] = None
) -> StandardResponse:
    """
    List site registration requests with filtering and pagination.
    
    Args:
        filters: Filter parameters for the request list
        db: Database session
        user_id: ID of the user requesting the list (for permissions)
        
    Returns:
        StandardResponse with paginated list of requests
    """
    try:
        logger.debug(f"Listing site registration requests with filters: {filters.model_dump()}")
        
        # Build base query
        base_query = select(RegisterSiteRequest)
        count_query = select(func.count(RegisterSiteRequest.id))
        
        # Apply status filter
        if filters.status and filters.status != RequestSiteStatusFilter.ALL:
            status_filter = RegisterSiteRequest.status == RequestSiteStatus(filters.status.value)
            base_query = base_query.where(status_filter)
            count_query = count_query.where(status_filter)
        
        # Apply email filter
        if filters.contact_email:
            email_filter = RegisterSiteRequest.contact_email.ilike(f"%{filters.contact_email}%")
            base_query = base_query.where(email_filter)
            count_query = count_query.where(email_filter)
        
        # Apply site name filter
        if filters.site_name:
            name_filter = RegisterSiteRequest.site_name.ilike(f"%{filters.site_name}%")
            base_query = base_query.where(name_filter)
            count_query = count_query.where(name_filter)
        
        # Apply location filters
        if filters.site_city:
            city_filter = RegisterSiteRequest.site_city.ilike(f"%{filters.site_city}%")
            base_query = base_query.where(city_filter)
            count_query = count_query.where(city_filter)
            
        if filters.site_state:
            state_filter = RegisterSiteRequest.site_state.ilike(f"%{filters.site_state}%")
            base_query = base_query.where(state_filter)
            count_query = count_query.where(state_filter)
            
        if filters.site_country:
            country_filter = RegisterSiteRequest.site_country.ilike(f"%{filters.site_country}%")
            base_query = base_query.where(country_filter)
            count_query = count_query.where(country_filter)
        
        # Apply date filters
        if filters.created_after and hasattr(RegisterSiteRequest, 'created_at'):
            date_filter = RegisterSiteRequest.created_at >= filters.created_after
            base_query = base_query.where(date_filter)
            count_query = count_query.where(date_filter)
            
        if filters.created_before and hasattr(RegisterSiteRequest, 'created_at'):
            date_filter = RegisterSiteRequest.created_at <= filters.created_before
            base_query = base_query.where(date_filter)
            count_query = count_query.where(date_filter)
        
        # Apply search query (search across multiple fields)
        if filters.search_query:
            search_term = f"%{filters.search_query}%"
            search_filter = or_(
                RegisterSiteRequest.site_name.ilike(search_term),
                RegisterSiteRequest.contact_name.ilike(search_term),
                RegisterSiteRequest.contact_email.ilike(search_term),
                RegisterSiteRequest.site_address.ilike(search_term),
                RegisterSiteRequest.comment.ilike(search_term)
            )
            base_query = base_query.where(search_filter)
            count_query = count_query.where(search_filter)
        
        # Get total count
        total_count_result = await db.execute(count_query)
        total_count = total_count_result.scalar()
        
        # Apply sorting
        sort_column = getattr(RegisterSiteRequest, filters.sort_by, RegisterSiteRequest.created_at)
        if filters.sort_order == "asc":
            base_query = base_query.order_by(asc(sort_column))
        else:
            base_query = base_query.order_by(desc(sort_column))
        
        # Apply pagination
        offset = (filters.page - 1) * filters.page_size
        base_query = base_query.offset(offset).limit(filters.page_size)
        
        # Execute query
        result = await db.execute(base_query)
        requests = result.scalars().all()
        
        # Calculate pagination info
        total_pages = ceil(total_count / filters.page_size) if total_count > 0 else 1
        has_next = filters.page < total_pages
        has_previous = filters.page > 1
        
        # Format response data
        request_data = []
        for req in requests:
            request_data.append({
                "id": req.id,
                "id": req.id,
                "site_name": req.site_name,
                "site_address": req.site_address,
                "site_city": req.site_city,
                "site_state": req.site_state,
                "site_country": req.site_country,
                "site_latitude": float(req.site_latitude) if req.site_latitude else None,
                "site_longitude": float(req.site_longitude) if req.site_longitude else None,
                "contact_name": req.contact_name,
                "contact_email": req.contact_email,
                "contact_phone": req.contact_phone,
                "role": req.role,
                "comment": req.comment,
                "status": req.status.value,
                "tags": req.tags or [],
                "notes": req.notes,
                "created_at": str(req.created_at) if hasattr(req, 'created_at') else None,
                "updated_at": str(req.updated_at) if hasattr(req, 'updated_at') else None,
                "approved_by": getattr(req, 'approved_by', None),
                "approved_at": str(getattr(req, 'approved_at', None)) if getattr(req, 'approved_at', None) else None,
                "rejection_reason": getattr(req, 'rejection_reason', None)
            })
        
        logger.info(f"Retrieved {len(requests)} site registration requests (page {filters.page}/{total_pages})")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Retrieved {len(requests)} site registration requests",
            data={
                "requests": request_data,
                "pagination": {
                    "current_page": filters.page,
                    "page_size": filters.page_size,
                    "total_count": total_count,
                    "total_pages": total_pages,
                    "has_next": has_next,
                    "has_previous": has_previous
                },
                "filters_applied": {
                    "status": filters.status.value if filters.status else None,
                    "contact_email": filters.contact_email,
                    "site_name": filters.site_name,
                    "site_city": filters.site_city,
                    "site_state": filters.site_state,
                    "site_country": filters.site_country,
                    "search_query": filters.search_query,
                    "created_after": str(filters.created_after) if filters.created_after else None,
                    "created_before": str(filters.created_before) if filters.created_before else None
                }
            }
        )
        
    except SQLAlchemyError as dbe:
        logger.error(f"Database error listing site registration requests: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving site registration requests"
        )
    except Exception as e:
        logger.error(f"Unexpected error listing site registration requests: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while retrieving site registration requests"
        )
