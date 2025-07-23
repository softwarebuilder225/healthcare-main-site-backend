from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from typing import Annotated, Dict, Any, Optional, List

from common.db.dependencies import DBSession
from common.auth.dependencies import get_current_user_id

from general.contact_us.handler_general_contact_us import handler as handler_general_contact_us, ContactUsForm
from general.filter_values.handler_general_filter_values import handler as handler_general_filter_values, GeneralFilterValuesForm

general_router = APIRouter()

# Create a type alias for the user_id dependency
UserID = Annotated[int, Depends(get_current_user_id)]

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
    db                  : DBSession,
    module              : str = Query(..., description="Module name to get filter values for"),
    org_uq_id           : Optional[str] = Query(None, description="Filter by organization unique ID (partial match)"),
    selected_org_ids    : Optional[List[str]] = Query(None, description="Selected organization IDs"),
    active_org_id       : Optional[int] = Query(None, description="Currently active organization ID"),
    active_org_type     : Optional[str] = Query(None, description="Type of the active organization"),
    kitsa_admin         : bool = Query(False, description="Whether user is coming from kitsa_admin page (can see all orgs)"),
):
    """
    Get filter values for different modules based on organization and module type
    - **user_id**: ID of the user making the request
    - **module**: Module name to get filter values for (required) - e.g., "kitsa_iam", "trial_finder_dashboard"
    - **org_uq_id**: Filter by organization unique ID (optional)
    - **selected_org_ids**: List of selected organization IDs (optional)
    - **active_org_id**: Currently active organization ID (optional)
    - **active_org_type**: Type of the active organization (optional) - e.g., "kitsa", "sponsor", "site"
    - **kitsa_admin**: Whether user is coming from kitsa_admin page (can see all orgs). Default: False
    
    Returns different filter values based on the module:
    - **kitsa_iam**: Returns organization IDs and information
    - **trial_finder_dashboard**: Returns study phases, types, statuses, countries, and date ranges
    
    Example usage:
    - GET /filter_values?module=kitsa_iam&active_org_type=kitsa&active_org_id=1
    - GET /filter_values?module=trial_finder_dashboard
    """
    # Create the form object from query parameters
    form = GeneralFilterValuesForm(
        user_id             = user_id,
        module              = module,
        org_uq_id           = org_uq_id,
        selected_org_ids    = selected_org_ids,
        active_org_id       = active_org_id,
        active_org_type     = active_org_type,
        kitsa_admin         = kitsa_admin
    )
    
    return await handler_general_filter_values(form, db)
