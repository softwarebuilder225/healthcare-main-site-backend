from fastapi import APIRouter, Path, Query, Depends
from pydantic import BaseModel
from typing import Dict, Any, List, Optional, Annotated

from common.db.dependencies import DBSession
from common.auth.dependencies import get_optional_user_id
from common.models.api_models import StandardResponse, ResponseStatus
from common.cache.redis_dependencies import RedisSession

# Import handlers
from trial_finder.dashboard.handler_trial_finder_dashboard       import handler as handler_trial_finder_dashboard, TrialFinderDashboardForm
from trial_finder.trial_detail.handler_trial_finder_trial_detail import handler as handler_trial_finder_detail, TrialFinderDetailRequest
from trial_finder.statistics.handler_trial_finder_statistics     import handler as handler_trial_finder_statistics, TrialFinderStatisticsForm

# Create router with prefix and tag
trial_finder_router = APIRouter()

UserID = Annotated[int, Depends(get_optional_user_id)]


# Trial Finder Dashboard Route
@trial_finder_router.get("/dashboard", summary="Get Trial Finder Dashboard")
async def get_trial_finder_dashboard(
    user_id: UserID,
    db: DBSession,
    all_keywords: Optional[str] = Query(None, description="Keywords to search across conditions, interventions, keywords, and NCT ID"),
    gender: Optional[List[str]] = Query(None, description="List of genders to filter by (male, female, all)"),
    adult: Optional[bool] = Query(None, description="Include adult trials"),
    child: Optional[bool] = Query(None, description="Include child trials"),
    older_adult: Optional[bool] = Query(None, description="Include older adult trials"),
    page: int = Query(0, ge=0, description="Page number (0-indexed)"),
    limit: int = Query(10, ge=1, le=100, description="Number of results per page")
):
    """
    Get a paginated list of clinical trials with filtering options.
    
    - **all_keywords**: Search term to match against conditions, interventions, keywords, or NCT ID
    - **gender**: List of genders to filter by (male, female, all)
    - **adult**: Include trials for adults
    - **child**: Include trials for children
    - **older_adult**: Include trials for older adults
    - **page/limit**: Pagination controls
    """
    # Build age_range dict from individual parameters
    age_range = {}
    if adult is not None:
        age_range["adult"] = adult
    if child is not None:
        age_range["child"] = child
    if older_adult is not None:
        age_range["older_adult"] = older_adult
    
    # Create the request form
    form = TrialFinderDashboardForm(
        user_id=user_id,
        all_keywords=all_keywords,
        gender=gender if gender else [],
        age_range=age_range if age_range else {},
        page=page,
        limit=limit
    )
    
    # Call the handler
    return await handler_trial_finder_dashboard(form, db)


# Trial Finder Statistics Route
@trial_finder_router.get("/statistics", summary="Get Trial Finder Statistics")
async def get_trial_finder_statistics(
    user_id: UserID,
    db: DBSession,
    all_keywords: Optional[str] = Query(None, description="Keywords to search across conditions, interventions, keywords, and NCT ID"),
    gender: Optional[List[str]] = Query(None, description="List of genders to filter by (male, female, all)"),
    adult: Optional[bool] = Query(None, description="Include adult trials"),
    child: Optional[bool] = Query(None, description="Include child trials"),
    older_adult: Optional[bool] = Query(None, description="Include older adult trials")
):
    """
    Get aggregate statistics for clinical trials with filtering options.
    
    Returns:
    - Total number of trials matching filters
    - Total number of unique sponsors
    - Total number of unique conditions  
    - Total number of unique facilities
    
    - **all_keywords**: Search term to match against conditions, interventions, keywords, or NCT ID
    - **gender**: List of genders to filter by (male, female, all)
    - **adult**: Include trials for adults
    - **child**: Include trials for children
    - **older_adult**: Include trials for older adults
    """
    # Build age_range dict from individual parameters
    age_range = {}
    if adult is not None:
        age_range["adult"] = adult
    if child is not None:
        age_range["child"] = child
    if older_adult is not None:
        age_range["older_adult"] = older_adult
    
    # Create the request form
    form = TrialFinderStatisticsForm(
        user_id=user_id,
        all_keywords=all_keywords,
        gender=gender if gender else [],
        age_range=age_range if age_range else {}
    )
    
    # Call the handler
    return await handler_trial_finder_statistics(form, db)


# Trial Detail Route
@trial_finder_router.get("/detail/{nct_id}", summary="Get Trial Details")
async def get_trial_detail(
    user_id: UserID,
    db: DBSession,
    nct_id: str = Path(..., description="NCT ID of the trial to retrieve details for")
):
    """
    Get comprehensive information about a specific clinical trial including:
    - Study information
    - Eligibility criteria
    - Brief summary
    - Sponsors
    - Conditions
    - Facilities and contacts
    - Study design and outcomes
    - Keywords
    - Interventions
    
    - **nct_id**: The NCT ID of the trial to retrieve detailed information for
    """
    request = TrialFinderDetailRequest(nct_id=nct_id, user_id=user_id)
    return await handler_trial_finder_detail(request, db)