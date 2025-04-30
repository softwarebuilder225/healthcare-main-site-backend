import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import Depends

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from map.site_list.query_site import SiteFilterProcessor  # Import the shared filtering module

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class SiteListForm(BaseModel):
    """Request model for retrieving a paginated list of sites"""
    user_id: Optional[int] = Field(None, description="User ID for personalized results")
    filters: Optional[Dict[str, Any]] = Field(None, description="Filters to apply to the site list")
    pagination: SiteListPaginationParams = Field(default_factory=SiteListPaginationParams, description="Pagination parameters")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 123,
                "filters": {
                    "nlq": "find sites for breast cancer", 
                    "conditions": ["breast cancer"],
                    "sponsors": ["Pfizer"],
                    "state": "CA",
                    "city": "San Francisco",
                    "recruitment_status": "recruiting"
                },
                "pagination": {
                    "page": 1,
                    "limit": 20,
                    "sort_by": "name",
                    "sort_dir": "asc"
                }
            }
        }
    }

class SiteResponse(BaseModel):
    """Response model for a single site"""
    id                      : int
    kitsa_id                : str
    name                    : str
    address                 : Optional[str] = None
    city                    : Optional[str] = None
    state                   : Optional[str] = None
    zip                     : Optional[str] = None
    latitude                : Optional[float] = None
    longitude               : Optional[float] = None
    recruitment_status      : Optional[str] = None
    recruiting_trials_count : Optional[int] = None
    unique_sponsors_count   : Optional[int] = None
    unique_conditions_count : Optional[int] = None
    total_trials_count      : Optional[int] = None
    is_saved                : Optional[bool] = None
    
class SiteListResponse(BaseModel):
    """Response model for the site list endpoint"""
    sites       : List[SiteResponse]
    total       : int
    page        : int
    limit       : int
    total_pages : int

async def handler(form: SiteListForm, db: DBSession):
    try:
        # Create filter processor instance
        filter_processor = SiteFilterProcessor(db)
        
        # Count total matching sites (for pagination)
        total_sites = await filter_processor.count_filtered_sites(
            filters=form.filters
        )
        
        # Calculate total pages
        total_pages = (total_sites + form.pagination.limit - 1) // form.pagination.limit
        
        # Query sites with filters and pagination
        sites = await filter_processor.query_sites(
            filters=form.filters,
            user_id=form.user_id,
            page=form.pagination.page,
            limit=form.pagination.limit,
            sort_by=form.pagination.sort_by,
            sort_dir=form.pagination.sort_dir
        )
        
        # Transform results to response format
        site_responses = []
        for site in sites:
            # Convert SQLAlchemy model to Pydantic model
            site_data = {
                "id"        : site.id,
                "kitsa_id"  : site.kitsa_id,
                "name"      : site.name,
                "address"   : site.address,
                "city"      : site.city,
                "state"     : site.state,
                "zip"       : site.zip,
                "latitude"  : float(site.latitude) if site.latitude else None,
                "longitude"                 : float(site.longitude) if site.longitude else None,
                "recruitment_status"        : site.recruitment_status,
                "recruiting_trials_count"   : site.recruiting_trials_count,
                "unique_sponsors_count"     : site.unique_sponsors_count,
                "unique_conditions_count"   : site.unique_conditions_count,
                "total_trials_count"        : site.total_trials_count,
            }
           
                
            site_responses.append(SiteResponse(**site_data))
            
        # Create pagination response
        response = SiteListResponse(
            sites       =   site_responses,
            total       =   total_sites,
            page        =   form.pagination.page,
            limit       =   form.pagination.limit,
            total_pages =   total_pages
        )
        
        return StandardResponse(
            status  =   ResponseStatus.SUCCESS,
            message =   "Sites retrieved successfully",
            data    =   response.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error retrieving site list: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving site list: {str(e)}",
            data=None
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = SiteListForm(
        user_id=1,
        filters={
            "nlq": "find breast cancer trials",
            # "state": "CA"
        },
        pagination={
            "page": 1,
            "limit": 20
        }
    )
        
    result = test_handler(handler, request, stage='dev')
    print(result)