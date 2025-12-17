from fastapi import APIRouter, Path, Query, Depends
from pydantic import BaseModel
from typing import Dict, Any, List, Optional, Annotated

from common.db.dependencies import DBSession
from common.auth.dependencies import OptionalUserContext
from common.models.api_models import StandardResponse, ResponseStatus
from common.cache.route_cache import with_cache
from common.security import with_rate_limit

# Import handlers
from trial_finder.dashboard.handler_trial_finder_dashboard       import handler as handler_trial_finder_dashboard, TrialFinderDashboardForm
from trial_finder.trial_detail.handler_trial_finder_trial_detail import handler as handler_trial_finder_detail, TrialFinderDetailRequest
from trial_finder.statistics.handler_trial_finder_statistics     import handler as handler_trial_finder_statistics, TrialFinderStatisticsForm
from trial_finder.smart_search.handler_trial_finder_smart_search import handler as handler_trial_finder_smart_search, TrialFinderSmartSearchForm

# Create router with prefix and tag
trial_finder_router = APIRouter()


# Trial Finder Dashboard Route
@with_cache(key="trial_finder_dashboard", invalidation_keys= [], ttl=86400)  # 24 hours cache
@with_rate_limit(requests=120, window=60)  # 120 requests per minute
@trial_finder_router.get("/dashboard", summary="Get Trial Finder Dashboard")
async def get_trial_finder_dashboard(
    user_context: OptionalUserContext,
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
    
    # Extract user ID from context (may be None for unauthenticated users)
    user_id = user_context["user_id"] if user_context else None
    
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
@with_cache(key="trial_finder_statistics", invalidation_keys= [], ttl=86400)  # 24 hours cache
@with_rate_limit(requests=120, window=60)  # 120 requests per minute (expensive aggregations)
@trial_finder_router.get("/statistics", summary="Get Trial Finder Statistics")
async def get_trial_finder_statistics(
    user_context: OptionalUserContext,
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
    
    # Extract user ID from context (may be None for unauthenticated users)
    user_id = user_context["user_id"] if user_context else None
    
    # Create the request form
    form = TrialFinderStatisticsForm(
        user_id=user_id,
        all_keywords=all_keywords,
        gender=gender if gender else [],
        age_range=age_range if age_range else {}
    )
    
    # Call the handler
    return await handler_trial_finder_statistics(form, db)


# Trial Finder Smart Search Route
@with_cache(key="trial_finder_smart_search", invalidation_keys= [], ttl=86400)  # 24 hours cache
@with_rate_limit(requests=120, window=60)  # 120 requests per minute
@trial_finder_router.get("/smart_search", summary="Smart Search Clinical Trials")
async def smart_search_trials(
    user_context: OptionalUserContext,
    db: DBSession,
    query: str = Query(..., description="Natural language search query"),
    conditions: Optional[List[str]] = Query(None, description="Conditions to filter by", alias="conditions[]"),
    interventions: Optional[List[str]] = Query(None, description="Interventions to filter by", alias="interventions[]"),
    sponsors: Optional[List[str]] = Query(None, description="Sponsors to filter by", alias="sponsors[]"),
    all_keywords: Optional[List[str]] = Query(None, description="Keywords to search across nct_id, trial_identifier, and keywords fields", alias="all_keywords[]"),
    gender: Optional[List[str]] = Query(None, description="List of genders to filter by (male, female, all)", alias="gender[]"),
    adult: Optional[bool] = Query(None, description="Include adult trials"),
    child: Optional[bool] = Query(None, description="Include child trials"),
    older_adult: Optional[bool] = Query(None, description="Include older adult trials"),
    study_phases: Optional[List[str]] = Query(None, description="Study phases to filter by", alias="study_phases[]"),
    study_types: Optional[List[str]] = Query(None, description="Study types to filter by", alias="study_types[]"),
    trial_statuses: Optional[List[str]] = Query(None, description="Trial statuses to filter by", alias="trial_statuses[]"),
    study_start_date: Optional[str] = Query(None, description="Minimum study start date (YYYY-MM-DD)"),
    country: Optional[str] = Query(None, description="Filter by country (case-insensitive)"),
    page: int = Query(0, ge=0, description="Page number (0-indexed)"),
    limit: int = Query(10, ge=1, le=100, description="Number of results per page")
):
    """
    Perform intelligent search using natural language queries with AI categorization.
    
    This endpoint uses AI to parse natural language queries and automatically categorize
    search terms into appropriate filters (conditions, locations, sponsors, etc.).
    
    Features:
    - Natural language processing of search queries
    - Automatic categorization of search terms
    - Country-based filtering for trials
    - Advanced filtering and statistics
    - Pagination support
    
    Example queries:
    - "breast cancer trials"
    - "trials sponsored by Pfizer"
    - "phase 2 trials for diabetes in adults"
    - "recruiting trials in United States"
    """
    # Build age_range dict from individual parameters
    age_range = {}
    if adult is not None:
        age_range["adult"] = adult
    if child is not None:
        age_range["child"] = child
    if older_adult is not None:
        age_range["older_adult"] = older_adult
    
    # Extract user ID from context (may be None for unauthenticated users)
    user_id = user_context["user_id"] if user_context else None
    
    # Create the request form
    form = TrialFinderSmartSearchForm(
        user_id=user_id,
        query=query,
        conditions=conditions or [],
        interventions=interventions or [],
        sponsors=sponsors or [],
        all_keywords=all_keywords or [],
        gender=gender or [],
        age_range=age_range,
        study_phases=study_phases or [],
        study_types=study_types or [],
        trial_statuses=trial_statuses or [],
        study_start_date=study_start_date,
        country=country,
        page=page,
        limit=limit
    )
    
    # Call the handler
    return await handler_trial_finder_smart_search(form, db)


# Trial Detail Route
@with_cache(key="trial_finder_detail", invalidation_keys= [], ttl=86400)  # 24 hours cache
@with_rate_limit(requests=120, window=60)  # 120 requests per minute
@trial_finder_router.get("/detail/{nct_id}", summary="Get Trial Details")
async def get_trial_detail(
    user_context: OptionalUserContext,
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
    # Extract user ID from context (may be None for unauthenticated users)
    user_id = user_context["user_id"] if user_context else None
    
    request = TrialFinderDetailRequest(nct_id=nct_id, user_id=user_id)
    return await handler_trial_finder_detail(request, db)