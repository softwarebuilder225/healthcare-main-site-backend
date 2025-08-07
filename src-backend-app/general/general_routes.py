from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from typing import Annotated, Dict, Any, Optional, List

from common.db.dependencies     import DBSession
from common.auth.dependencies   import get_optional_user_id, get_optional_user_active_org_id, get_optional_user_active_org_role, get_optional_user_active_org_type

from general.contact_us.handler_general_contact_us import handler as handler_general_contact_us, ContactUsForm
from general.filter_values.handler_general_filter_values import handler as handler_general_filter_values, GeneralFilterValuesForm

general_router = APIRouter()

# Create a type alias for the user_id dependency
UserID          = Annotated[int, Depends(get_optional_user_id)]
ActiveOrgId     = Annotated[Optional[int], Depends(get_optional_user_active_org_id)]
UserRole        = Annotated[Optional[str], Depends(get_optional_user_active_org_role)]
ActiveOrgType   = Annotated[Optional[str], Depends(get_optional_user_active_org_type)]


class APIEvent(BaseModel):
    context: Dict[str, Any]
    body: Dict[str, Any]

# Contact US Route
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
@general_router.get("/filter_values", summary="Get filter values for various modules")
async def get_filter_values(
    user_id             : UserID,
    active_org_id       : ActiveOrgId,
    active_org_type     : ActiveOrgType,
    db                  : DBSession,
    module              : str = Query(..., description="Module name to get filter values for"),
    selected_org_ids    : Optional[List[str]] = Query(None, description="Selected organization IDs"),
    kitsa_admin         : bool = Query(False, description="Whether user is coming from kitsa_admin page (can see all orgs)"),
    text_filter         : Optional[str] = Query(None, description="Text filter for searching (required for site_locations module)"),
):
    """
    Get filter values for different modules based on organization and module type
    
    - **user_id**: ID of the user making the request
    - **active_org_id**: Currently active organization ID (optional)
    - **active_org_type**: Type of the active organization (optional) - e.g., "kitsa", "sponsor", "site"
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
    # Create the form object from query parameters
    form = GeneralFilterValuesForm(
        user_id             = user_id,
        active_org_id       = active_org_id,
        active_org_type     = active_org_type,
        module              = module,
        selected_org_ids    = selected_org_ids,
        kitsa_admin         = kitsa_admin,
        text_filter         = text_filter
    )
    
    return await handler_general_filter_values(form, db)