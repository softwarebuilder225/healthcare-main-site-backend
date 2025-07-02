from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from typing import Dict, Any, Optional, List

from common.db.dependencies import DBSession

from general.contact_us.handler_general_contact_us import handler as handler_general_contact_us, ContactUsForm
from general.filter_values.handler_general_filter_values import handler as handler_general_filter_values, GeneralFilterValuesForm

general_router = APIRouter()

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
    db: DBSession,
    module: str = Query(..., description="Module name to get filter values for"),
    org_id: Optional[int] = Query(None, description="Organization ID"),
    selected_org_ids: Optional[List[str]] = Query(None, description="Selected organization IDs"),
    active_org_id: Optional[int] = Query(None, description="Currently active organization ID"),
    active_org_type: Optional[str] = Query(None, description="Type of the active organization")
):
    """
    Get filter values for different modules based on organization and module type
    
    - **module**: Module name to get filter values for (required) - e.g., "kitsa_iam", "trial_finder_dashboard"
    - **org_id**: Organization ID (optional)
    - **selected_org_ids**: List of selected organization IDs (optional)
    - **active_org_id**: Currently active organization ID (optional)
    - **active_org_type**: Type of the active organization (optional) - e.g., "kitsa", "sponsor", "site"
    
    Returns different filter values based on the module:
    - **kitsa_iam**: Returns organization IDs and information
    - **trial_finder_dashboard**: Returns study phases, types, statuses, countries, and date ranges
    
    Example usage:
    - GET /filter_values?module=kitsa_iam&active_org_type=kitsa&active_org_id=1
    - GET /filter_values?module=trial_finder_dashboard
    """
    # Create the form object from query parameters
    form = GeneralFilterValuesForm(
        module=module,
        org_id=org_id,
        selected_org_ids=selected_org_ids,
        active_org_id=active_org_id,
        active_org_type=active_org_type
    )
    
    return await handler_general_filter_values(form, db)
