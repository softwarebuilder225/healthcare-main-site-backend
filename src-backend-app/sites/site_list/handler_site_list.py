import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import Depends

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.utils.pagination import get_pagination_dict
from common.utils.config_settings import get_settings
from common.utils.site_filter_processor import SiteFilterProcessor
from common.models.site_models import SiteStatusManager

from sites.site_list.saved_sites_utils import get_user_saved_sites_by_ids

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class SiteListForm(BaseModel):
    """Request model for retrieving a paginated list of sites"""
    user_id: Optional[int] = Field(None, description="User ID for personalized results")
    filters: Optional[Dict[str, Any]] = Field(None, description="Filters to apply to the site list")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    # Optional bounds parameters for geographic filtering
    bounds: Optional[tuple[float, float, float, float]] = Field(
        None, 
        description="Map bounds as (west, south, east, north) coordinates"
    )
    include_org_association: bool = Field(False, description="Include organization association data (tags, notes)")
    recruit_status: Optional[str] = Field(
        None,
        description="Filter by recruitment status (e.g. RECRUITING, NOT_YET_RECRUITING, COMPLETED). "
                    "Must be a valid RecruitmentStatus value."
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 123,
                "filters": {
                    "nlq": "find sites for breast cancer", 
                    "conditions": ["breast cancer"],
                    "sponsors": ["Pfizer"],
                    "recruit_status": "RECRUITING",
                    "state": "CA",
                    "city": "San Francisco",
                    "zip": "94103",
                    "country": ["USA", "Canada"],
                    "facility_name": "Mayo Clinic",
                    "nct_id": "NCT04567890",
                    "site_tags": ["teaching_hospital", "level_1_trauma"],
                    "org_id": 123,
                    "site_id": 456,
                    "kitsa_id": "ks-abc12345",
                    "is_recruiting_any_trial": True
                },
                "pagination": {
                    "page": 0,
                    "limit": 20,
                    "sort_by": "name",
                    "sort_dir": "asc"
                },
                "bounds": [-122.51, 37.70, -122.35, 37.81],  # San Francisco area
                "recruit_status": "RECRUITING"
            }
        }
    }

class SiteResponse(BaseModel):
    """Response model for a single site"""
    id                      : int
    profile_id              : str
    kitsa_id                : Optional[str] = None
    name                    : str
    address                 : Optional[str] = None
    city                    : Optional[str] = None
    state                   : Optional[str] = None
    zip                     : Optional[str] = None
    country                 : Optional[str] = None
    latitude                : Optional[float] = None
    longitude               : Optional[float] = None
    primary_photo_url           : Optional[str] = None
    profile_photo_thumbnail_url : Optional[str] = None
    recruiting_trials_count     : Optional[int] = None
    unique_sponsors_count   : Optional[int] = None
    unique_conditions_count : Optional[int] = None
    total_trials_count      : Optional[int] = None
    is_saved                : Optional[bool] = None
    is_verified             : Optional[bool] = None
    is_ehr_connected        : Optional[bool] = None
    all_sponsors            : Optional[List[str]] = None
    all_conditions          : Optional[List[str]] = None


