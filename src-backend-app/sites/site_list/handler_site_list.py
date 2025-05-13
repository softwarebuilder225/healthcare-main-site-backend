import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import Depends

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest

from sites.site_list.query_site import SiteFilterProcessor  # Import the shared filtering module

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)




class SiteListForm(BaseModel):
    """Request model for retrieving a paginated list of sites"""
    user_id: Optional[int] = Field(None, description="User ID for personalized results")
    filters: Optional[Dict[str, Any]] = Field(None, description="Filters to apply to the site list")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    # Optional tile coordinates to maintain consistency with map view
    z: Optional[int] = Field(None, ge=0, le=22, description="Map zoom level (optional)")
    x: Optional[int] = Field(None, ge=0, description="Map tile X coordinate (optional)")
    y: Optional[int] = Field(None, ge=0, description="Map tile Y coordinate (optional)")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 123,
                "filters": {
                    "nlq": "find sites for breast cancer", 
                    "conditions": ["breast cancer"],
                    "sponsors": ["Pfizer"],
                    "recruit_status": "recruiting",
                    "state": "CA",
                    "city": "San Francisco",
                    "zip": "94103",
                    "country": "USA",
                },
                "pagination": {
                    "page": 1,
                    "limit": 20,
                    "sort_by": "name",
                    "sort_dir": "asc"
                },
                "z": 10,
                "x": 163,
                "y": 395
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
    country                 : Optional[str] = None
    latitude                : Optional[float] = None
    longitude               : Optional[float] = None
    recruiting_trials_count : Optional[int] = None
    unique_sponsors_count   : Optional[int] = None
    unique_conditions_count : Optional[int] = None
    total_trials_count      : Optional[int] = None
    is_saved                : Optional[bool] = None
    all_sponsors            : Optional[List[str]] = None
    all_conditions          : Optional[List[str]] = None
    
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
        
        # Process filters once (this will extract NLQ entities)
        processed_filters = await filter_processor.process_filters(form.filters)
        
        # Add tile coordinates to processed_filters if provided
        if form.z is not None and form.x is not None and form.y is not None:
            processed_filters = processed_filters or {}
            processed_filters["z"] = form.z
            processed_filters["x"] = form.x
            processed_filters["y"] = form.y
            
        # Prepare bounds from tile coordinates if provided
        bounds = None
        if form.z is not None and form.x is not None and form.y is not None:
            # Import mercantile library here to avoid unnecessary dependency in other contexts
            import mercantile
            tile_bounds = mercantile.bounds(form.x, form.y, form.z)
            min_lon, min_lat, max_lon, max_lat = tile_bounds
            bounds = (min_lon, min_lat, max_lon, max_lat)
            logger.info(f"Using bounds from tile coordinates: {bounds}")
        
        # Count total matching sites (for pagination) using processed filters and bounds
        total_sites = await filter_processor.count_filtered_sites(
            processed_filters=processed_filters,
            bounds=bounds
        )
        
        # Calculate total pages (when page starts from 0, we need one less page)
        total_pages = (total_sites + form.pagination.limit - 1) // form.pagination.limit
        if total_sites == 0:
            total_pages = 0
        
        # Query sites with processed filters, bounds, and pagination
        sites = await filter_processor.query_sites(
            processed_filters=processed_filters,
            bounds=bounds,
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
                "country"   : site.country,
                "latitude"  : float(site.latitude) if site.latitude else None,
                "longitude"                 : float(site.longitude) if site.longitude else None,
                "recruiting_trials_count"   : site.recruiting_trials_count,
                "unique_sponsors_count"     : site.unique_sponsors_count,
                "unique_conditions_count"   : site.unique_conditions_count,
                "total_trials_count"        : site.total_trials_count,
                "is_saved"                  : site.is_saved,
                "all_sponsors"              : site.all_sponsors,
                "all_conditions"            : site.all_conditions,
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
            data    =   {
                **response.model_dump(),
                "filters": processed_filters  # Include all filters (renamed from processed_filters) in the response
            }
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
    from common.llm.config import initialize_llm_config
    initialize_llm_config()

    request = SiteListForm(
        user_id=None,
        filters={
             "nlq": "Show sites recruiting for breast cancer trials from pfizer",
            # "conditions": ["breast cancer"],
            # "sponsors": ["Pfizer"],
            # "state": "CA"
        },
        pagination={
            "page": 0,
            "limit": 2
        },
        # Optional tile coordinates (San Francisco area at zoom level 10)
        z=4,
        x=3,
        y=5
    )
        
    result = test_handler(handler, request, stage='dev')
    print(result)