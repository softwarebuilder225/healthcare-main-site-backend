from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from typing import Annotated, Dict, Any, Optional, List

from common.db.dependencies     import DBSession
from common.auth.dependencies   import OptionalUserContext
from common.security            import with_rate_limit
from common.cache.route_cache   import with_cache

from general.contact_us.handler_general_contact_us import handler as handler_general_contact_us, ContactUsForm
from general.filter_values.handler_general_filter_values import handler as handler_general_filter_values, GeneralFilterValuesForm
from general.filter_values.handler_specific_filter_values import handler as handler_specific_filter_values, SpecificFilterValuesForm

general_router = APIRouter()

# OLD type aliases - REMOVED
# UserID = Annotated[int, Depends(get_optional_user_id)]
# ActiveOrgId = Annotated[Optional[int], Depends(get_optional_user_active_org_id)]
# UserRole = Annotated[Optional[str], Depends(get_optional_user_active_org_role)]
# ActiveOrgType = Annotated[Optional[str], Depends(get_optional_user_active_org_type)]


class APIEvent(BaseModel):
    context: Dict[str, Any]
    body: Dict[str, Any]

# Contact US Route
@with_rate_limit(requests=5, window=300)  # 5 contact form submissions per 5 minutes to prevent spam
@general_router.post("/contact_us", summary="Contact Us form for the website")
async def contact_us(request: ContactUsForm):
    """
    Submit a contact form request
    
    - **name**: Full name (required)
    - **company**: Valid email address (required)
    - **role**: The message content (required)
    - **email**: Category of inquiry (required)
    - **message**: Category of inquiry (required)
    - **recipient**: Category of inquiry (optional) - By Default mails are sent to contact@kitsa.com
    """
    return await handler_general_contact_us(request)

# Filter Values Route
@with_rate_limit(requests=60, window=60)  # 30 requests per minute for filter data
@general_router.get("/filter_values", summary="Get filter values for various modules")
@with_cache(key="website/general/filter_values", invalidation_keys=[], ttl=604800)  # Cache for 7 days
async def get_filter_values(
    user_context: OptionalUserContext,  # Optional authentication
    db: DBSession,
    module              : str = Query(..., description="Module name to get filter values for"),
    selected_org_ids    : Optional[List[str]] = Query(None, description="Selected organization IDs"),
    kitsa_admin         : bool = Query(False, description="Whether user is coming from kitsa_admin page (can see all orgs)"),
    text_filter         : Optional[str] = Query(None, description="Text filter for searching (required for site_locations module)"),
    trial_id            : Optional[int] = Query(None, description="Trial ID for context-specific filters (optional)"),
):
    """
    Get filter values for different modules based on organization and module type
    
    - **user_context**: Optional user authentication context
    - **module**: Module name to get filter values for (required) - e.g., "user_management", "trial_finder_dashboard", "site_locations"
    - **selected_org_ids**: List of selected organization IDs (optional)
    - **kitsa_admin**: Whether user is coming from kitsa_admin page (can see all orgs). Default: False
    - **text_filter**: Text filter for searching (required for site_locations module)
    
    Returns different filter values based on the module:
    - **user_management**: Returns organization IDs and information
    - **trial_finder_dashboard**: Returns study phases, types, statuses, countries, and date ranges
    - **site_locations**: Returns filtered list of sites with names and IDs (requires text_filter ≥ 3 chars)
    
    Example usage:
    - GET /filter_values?module=user_management&active_org_type=kitsa&active_org_id=1
    - GET /filter_values?module=trial_finder_dashboard
    - GET /filter_values?module=site_locations&text_filter=hospital
    """
    # Extract user context data (may be None for unauthenticated requests)
    user_id = user_context["user_id"] if user_context else None
    active_org_id = user_context.get("active_org_id") if user_context else None
    active_org_type = user_context.get("org_type") if user_context else None
    
    # Create the form object from query parameters
    form = GeneralFilterValuesForm(
        user_id             = user_id,
        active_org_id       = active_org_id,
        active_org_type     = active_org_type,
        module              = module,
        selected_org_ids    = selected_org_ids,
        kitsa_admin         = kitsa_admin,
        text_filter         = text_filter,
        trial_id            = trial_id
    )
    
    return await handler_general_filter_values(form, db)


# Filter route for Values that are changed frequently
@with_rate_limit(requests=60, window=60)
@general_router.get("/specific/filter_values", summary="Get filter values for various modules")
@with_cache(key="website/specific/filter_values", invalidation_keys=[])
async def get_specific_filter_values(
    user_context: OptionalUserContext,  # Optional authentication
    db: DBSession,
    module              : str = Query(..., description="Module name to get filter values for"),
    selected_org_ids    : Optional[List[str]] = Query(None, description="Selected organization IDs"),
    kitsa_admin         : bool = Query(False, description="Whether user is coming from kitsa_admin page (can see all orgs)"),
    text_filter         : Optional[str] = Query(None, description="Text filter for searching (required for site_locations module)"),
    trial_id            : Optional[int] = Query(None, description="Trial ID for context-specific filters (optional)"),
):
    """
    Get filter values for different modules based on organization and module type
    
    - **user_context**: Optional user authentication context
    - **module**: Module name to get filter values for (required) - e.g., "user_management", "trial_finder_dashboard", "site_locations"
    - **selected_org_ids**: List of selected organization IDs (optional)
    - **kitsa_admin**: Whether user is coming from kitsa_admin page (can see all orgs). Default: False
    - **text_filter**: Text filter for searching (required for site_locations module)
    
    Returns different filter values based on the module:
    - **user_management**: Returns organization IDs and information
    - **trial_finder_dashboard**: Returns study phases, types, statuses, countries, and date ranges
    - **site_locations**: Returns filtered list of sites with names and IDs (requires text_filter ≥ 3 chars)
    
    Example usage:
    - GET /general/specific/filter_values?module=user_management&active_org_type=kitsa&active_org_id=1
    """
    # Extract user context data (may be None for unauthenticated requests)
    user_id = user_context["user_id"] if user_context else None
    active_org_id = user_context.get("active_org_id") if user_context else None
    active_org_type = user_context.get("org_type") if user_context else None
    
    # Create the form object from query parameters
    form = SpecificFilterValuesForm(
        user_id             = user_id,
        active_org_id       = active_org_id,
        active_org_type     = active_org_type,
        module              = module,
        selected_org_ids    = selected_org_ids,
        kitsa_admin         = kitsa_admin,
        text_filter         = text_filter,
        trial_id            = trial_id
    )
    
    return await handler_specific_filter_values(form, db)