async def handler(form: SiteListForm, db: DBSession):
    try:
        settings = get_settings()
        
        # Create filter processor instance
        filter_processor = SiteFilterProcessor(db)
        
        # Process filters once (this will extract NLQ entities)
        processed_filters = await filter_processor.process_filters(form.filters)

        # Merge top-level recruit_status into processed_filters (takes precedence over filters dict)
        if form.recruit_status is not None:
            recruit_status_upper = form.recruit_status.strip().upper()
            if not SiteStatusManager.is_valid_status(recruit_status_upper):
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Invalid recruit_status '{form.recruit_status}'. "
                            f"Valid values: {sorted(SiteStatusManager.get_all_statuses_list())}",
                    data=None
                )
            processed_filters["recruit_status"] = recruit_status_upper

        # Use bounds directly from form if provided
        bounds = form.bounds
        
        if bounds:
            logger.info(f"Using provided bounds: {bounds}")
        
        # Count total matching sites (for pagination) using processed filters and bounds
        total_sites = await filter_processor.count_filtered_sites(
            processed_filters=processed_filters,
            bounds=bounds
        )
        
        # Get pagination parameters
        page = form.pagination.page
        limit = form.pagination.limit
        sort_by = form.pagination.sort_by
        sort_dir = form.pagination.sort_dir
        
        # Query sites WITHOUT user_id (for caching - is_saved will be False for all)
        # This allows the cache to be shared across users
        sites = await filter_processor.query_sites(
            processed_filters=processed_filters,
            bounds=bounds,
            user_id=None,  # Always None for caching
            page=page,
            limit=limit,
            sort_by=sort_by,
            sort_dir=sort_dir,
            include_org_association=form.include_org_association
        )
        
        # Get saved sites for this user (post-cache operation)
        saved_site_ids = set()
        if form.user_id and sites:
            site_ids = [site.id for site in sites]
            saved_site_ids = await get_user_saved_sites_by_ids(db, form.user_id, site_ids)
        
        # Transform results to response format
        site_responses = []
        for site in sites:
            # Convert SQLAlchemy model directly to a dictionary
            site_data = {
                "id"         : site.id,
                "profile_id" : site.profile_id,
                "kitsa_id"   : site.kitsa_id,
                "name"       : site.name,
                "address"    : site.address,
                "city"       : site.city,
                "state"      : site.state,
                "zip"        : site.zip,
                "country"    : site.country,
                "latitude"   : float(site.latitude) if site.latitude else None,
                "longitude"                 : float(site.longitude) if site.longitude else None,
                "primary_photo_url"         : (
                    settings.s3_key_to_datastore_url(site.primary_photo_url) 
                    if site.primary_photo_url else None
                ),
                "profile_photo_thumbnail_url": (
                    settings.s3_key_to_datastore_url(site.profile_photo_thumbnail_url)
                    if site.profile_photo_thumbnail_url else None
                ),
                "recruiting_trials_count"   : site.recruiting_trials_count,
                "unique_sponsors_count"     : site.unique_sponsors_count,
                "unique_conditions_count"   : site.unique_conditions_count,
                "total_trials_count"        : site.total_trials_count,
                "is_saved"                  : site.id in saved_site_ids,  # Apply user-specific saved status
                "is_verified"               : site.is_verified,
                "is_ehr_connected"          : site.is_ehr_connected,
                "all_sponsors"              : site.all_sponsors,
                "all_conditions"            : site.all_conditions,
            }
            
            # Conditionally include org association data if requested and available
            if form.include_org_association and hasattr(site, 'org_tags'):
                site_data["organization_association"] = {
                    "tags": site.org_tags or [],
                    "notes": site.org_notes if hasattr(site, 'org_notes') else None
                }
           
            site_responses.append(site_data)
        
        # Get pagination metadata as a dictionary
        pagination = get_pagination_dict(
            total_count=total_sites,
            page=page,
            limit=limit
        )
        
        # Return clean JSON response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Sites retrieved successfully",
            data={
                "sites": site_responses,
                "filters": processed_filters,
                "pagination": pagination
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
            #  "nlq": "Show sites recruiting for breast cancer trials from pfizer",
            # "recruit_status": "RECRUITING",
            # "conditions": ["Tumors"],
            # "sponsors": ["Corcept"],
            # "state": "Illinois",
            # "nct_id": "NCT02762981",
            # "facility_name": "01",
            # "site_tags": ["test tags"],
            # "org_id": 1,
            # "site_id": 456,
            # "kitsa_id": "ks-abc12345"
            # "is_recruiting_any_trial": True,
        },
        pagination={
            "page": 0,
            "limit": 1
        }
    )
        
    result = test_handler(handler, request, stage='dev')
    print(result)