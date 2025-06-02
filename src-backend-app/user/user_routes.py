import logging
from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import Annotated, Optional, List

from common.db.dependencies import DBSession
from common.auth.dependencies import get_current_user_id

# Import handlers
from user.profile.handler_get_user_profile          import handler as get_profile_handler
from user.profile.handler_put_user_profile          import handler as put_profile_handler, UserProfileContactForm
from user.save_sites.handler_get_saved_sites        import handler as get_saved_sites_handler, GetSavedSiteForm
from user.save_sites.handler_put_saved_sites        import handler as put_saved_sites_handler, SaveSiteForm
from user.data_deletion.handler_user_data_deletion  import handler as data_deletion_handler, UserDataDeletionForm

# Import new organization-related handlers
from user.organizations.handler_get_active_org      import handler as get_active_org_handler
from user.organizations.handler_set_active_org      import handler as set_active_org_handler, SetActiveOrgForm
from user.organizations.handler_get_user_orgs       import handler as get_user_orgs_handler, GetUserOrgsForm

logger = logging.getLogger(__name__)

# Create router
user_router = APIRouter()

# Create a type alias for the user_id dependency
UserID = Annotated[int, Depends(get_current_user_id)]

# --------------------------------------
# User Profile - Update and Get
# --------------------------------------
@user_router.put("/profile")
async def update_profile(profile_data: UserProfileContactForm, 
                         user_id: UserID, 
                         db: DBSession):

    profile_data.user_id = user_id
    return await put_profile_handler(profile_data, db)

@user_router.get("/profile")
async def get_profile(user_id: UserID, db: DBSession):
    return await get_profile_handler(user_id, db)
 

# --------------------------------------
# Saved Sites - Update and Get
# --------------------------------------
@user_router.put("/saved-sites")
async def update_saved_sites(site_data: SaveSiteForm, 
                             user_id: UserID, 
                             db: DBSession):

    site_data.user_id = user_id
    return await put_saved_sites_handler(site_data, db)


@user_router.get("/saved-sites")
async def get_saved_sites(
    user_id: UserID, 
    db: DBSession,
    page: int = 0, 
    limit: int = 20,

    group_id        : Optional[int]         = Query(None, description="Filter by group ID"),
    tag_ids         : Optional[str]         = Query(None, description="Filter by tag IDs (comma-separated)"),
    search          : Optional[str]         = Query(None, description="Search term for notes, or tags"),

    nlq             : Optional[str]         = Query(None, description="Natural language query for filtering saved sites"),
    conditions      : Optional[List[str]]   = Query(None, description="List of medical conditions to filter by"),
    sponsors        : Optional[List[str]]   = Query(None, description="List of sponsors to filter by"),
    recruit_status  : Optional[str]         = Query(None, description="Trial recruitment status to filter by"),
    state           : Optional[str]         = Query(None, description="State/province to filter by"),
    city            : Optional[str]         = Query(None, description="City to filter by"),
    zip             : Optional[str]         = Query(None, description="ZIP/postal code to filter by"),
    country         : Optional[str]         = Query(None, description="Country to filter by"),
    facility_name   : Optional[str]         = Query(None, description="Filter by facility name (partial match)"),
    nct_id          : Optional[str]         = Query(None, description="Filter by NCT ID (partial match)"),
):
    """
    Get saved sites with optional filtering and pagination
    
    - **page**: Page number (0-based indexing)
    - **limit**: Number of items per page (max 100)

    - **group_id**: Filter by group ID
    - **tag_ids**: Comma-separated list of tag IDs
    - **search**: Search term for notes, or tags
    
    - **nlq**: Natural language query (e.g., "breast cancer trials from Pfizer")
    - **conditions**: List of specific medical conditions
    - **sponsors**: List of trial sponsors
    - **recruit_status**: Recruitment status of the trial
    - **state/city/zip/country**: Location filters
    - **facility_name**: Filter by facility name (partial match)
    - **nct_id**: Filter by NCT ID (partial match)
    """
    # Process tag_ids if provided
    processed_tag_ids = [int(tag_id) for tag_id in tag_ids.split(',')] if tag_ids else None
    
    # Build filters dictionary
    filters = {}
    if group_id:
        filters["group_id"] = group_id
    if processed_tag_ids:
        filters["tag_ids"] = processed_tag_ids
    if search:
        filters["search"] = search  
    if nlq:
        filters["nlq"] = nlq
    if conditions:
        filters["conditions"] = conditions
    if sponsors:
        filters["sponsors"] = sponsors
    if recruit_status:
        filters["recruit_status"] = recruit_status
    if state:
        filters["state"] = state
    if city:
        filters["city"] = city
    if zip:
        filters["zip"] = zip
    if country:
        filters["country"] = country
    if facility_name:
        filters["facility_name"] = facility_name
    if nct_id:
        filters["nct_id"] = nct_id
    
    # Create the form object
    form = GetSavedSiteForm(
        user_id=user_id,
        page=page,
        limit=limit,
        filters=filters
    )
    
    return await get_saved_sites_handler(form, db)


# --------------------------------------
# Organizations - Active Organization
# --------------------------------------
@user_router.get("/org/get_active")
async def get_active_organization(user_id: UserID, db: DBSession):
    """Get the user's currently active organization"""
    return await get_active_org_handler(user_id, db)

@user_router.put("/org/update_active")
async def set_active_organization(
    org_data: SetActiveOrgForm,
    user_id: UserID,
    db: DBSession
):
    """Set the user's active organization"""
    org_data.user_id = user_id
    return await set_active_org_handler(org_data, db)

@user_router.get("/orgs")
async def get_user_organizations(
    user_id: UserID,
    db: DBSession,
    name: Optional[str] = None,
    org_type: Optional[str] = None
):
    """
    Get all organizations the user is a member of
    
    Query parameters:
    - **name**: Filter by name (partial match)
    - **org_type**: Filter by organization type
    """
    # Create the form object from query parameters
    form = GetUserOrgsForm(
        user_id=user_id,
        name=name,
        org_type=org_type
    )
    
    return await get_user_orgs_handler(form, db)


# --------------------------------------
# Data Deletion - Request
# --------------------------------------

# Request data deletion endpoint
@user_router.post("/data-deletion")
async def request_data_deletion(deletion_data: UserDataDeletionForm, user_id: UserID, db: DBSession):
    """Request user data deletion - requires authentication"""
    return await data_deletion_handler(deletion_data, user_id, db)