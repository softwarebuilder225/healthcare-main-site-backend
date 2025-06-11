import logging
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMaster, SiteCurationName, CurationStatus, CurationVerificationStatus
)

logger = logging.getLogger(__name__)


class ListMastersForm(BaseModel):
    """Request model for listing curation masters"""
    action_type: Optional[str] = Field(None, description="Filter by action type")
    has_site: Optional[bool] = Field(None, description="Filter by whether master has an active site")
    search: Optional[str] = Field(None, description="Search in facility name or Kitsa ID")
    page: int = Field(0, ge=0, description="Page number (0-indexed)")
    limit: int = Field(20, ge=1, le=100, description="Number of results per page")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "action_type": "CREATED",
                "has_site": True,
                "search": "Mayo",
                "page": 0,
                "limit": 20
            }
        }
    }


class CurationMasterResponse(BaseModel):
    """Response model for a curation master"""
    id: int
    kitsa_id: str
    profile_id: str
    ctgov_name: str
    ctgov_city: Optional[str]
    ctgov_state: Optional[str]
    ctgov_zip: Optional[str]
    ctgov_country: Optional[str]
    current_name: str
    action_type: str
    created_at: str
    updated_at: str


async def handler(form: ListMastersForm, db: DBSession):
    """List curation master records with filtering"""
    try:
        # Build base query
        query = select(SiteCurationMaster)
        
        # Apply filters
        if form.action_type:
            try:
                action_enum = CurationStatus(form.action_type)
                query = query.where(SiteCurationMaster.action_type == action_enum)
            except ValueError:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Invalid action type: {form.action_type}",
                    data=None
                )
        

        if form.search:
            search_term = f"%{form.search.lower()}%"
            query = query.where(
                or_(
                    func.lower(SiteCurationMaster.ctgov_name).like(search_term),
                    func.lower(SiteCurationMaster.kitsa_id).like(search_term)
                )
            )
        
        # Get total count
        count_query = select(func.count()).select_from(query.subquery())
        total = await db.scalar(count_query)
        
        # Apply pagination
        query = query.order_by(SiteCurationMaster.updated_at.desc())
        query = query.offset(form.page * form.limit).limit(form.limit)
        
        # Include related site
        query = query.options(selectinload(SiteCurationMaster.current_site))
        
        # Execute query
        result = await db.execute(query)
        masters = result.scalars().all()
        
        # Format response
        masters_data = []
        for master in masters:
            # Get current name from history
            name_result = await db.execute(
                select(SiteCurationName).where(
                    SiteCurationName.kitsa_id == master.kitsa_id,
                    SiteCurationName.is_current == True,
                    SiteCurationName.status == CurationVerificationStatus.APPROVED
                )
            )
            name_record = name_result.scalar_one_or_none()
            current_name = name_record.name if name_record else master.ctgov_name
            
            master_data = CurationMasterResponse(
                id=master.id,
                kitsa_id=master.kitsa_id,
                profile_id=master.profile_id,
                ctgov_name=master.ctgov_name,
                ctgov_city=master.ctgov_city,
                ctgov_state=master.ctgov_state,
                ctgov_zip=master.ctgov_zip,
                ctgov_country=master.ctgov_country,
                current_name=current_name,
                action_type=master.action_type.value,
                created_at=master.created_at.isoformat(),
                updated_at=master.updated_at.isoformat()
            )
            masters_data.append(master_data.model_dump())
        
        # Get pagination metadata
        pagination = get_pagination_dict(
            total_count=total,
            page=form.page,
            limit=form.limit
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Masters retrieved successfully",
            data={
                "masters": masters_data,
                "pagination": pagination
            }
        )
        
    except Exception as e:
        logger.error(f"Error listing masters: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error listing masters: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = ListMastersForm(
        action_type="CREATED",
        has_site=True,
        search=None,
        page=0,
        limit=20
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)