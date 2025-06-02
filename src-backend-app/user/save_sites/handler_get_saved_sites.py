import logging
from typing import Optional, List, Dict, Any
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.orm import joinedload
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.saved_sites import UserSavedSite, SavedSiteTag, SavedSiteGroup
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation
from common.sqlalchemy_models.sites.metrics import SiteStatistics
from common.utils.pagination import get_pagination_dict
from common.utils.site_filter_processor import SiteFilterProcessor

# Set up logging
logger = logging.getLogger(__name__)

class GetSavedSiteForm(BaseModel):
    user_id: int = Field(..., description="User ID to get saved sites for")
    page: int = Field(0, ge=0, description="Page number (0-based indexing)")
    limit: int = Field(20, ge=1, le=100, description="Number of items per page")
    filters: Optional[Dict[str, Any]] = Field(None, description="Optional filters to apply")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "page": 0,
                "limit": 20,
                "filters": {
                    "group_id": 123,
                    "tag_ids": [456, 789],
                    "search": "cancer research",
                    # New trial-centric filters
                    "nlq": "find breast cancer trials from Pfizer",
                    "conditions": ["breast cancer"],
                    "sponsors": ["Pfizer"],
                    "recruit_status": "RECRUITING",
                    "state": "CA",
                    "city": "San Francisco",
                    "facility_name": "Mayo Clinic",
                    "nct_id": "NCT04567890"
                }
            }
        }
    }

async def handler(form: GetSavedSiteForm, db: DBSession):
    """
    Get all saved sites for a user with pagination and advanced filtering
    
    Args:
        form (GetSavedSiteForm): Form containing user_id, pagination, and filter parameters
        db (DBSession): Database session
    """
    try:
        user_id = form.user_id
        page = form.page
        limit = form.limit
        filters = form.filters or {}
        
        # Create filter processor instance
        filter_processor = SiteFilterProcessor(db)
        
        # Process filters (this will extract NLQ entities and normalize filters)
        processed_filters = await filter_processor.process_filters(filters)
        
        # Count total matching saved sites
        total_count = await filter_processor.count_filtered_sites(
            processed_filters=processed_filters,
            user_id=user_id,
            for_saved_sites=True
        )
        
        # Query saved sites with all filters applied
        saved_sites = await filter_processor.query_sites(
            processed_filters=processed_filters,
            user_id=user_id,
            page=page,
            limit=limit,
            sort_by="saved_at",  # Default sort by when saved
            sort_dir="desc",
            for_saved_sites=True
        )
        
        # Now we need to get the tags and groups for these saved sites
        # Get the saved site IDs to fetch tags and groups
        saved_site_ids = [site.saved_site_id for site in saved_sites]
        
        if saved_site_ids:
            # Fetch tags for these saved sites
            tags_query = select(UserSavedSite).options(
                joinedload(UserSavedSite.tags),
                joinedload(UserSavedSite.group)
            ).where(UserSavedSite.id.in_(saved_site_ids))
            
            tags_result = await db.execute(tags_query)
            saved_sites_with_tags = {
                saved_site.id: saved_site 
                for saved_site in tags_result.unique().scalars().all()
            }
        else:
            saved_sites_with_tags = {}
        
        # Apply tag filtering post-query if needed (for complex tag logic)
        if tag_ids := processed_filters.get("tag_ids"):
            tag_ids_set = set(tag_ids)
            filtered_sites = []
            for site in saved_sites:
                saved_site_with_tags = saved_sites_with_tags.get(site.saved_site_id)
                if saved_site_with_tags and any(tag.id in tag_ids_set for tag in saved_site_with_tags.tags):
                    filtered_sites.append(site)
            saved_sites = filtered_sites
            # Recalculate total count for tag filtering
            all_saved_sites = await filter_processor.query_sites(
                processed_filters={k: v for k, v in processed_filters.items() if k != "tag_ids"},
                user_id=user_id,
                for_saved_sites=True
            )
            total_count = sum(1 for site in all_saved_sites 
                            if saved_sites_with_tags.get(site.saved_site_id) and 
                            any(tag.id in tag_ids_set for tag in saved_sites_with_tags.get(site.saved_site_id).tags))
        
        # Format the response
        sites_data = []
        for saved_site in saved_sites:
            saved_site_with_tags = saved_sites_with_tags.get(saved_site.saved_site_id)
            
            # Extract site details - now we have all the data from the query
            site_data = {
                "id": saved_site.saved_site_id,
                "site_id": saved_site.site_id,
                "site": {
                    "id": saved_site.site_id,
                    "name": saved_site.name,
                    "profile_id": saved_site.profile_id,
                    "location": {
                        "name": saved_site.name,
                        "address": saved_site.address,
                        "city": saved_site.city,
                        "state": saved_site.state,
                        "zip": saved_site.zip,
                        "country": saved_site.country,
                        "latitude": float(saved_site.latitude) if saved_site.latitude else None,
                        "longitude": float(saved_site.longitude) if saved_site.longitude else None,
                    },
                    "statistics": {
                        "recruiting_trials_count": saved_site.recruiting_trials_count,
                        "total_trials_count": saved_site.total_trials_count,
                        "unique_sponsors_count": saved_site.unique_sponsors_count,
                        "unique_conditions_count": saved_site.unique_conditions_count,
                        "conditions": saved_site.all_conditions,
                        "sponsors": saved_site.all_sponsors,
                    }
                },
                "notes": saved_site.notes,
                "created_at": saved_site.saved_at,
                "updated_at": saved_site.saved_updated_at,
                "group": {
                    "id": saved_site_with_tags.group.id if saved_site_with_tags and saved_site_with_tags.group else None,
                    "name": saved_site_with_tags.group.name if saved_site_with_tags and saved_site_with_tags.group else None,
                    "description": saved_site_with_tags.group.description if saved_site_with_tags and saved_site_with_tags.group else None
                } if saved_site_with_tags and saved_site_with_tags.group else None,
                "tags": [
                    {
                        "id": tag.id,
                        "name": tag.name,
                        "color": tag.color
                    } for tag in (saved_site_with_tags.tags if saved_site_with_tags else [])
                ]
            }
            
            sites_data.append(site_data)
        
        # Get pagination metadata as a dictionary
        pagination = get_pagination_dict(
            total_count=total_count,
            page=page,
            limit=limit
        )
        
        # Return clean JSON response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Saved sites retrieved successfully",
            data={
                "saved_sites": sites_data,
                "filters": processed_filters,  # Return processed filters so client knows what was applied
                "pagination": pagination
            }
        )
        
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving saved sites: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while processing your request"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error retrieving saved sites: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing your request"
        )
    
if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetSavedSiteForm(
        user_id=1,
        page=0, 
        limit=5,
        filters={
            # "nlq": "breast cancer trials from Pfizer",
            "conditions": ["Lymphoma"],
            # "sponsors": ["Behring"],
            # "search": "cancer research",
            # "facility_name": "Abamson",
        }
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)