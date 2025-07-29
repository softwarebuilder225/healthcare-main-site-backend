
import logging
from fastapi import Query
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, func, desc, asc

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.manage.claim_register_site import ClaimSiteRequest

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class ListClaimSiteForm(BaseModel):
    """Request model for retrieving a list of claim sites"""
    name        : Optional[str] = Query(None, description="Filter by name (partial match)")
    pagination  : PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "name": "John Smith",
                "pagination": {
                    "page": 0,
                    "limit": 20,
                    "sort_by": "created_at",
                    "sort_dir": "desc"
                }
            }
        }
    }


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


async def handler(form: ListClaimSiteForm, db: DBSession):
    try:
        # Build base query
        query = select(ClaimSiteRequest)
        count_query = select(func.count(ClaimSiteRequest.id))
        
        # Apply name filter if provided
        if form.name:
            name_filter = ClaimSiteRequest.name.ilike(f"%{form.name}%")
            query = query.where(name_filter)
            count_query = count_query.where(name_filter)
        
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
        
        # Prepare response items
        items = []
        for claim_site in claim_sites:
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
                updated_at=claim_site.updated_at.isoformat()
            )
            items.append(item)
        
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
