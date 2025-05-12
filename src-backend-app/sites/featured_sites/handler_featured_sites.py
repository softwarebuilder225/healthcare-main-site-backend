import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import Depends
from sqlalchemy import select, func, or_, and_, desc, asc, Boolean

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest

# Import the models
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation
from common.sqlalchemy_models.sites.helpers import FeaturedSite, SiteConditions, SiteSponsors
from common.sqlalchemy_models.sites.metrics import SiteStatistics
from common.sqlalchemy_models.user.saved_sites import UserSavedSite

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class FeaturedSitesForm(BaseModel):
    """Request model for retrieving a list of featured sites"""
    user_id: Optional[int] = Field(None, description="User ID for personalized results")
    feature_type: Optional[str] = Field(None, description="Type of featured site (standard, spotlight, partner, etc.)")
    is_active: Optional[bool] = Field(True, description="Whether to return only active featured sites")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 123,
                "feature_type": "spotlight",
                "is_active": True,
                "pagination": {
                    "page": 1,
                    "limit": 10,
                    "sort_by": "display_order",
                    "sort_dir": "asc"
                }
            }
        }
    }


class FeaturedSiteResponse(BaseModel):
    """Response model for a single featured site"""
    id: int
    kitsa_id: str
    name: str
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    zip: Optional[str] = None
    country: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    featured_id: int
    title: Optional[str] = None
    description: Optional[str] = None
    feature_type: str
    display_order: int
    highlight_color: Optional[str] = None
    custom_image_url: Optional[str] = None
    is_active: bool
    is_saved: Optional[bool] = None
    recruitment_status: Optional[str] = None
    recruiting_trials_count: Optional[int] = None
    unique_sponsors_count: Optional[int] = None
    unique_conditions_count: Optional[int] = None
    total_trials_count: Optional[int] = None
    all_sponsors: Optional[List[str]] = None
    all_conditions: Optional[List[str]] = None


class FeaturedSitesResponse(BaseModel):
    """Response model for the featured sites endpoint"""
    sites: List[FeaturedSiteResponse]
    total: int
    page: int
    limit: int
    total_pages: int


async def build_base_query(user_id: Optional[int] = None):
    """Build the base query with site and featured site information"""
    
    # Start with fields common to both with and without user
    base_fields = [
        KitsaSite.id,
        KitsaSite.kitsa_id,
        KitsaSiteNameLocation.name,
        KitsaSiteNameLocation.address,
        KitsaSiteNameLocation.city,
        KitsaSiteNameLocation.state,
        KitsaSiteNameLocation.zip,
        KitsaSiteNameLocation.country,
        KitsaSiteNameLocation.latitude,
        KitsaSiteNameLocation.longitude,
        FeaturedSite.id.label('featured_id'),
        FeaturedSite.title,
        FeaturedSite.description,
        FeaturedSite.feature_type,
        FeaturedSite.display_order,
        FeaturedSite.highlight_color,
        FeaturedSite.custom_image_url,
        FeaturedSite.is_active,
        # Include site statistics
        SiteStatistics.recruitment_status,
        SiteStatistics.recruiting_trials_count,
        SiteStatistics.unique_sponsors_count,
        SiteStatistics.unique_conditions_count,
        SiteStatistics.total_trials_count,
        SiteStatistics.all_sponsors,
        SiteStatistics.all_conditions,
    ]
    
    # If user_id is present, add information about saved sites
    if user_id:
        user_fields = base_fields + [
            # Use func.bool to check if site is saved by the user
            func.bool(UserSavedSite.id != None).label("is_saved")
        ]
        
        base_query = (
            select(*user_fields)
            .select_from(KitsaSite)
            .join(FeaturedSite, KitsaSite.id == FeaturedSite.site_id)
            .join(KitsaSiteNameLocation, 
                  and_(KitsaSite.id == KitsaSiteNameLocation.site_id,
                       KitsaSiteNameLocation.is_primary == True))
            .outerjoin(SiteStatistics, KitsaSite.id == SiteStatistics.site_id)
            # Left join with UserSavedSite to check if the site is saved by this user
            .outerjoin(
                UserSavedSite, 
                and_(
                    UserSavedSite.site_id == KitsaSite.id,
                    UserSavedSite.user_id == user_id
                )
            )
        )
    else:
        # Add is_saved = False when no user_id is provided
        base_fields = base_fields + [
            # Include is_saved as False when no user is logged in
            func.cast(False, Boolean).label("is_saved")
        ]
        
        base_query = (
            select(*base_fields)
            .select_from(KitsaSite)
            .join(FeaturedSite, KitsaSite.id == FeaturedSite.site_id)
            .join(KitsaSiteNameLocation, 
                  and_(KitsaSite.id == KitsaSiteNameLocation.site_id,
                       KitsaSiteNameLocation.is_primary == True))
            .outerjoin(SiteStatistics, KitsaSite.id == SiteStatistics.site_id)
        )
    
    return base_query


