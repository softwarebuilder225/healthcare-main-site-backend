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
                    "is_favorite": True,
                    "group_id": 123,
                    "tag_ids": [456, 789],
                    "search": "cancer research"
                }
            }
        }
    }

async def handler(form: GetSavedSiteForm, db: DBSession):
    """
    Get all saved sites for a user with pagination and filtering
    
    Args:
        form (GetSavedSiteForm): Form containing user_id, pagination, and filter parameters
        db (DBSession): Database session
    """
    try:
        user_id = form.user_id
        page = form.page
        limit = form.limit
        filters = form.filters or {}
        
        # Start building the base query
        base_query = select(UserSavedSite).where(UserSavedSite.user_id == user_id)
        
        # Apply filters if provided
        if filters.get("is_favorite") is not None:
            base_query = base_query.filter(UserSavedSite.is_favorite == filters["is_favorite"])
            
        if filters.get("group_id"):
            base_query = base_query.filter(UserSavedSite.group_id == filters["group_id"])
            
        if filters.get("tag_ids"):
            # This requires a more complex query with joins
            # For simplicity, we'll filter post-query for tags
            tag_ids = set(filters["tag_ids"])
        else:
            tag_ids = None
        
        # Get total count for pagination info (with filters applied)
        count_query = base_query
        count_result = await db.execute(count_query)
        all_items = count_result.scalars().all()
        
        # Apply tag filtering if needed (post-query)
        if tag_ids:
            filtered_items = [item for item in all_items if 
                             any(tag.id in tag_ids for tag in item.tags)]
            total_count = len(filtered_items)
        else:
            total_count = len(all_items)
        
        # Add pagination and fetch with relationships
        full_query = base_query.options(
            joinedload(UserSavedSite.site).joinedload(KitsaSite.locations),
            joinedload(UserSavedSite.site).joinedload(KitsaSite.statistics),
            joinedload(UserSavedSite.group),
            joinedload(UserSavedSite.tags)
        ).offset(page * limit).limit(limit)
        
        result = await db.execute(full_query)
        # Add unique() call to deduplicate rows from collection joins
        saved_sites = result.unique().scalars().all()
        
        # Apply tag filtering post-query if needed
        if tag_ids:
            saved_sites = [site for site in saved_sites if 
                          any(tag.id in tag_ids for tag in site.tags)]
            
        # Apply text search if provided
        if filters.get("search"):
            search_term = filters["search"].lower()
            saved_sites = [site for site in saved_sites if
                          (site.notes and search_term in site.notes.lower()) or
                          any(search_term in tag.name.lower() for tag in site.tags) or
                          (site.site and site.site.locations and any(
                              search_term in loc.name.lower() for loc in site.site.locations
                          ))]
        
        # Format the response
        sites_data = []
        for saved_site in saved_sites:
            # Get site name and location information from primary location
            site_name = "Unknown Site"
            primary_location = None
            
            if saved_site.site and saved_site.site.locations:
                for location in saved_site.site.locations:
                    if location.is_primary:
                        primary_location = location
                        site_name = location.name
                        break
                
                # If no primary location found, use the first one
                if not primary_location and saved_site.site.locations:
                    primary_location = saved_site.site.locations[0]
                    site_name = primary_location.name
            
            # Extract site details
            site_data = {
                "id": saved_site.id,
                "site_id": saved_site.site_id,
                "site": {
                    "id": saved_site.site_id,
                    "name": site_name,
                    "kitsa_id": saved_site.site.kitsa_id if saved_site.site else None,
                    "profile_id": saved_site.site.profile_id if saved_site.site else None,
                    "website_url": saved_site.site.website_url if saved_site.site else None,
                    "phone": saved_site.site.phone if saved_site.site else None,
                    "email": saved_site.site.email if saved_site.site else None,
                    "location": {
                        "name": primary_location.name if primary_location else None,
                        "address": primary_location.address if primary_location else None,
                        "address2": primary_location.address2 if primary_location else None,
                        "city": primary_location.city if primary_location else None,
                        "state": primary_location.state if primary_location else None,
                        "zip": primary_location.zip if primary_location else None,
                        "country": primary_location.country if primary_location else None,
                        "hours_of_operation": primary_location.hours_of_operation if primary_location else None
                    } if primary_location else None,
                    "statistics": {
                        "recruitment_status": saved_site.site.statistics.recruitment_status if saved_site.site and saved_site.site.statistics else None,
                        "active_trials_count": saved_site.site.statistics.active_trials_count if saved_site.site and saved_site.site.statistics else None,
                        "unique_sponsors_count": saved_site.site.statistics.unique_sponsors_count if saved_site.site and saved_site.site.statistics else None,
                        "unique_conditions_count": saved_site.site.statistics.unique_conditions_count if saved_site.site and saved_site.site.statistics else None,
                        "top_conditions_manual": saved_site.site.statistics.top_conditions_manual if saved_site.site and saved_site.site.statistics else None,
                        "top_sponsors_manual": saved_site.site.statistics.top_sponsors_manual if saved_site.site and saved_site.site.statistics else None,
                        "total_patients_manual": saved_site.site.statistics.total_patients_manual if saved_site.site and saved_site.site.statistics else None
                    } if saved_site.site else None
                },
                "is_favorite": saved_site.is_favorite,
                "notes": saved_site.notes,
                "created_at": saved_site.created_at,
                "updated_at": saved_site.updated_at,
                "group": {
                    "id": saved_site.group.id,
                    "name": saved_site.group.name,
                    "description": saved_site.group.description
                } if saved_site.group else None,
                "tags": [
                    {
                        "id": tag.id,
                        "name": tag.name,
                        "color": tag.color
                    } for tag in saved_site.tags
                ]
            }
            
            sites_data.append(site_data)
        
        # Calculate pagination info (using 0-based indexing)
        total_pages = (total_count + limit - 1) // limit if total_count > 0 else 1
        has_next = page < total_pages - 1  # Adjusted for 0-based indexing
        has_prev = page > 0
        
        # Streamlined response with pagination info
        response_data = {
            "saved_sites": sites_data,
            "pagination": {
                "total_sites": total_count,
                "total_pages": total_pages,
                "current_page": page,
                "page_size": limit,
                "has_next": has_next,
                "has_prev": has_prev
            }
        }
        
        # Extract unique conditions from top_conditions_manual
        unique_conditions = set()
        for site_data in sites_data:
            stats = site_data.get("site", {}).get("statistics", {})
            if stats and stats.get("top_conditions_manual"):
                for condition_entry in stats["top_conditions_manual"]:
                    if isinstance(condition_entry, dict) and "condition_name" in condition_entry:
                        unique_conditions.add(condition_entry["condition_name"])
        
        # Extract unique sponsor names from top_sponsors_manual
        unique_sponsors = set()
        for site_data in sites_data:
            stats = site_data.get("site", {}).get("statistics", {})
            if stats and stats.get("top_sponsors_manual"):
                sponsor_list = stats["top_sponsors_manual"]
                # Check if it's a list/array of dictionaries
                if isinstance(sponsor_list, list):
                    for sponsor_entry in sponsor_list:
                        if isinstance(sponsor_entry, dict) and "sponsor_name" in sponsor_entry:
                            unique_sponsors.add(sponsor_entry["sponsor_name"])
                            logger.debug(f"Added sponsor: {sponsor_entry['sponsor_name']}")
                # Log unexpected structure to debug
                else:
                    logger.debug(f"Unexpected top_sponsors_manual structure: {sponsor_list}")
        
        # Add to response data
        response_data["conditions"] = sorted(list(unique_conditions))
        response_data["sponsors"] = sorted(list(unique_sponsors))
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Saved sites retrieved successfully",
            data=response_data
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
        limit=10,
        filters={
            "is_favorite": None,
            "search": None
        }
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)