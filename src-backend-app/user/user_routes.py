import logging
from fastapi import APIRouter, Request, Query, UploadFile, File
from fastapi.responses import JSONResponse
from typing import Optional, List

from common.db.dependencies import DBSession
from common.auth.dependencies import CurrentUserContext, extract_session_info_from_request

# Import handlers
from user.profile.handler_get_user_profile          import handler as get_profile_handler
from user.profile.handler_put_user_profile          import handler as put_profile_handler, UserProfileContactForm
from user.profile.handler_put_user_profile_photo    import handler as put_profile_photo_handler, UserProfilePhotoForm
from user.profile.handler_delete_user_profile_photo import handler as delete_profile_photo_handler
from user.save_sites.handler_get_saved_sites        import handler as get_saved_sites_handler, GetSavedSiteForm
from user.save_sites.handler_put_saved_sites        import handler as put_saved_sites_handler, SaveSiteForm
from user.data_deletion.handler_user_data_deletion  import handler as data_deletion_handler, UserDataDeletionForm

# Import new organization-related handlers
from user.organizations.handler_get_active_org      import handler as get_active_org_handler
from user.organizations.handler_set_active_org      import handler as set_active_org_handler, SetActiveOrgForm
from user.organizations.handler_get_user_orgs       import handler as get_user_orgs_handler, GetUserOrgsForm
from user.tc_accept.handler_add_user_tc_accept      import handler as handler_add_user_tc_accept, TermsConditionsAcceptForm
from user.tc_accept.handler_get_latest_tems_conds_def import handler as handler_get_latest_terms_conditions_def, GetLatestTermsConditionsDefForm
from common.utils.config_settings import get_settings

logger = logging.getLogger(__name__)

# Create router
user_router = APIRouter()

# --------------------------------------
# User Profile - Update and Get
# --------------------------------------
@user_router.put("/profile")
async def update_profile(profile_data: UserProfileContactForm, 
                         user_context: CurrentUserContext, 
                         db: DBSession):
    user_id = user_context["user_id"]
    profile_data.user_id = user_id
    return await put_profile_handler(profile_data, db)

@user_router.get("/profile")
async def get_profile(user_context: CurrentUserContext, db: DBSession):
    user_id = user_context["user_id"]
    return await get_profile_handler(user_id, db)

# --------------------------------------
# User Profile Photos - Upload, Delete
# --------------------------------------
@user_router.put("/profile/photo")
async def upload_profile_photo(
    user_context: CurrentUserContext,
    db: DBSession,
    file: UploadFile = File(...)
):
    """Upload user profile photo"""
    user_id = user_context["user_id"]
    
    # Create form data following the consistent pattern
    photo_data = UserProfilePhotoForm(
        user_id=user_id,
        file=file
    )
    
    return await put_profile_photo_handler(photo_data, db)

@user_router.delete("/profile/photo")
async def delete_profile_photo(
    user_context: CurrentUserContext,
    db: DBSession
):
    """Delete user profile photo"""
    user_id = user_context["user_id"]
    return await delete_profile_photo_handler(user_id, db)

# --------------------------------------
# Saved Sites - Update and Get
# --------------------------------------
@user_router.put("/saved-sites")
async def update_saved_sites(site_data: SaveSiteForm, 
                             user_context: CurrentUserContext, 
                             db: DBSession):
    user_id = user_context["user_id"]
    site_data.user_id = user_id
    return await put_saved_sites_handler(site_data, db)

@user_router.get("/saved-sites")
async def get_saved_sites(
    user_context: CurrentUserContext, 
    db: DBSession,
    page: int = 0, 
    limit: int = 20,

    tags            : Optional[List[str]]   = Query(None, description="Filter by tags (finds records containing any of these tags)"),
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

    - **tags**: List of tags to filter by (finds records containing any of these tags)
    - **search**: Search term for notes or general search
    
    - **nlq**: Natural language query (e.g., "breast cancer trials from Pfizer")
    - **conditions**: List of specific medical conditions
    - **sponsors**: List of trial sponsors
    - **recruit_status**: Recruitment status of the trial
    - **state/city/zip/country**: Location filters
    - **facility_name**: Filter by facility name (partial match)
    - **nct_id**: Filter by NCT ID (partial match)
    """
    user_id = user_context["user_id"]
    
    # Build filters dictionary
    filters = {}
    if tags:
        filters["tags"] = tags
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
async def get_active_organization(user_context: CurrentUserContext, db: DBSession):
    """Get the user's currently active organization"""
    user_id = user_context["user_id"]
    return await get_active_org_handler(user_id, db)

@user_router.put("/org/update_active")
async def set_active_organization(
    request: Request,
    org_data: SetActiveOrgForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    
    """Set the user's active organization"""
    user_id = user_context["user_id"]
    device_fingerprint, ip_address, user_agent = extract_session_info_from_request(request)
    
    # Populate form with session info
    org_data.user_id            = user_id
    org_data.device_fingerprint = device_fingerprint
    org_data.ip_address         = ip_address
    org_data.user_agent         = user_agent

    return await set_active_org_handler(org_data, db)

@user_router.get("/orgs")
async def get_user_organizations(
    user_context: CurrentUserContext,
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
    user_id = user_context["user_id"]
    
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
async def request_data_deletion(deletion_data: UserDataDeletionForm, user_context: CurrentUserContext, db: DBSession):
    """Request user data deletion - requires authentication"""
    user_id = user_context["user_id"]
    return await data_deletion_handler(deletion_data, user_id, db)

# --------------------------------------
# Terms & Conditions - Definition and Acceptance
# --------------------------------------

@user_router.post("/tc/accept")
async def add_user_tc_accept(
    form: TermsConditionsAcceptForm,
    user_context: CurrentUserContext,
    db: DBSession,
):
    """Record acceptance for the latest Terms & Conditions definition.
    The latest is determined by created_at descending.
    """
    form.user_id = user_context.get("user_id")

    return await handler_add_user_tc_accept(form, db)


@user_router.get("/tc/def/latest")
async def get_latest_terms_conditions_def(
    org_id: Optional[int] = Query(None, description="Target Organization ID"),
    active_only: Optional[bool] = Query(True, description="If true, returns only the latest active version"),
    user_context: CurrentUserContext = None,
    db: DBSession = None,
):
    user_id = user_context["user_id"] if isinstance(user_context, dict) else None

    form = GetLatestTermsConditionsDefForm(
        active_only=active_only,
        user_id=user_id,
        org_id=org_id,
    )

    return await handler_get_latest_terms_conditions_def(form, db)
