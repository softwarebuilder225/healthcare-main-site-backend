import logging
from fastapi import APIRouter, Depends, Request, Query, UploadFile, File
from typing import Annotated, Optional, List

from common.db.dependencies import DBSession
from common.auth.dependencies import CurrentUserContext, OrgAdminContext, OrgViewerContext, OptionalUserContext, extract_session_info_from_request


# Import the org, site, and user profile routers
from profiles.org.profile_org_routes import profile_orgs_router
from profiles.sites.profile_site_routes import profile_sites_router
from profiles.user.profile_user_routes import profile_user_router


profile_router = APIRouter()

# --------------------------------
# Include the User Profile router
# --------------------------------
profile_router.include_router(profile_user_router, prefix="/user")

# --------------------------------
# Include the Org Profile router
# --------------------------------
profile_router.include_router(profile_orgs_router, prefix="/org")

# --------------------------------
# Include the Site Profile router
# --------------------------------
profile_router.include_router(profile_sites_router, prefix="/sites")
