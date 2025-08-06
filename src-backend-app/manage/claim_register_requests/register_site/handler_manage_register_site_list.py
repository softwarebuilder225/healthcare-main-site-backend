import logging
from typing import Optional, List
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_, and_, desc, asc
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.manage.claim_register_site import RegisterSiteRequest, RequestSiteStatus

# Set up logging
logger = logging.getLogger(__name__)


class ListRegisterSiteForm(BaseModel):
    """Request model for retrieving a list of site registration requests"""
    
    # Basic filters
    site_name       : Optional[str] = Field(None, description="Filter by site name (partial match)")
    contact_email   : Optional[str] = Field(None, description="Filter by contact email (partial match)")
    contact_name    : Optional[str] = Field(None, description="Filter by contact name (partial match)")
    
    # Location filters  
    site_city       : Optional[str] = Field(None, description="Filter by site city (partial match)")
    site_state      : Optional[str] = Field(None, description="Filter by site state (partial match)")
    site_country    : Optional[str] = Field(None, description="Filter by site country (partial match)")
    
    # Status and metadata filters
    status          : Optional[str] = Field(None, description="Filter by status")
    tags            : Optional[List[str]] = Field(None, description="Filter by tags (must contain all specified tags)")
    notes           : Optional[str] = Field(None, description="Filter by notes (partial match)")
    
    # Search
    search_query    : Optional[str] = Field(None, description="Search across multiple fields")
    
    # Pagination
    pagination      : PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "site_name": "Memorial Healthcare",
                "contact_email": "jane.smith",
                "site_city": "Boston", 
                "site_state": "Massachusetts",
                "status": "new_request",
                "tags": ["urgent", "high-priority"],
                "notes": "follow up",
                "search_query": "memorial healthcare",
                "pagination": {
                    "page": 0,
                    "limit": 20,
                    "sort_by": "created_at",
                    "sort_dir": "desc"
                }
            }
        }
    }


class RegisterSiteListItemResponse(BaseModel):
    """Response model for a site registration request list item"""
    id: int
    site_id: Optional[int] = None
    site_name: str
    site_address: str
    site_address2: Optional[str] = None
    site_city: str
    site_state: str
    site_zip_code: str
    site_country: str
    site_latitude: Optional[float] = None
    site_longitude: Optional[float] = None
    contact_name: str
    contact_email: str
    contact_phone: Optional[str] = None
    role: Optional[str] = None
    comment: Optional[str] = None
    status: str
    tags: List[str]
    notes: Optional[str] = None
    created_at: str
    updated_at: str


async def handler(form: ListRegisterSiteForm, db: DBSession) -> StandardResponse:
    """
    List site registration requests with filtering.
    
    Args:
        form: The site registration list form data
        db: Database session
        
    Returns:
        StandardResponse with paginated list of requests
    """
    try:
        logger.debug(f"Listing site registration requests with filters")
        
        # Build base query
        query = select(RegisterSiteRequest)
        count_query = select(func.count(RegisterSiteRequest.id))
        
        # Build filters list
        filters = []
        
        # Apply site name filter
        if form.site_name:
            filters.append(RegisterSiteRequest.site_name.ilike(f"%{form.site_name}%"))
        
        # Apply contact filters
        if form.contact_email:
            filters.append(RegisterSiteRequest.contact_email.ilike(f"%{form.contact_email}%"))
            
        if form.contact_name:
            filters.append(RegisterSiteRequest.contact_name.ilike(f"%{form.contact_name}%"))
        
        # Apply location filters
        if form.site_city:
            filters.append(RegisterSiteRequest.site_city.ilike(f"%{form.site_city}%"))
            
        if form.site_state:
            filters.append(RegisterSiteRequest.site_state.ilike(f"%{form.site_state}%"))
            
        if form.site_country:
            filters.append(RegisterSiteRequest.site_country.ilike(f"%{form.site_country}%"))
        
        # Apply status filter
        if form.status:
            try:
                status_enum = RequestSiteStatus(form.status)
                filters.append(RegisterSiteRequest.status == status_enum)
            except ValueError:
                logger.warning(f"Invalid status filter value: {form.status}")
        
        # Apply tags filter (must contain all specified tags)
        if form.tags:
            for tag in form.tags:
                filters.append(RegisterSiteRequest.tags.contains([tag]))
        
        # Apply notes filter
        if form.notes:
            filters.append(RegisterSiteRequest.notes.ilike(f"%{form.notes}%"))
        
        # Apply search query (search across multiple fields)
        if form.search_query:
            search_term = f"%{form.search_query}%"
            search_filter = or_(
                RegisterSiteRequest.site_name.ilike(search_term),
                RegisterSiteRequest.contact_name.ilike(search_term),
                RegisterSiteRequest.contact_email.ilike(search_term),
                RegisterSiteRequest.site_address.ilike(search_term),
                RegisterSiteRequest.comment.ilike(search_term)
            )
            filters.append(search_filter)
        
        # Apply all filters
        if filters:
            query = query.where(and_(*filters))
            count_query = count_query.where(and_(*filters))
        
        # Get total count for pagination
        total_result = await db.execute(count_query)
        total_requests = total_result.scalar() or 0
        
        # Apply pagination
        offset = form.pagination.page * form.pagination.limit
        
        # Apply sorting
        sort_column = getattr(RegisterSiteRequest, form.pagination.sort_by, RegisterSiteRequest.created_at)
        if form.pagination.sort_dir.lower() == "desc":
            query = query.order_by(desc(sort_column))
        else:
            query = query.order_by(asc(sort_column))
        
        # Apply limit and offset
        query = query.limit(form.pagination.limit).offset(offset)
        
        # Execute query
        result = await db.execute(query)
        requests = result.scalars().all()
        
        # Prepare response items
        items = []
        for req in requests:
            item = RegisterSiteListItemResponse(
                id=req.id,
                site_id=req.site_id,
                site_name=req.site_name,
                site_address=req.site_address,
                site_address2=req.site_address2,
                site_city=req.site_city,
                site_state=req.site_state,
                site_zip_code=req.site_zip_code,
                site_country=req.site_country,
                site_latitude=float(req.site_latitude) if req.site_latitude else None,
                site_longitude=float(req.site_longitude) if req.site_longitude else None,
                contact_name=req.contact_name,
                contact_email=req.contact_email,
                contact_phone=req.contact_phone,
                role=req.role,
                comment=req.comment,
                status=req.status.value,
                tags=req.tags or [],
                notes=req.notes,
                created_at=req.created_at.isoformat(),
                updated_at=req.updated_at.isoformat()
            )
            items.append(item.model_dump())
        
        # Get pagination info
        pagination_info = get_pagination_dict(
            total_count=total_requests,
            page=form.pagination.page,
            limit=form.pagination.limit
        )
        
        logger.info(f"Retrieved {len(requests)} site registration requests")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site registration requests retrieved successfully",
            data={
                "items": items,
                "pagination": pagination_info
            }
        )
        
    except SQLAlchemyError as dbe:
        logger.error(f"Database error listing site registration requests: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while retrieving site registration requests",
            data=None
        )
    except Exception as e:
        logger.error(f"Unexpected error listing site registration requests: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred while retrieving site registration requests",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = ListRegisterSiteForm(
        site_name="Memorial Healthcare",
        # site_city="Boston",
        # status="new_request",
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