async def apply_sorting(query, sort_by: str = None, sort_dir: str = "asc"):
    """Apply sorting to query"""
    if not sort_by:
        # Default sort by display_order
        return query.order_by(FeaturedSite.display_order)
    
    # Define sort field mapping
    sort_fields = {
        "display_order": FeaturedSite.display_order,
        "name": KitsaSiteNameLocation.name,
        "featured_id": FeaturedSite.id,
        "feature_type": FeaturedSite.feature_type,
        "city": KitsaSiteNameLocation.city,
        "state": KitsaSiteNameLocation.state,
        "recruiting_trials_count": SiteStatistics.recruiting_trials_count,
        "total_trials_count": SiteStatistics.total_trials_count,
    }
    
    # Get sort field or default to display_order
    sort_field = sort_fields.get(sort_by, FeaturedSite.display_order)
    
    # Apply sort direction
    if sort_dir.lower() == "desc":
        return query.order_by(sort_field.desc())
    else:
        return query.order_by(sort_field)


async def apply_pagination(query, page: int = 0, limit: int = 20):
    """Apply pagination to query"""
    # Calculate offset from page (0-based) and limit
    offset = page * limit
    return query.offset(offset).limit(limit)


async def handler(form: FeaturedSitesForm, db: DBSession):
    try:
        # Build base query
        query = await build_base_query(form.user_id)
        
        # Apply filters
        filters = []
        
        if form.feature_type:
            filters.append(FeaturedSite.feature_type == form.feature_type)
            
        if form.is_active is not None:
            filters.append(FeaturedSite.is_active == form.is_active)
            
        # Add date filters for active schedule
        current_time = func.current_timestamp()
        filters.append(
            and_(
                or_(FeaturedSite.start_date == None, FeaturedSite.start_date <= current_time),
                or_(FeaturedSite.end_date == None, FeaturedSite.end_date >= current_time)
            )
        )
        
        # Apply all filters
        if filters:
            query = query.where(and_(*filters))
        
        # Count total for pagination
        count_query = select(func.count()).select_from(query.subquery())
        total_sites = await db.execute(count_query)
        total_sites = total_sites.scalar_one() or 0
        
        # Apply sorting
        sort_by = form.pagination.sort_by if form.pagination.sort_by else "display_order"
        sort_dir = form.pagination.sort_dir if form.pagination.sort_dir else "asc"
        query = await apply_sorting(query, sort_by, sort_dir)
        
        # Apply pagination
        query = await apply_pagination(query, form.pagination.page, form.pagination.limit)
        
        # Execute query
        result = await db.execute(query)
        sites = result.all()
        
        # Calculate total pages
        total_pages = (total_sites + form.pagination.limit - 1) // form.pagination.limit
        if total_sites == 0:
            total_pages = 0
            
        # Transform results to response format
        site_responses = []
        for site in sites:
            # Convert SQLAlchemy result to dict
            site_dict = {column: value for column, value in site._mapping.items()}
            
            # Convert latitude and longitude from Decimal to float if not None
            if site_dict["latitude"] is not None:
                site_dict["latitude"] = float(site_dict["latitude"])
            if site_dict["longitude"] is not None:
                site_dict["longitude"] = float(site_dict["longitude"])
                
            site_responses.append(FeaturedSiteResponse(**site_dict))
            
        # Create pagination response
        response = FeaturedSitesResponse(
            sites=site_responses,
            total=total_sites,
            page=form.pagination.page,
            limit=form.pagination.limit,
            total_pages=total_pages
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Featured sites retrieved successfully",
            data=response.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error retrieving featured sites: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving featured sites: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = FeaturedSitesForm(
        user_id=None,
        feature_type="spotlight",
        is_active=True,
        pagination={
            "page": 0,
            "limit": 5,
            "sort_by": "display_order",
            "sort_dir": "asc"
        }
    )
        
    result = test_handler(handler, request, stage='dev')
    print(result)