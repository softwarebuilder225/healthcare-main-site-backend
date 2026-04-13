from typing import List, Optional
from fastapi import APIRouter, Query, Depends, Path, Form, UploadFile, File, Request

from common.db.dependencies     import DBSession
from common.auth.dependencies   import (
    CurrentUserContext, OptionalUserContext,
    KitsaAdminContext, KitsaViewerContext
)
from common.models.api_models   import StandardResponse


# Import the manage apps router
from kitsa_admin.apps.kitsa_admin_manage_apps_routes import manage_apps_router
# Import the manage claim/register router
from kitsa_admin.claim_register_requests.kitsa_admin_manage_claim_register_routes import manage_claim_register_router
# Import the manage IE router
from kitsa_admin.ie.kitsa_admin_manage_ie_routes import manage_ie_router
# Import the pipelines router
from kitsa_admin.pipelines.kitsa_admin_manage_pipeline_routes import pipelines_router
# Import the layers router
from kitsa_admin.layers.kitsa_admin_manage_layers import manage_layers_router
# Import the prescreening router
from kitsa_admin.prescreening.kitsa_admin_manage_prescreening_routes import manage_prescreening_router
# Import the organization router
from kitsa_admin.orgs.kitsa_admin_manage_orgs import manage_orgs_router
# Import the user router
from kitsa_admin.users.kitsa_admin_manage_users import manage_users_router
# Import the site org questions router
from kitsa_admin.site_org_questions.kitsa_admin_manage_site_org_questions import manage_site_org_questions_router
# Import the post templates router
from kitsa_admin.post_templates.kitsa_admin_manage_post_templates import manage_post_templates_router

# Create router with prefix and tag
kitsa_admin_router = APIRouter()

# Include the manage apps router
kitsa_admin_router.include_router(manage_apps_router)
# Include the manage claim/register router
kitsa_admin_router.include_router(manage_claim_register_router)
# Include the manage IE router
kitsa_admin_router.include_router(manage_ie_router, prefix="/ie")
# Include the pipelines router
kitsa_admin_router.include_router(pipelines_router, prefix="/pipelines")
# Include the layers router
kitsa_admin_router.include_router(manage_layers_router, prefix="/layers")
# Include the prescreening router
kitsa_admin_router.include_router(manage_prescreening_router, prefix="/prescreening")
# Include the organization router
kitsa_admin_router.include_router(manage_orgs_router)
# Include the user router
kitsa_admin_router.include_router(manage_users_router)
# Include the site org questions router
kitsa_admin_router.include_router(manage_site_org_questions_router, prefix="/site-questions")
# Include the post templates router
kitsa_admin_router.include_router(manage_post_templates_router, prefix="/post-templates")

#---------------------------------------------------------
# APIs called from the Kitsa Management - Manage Site Org Questions (moved to kitsa_admin_manage_site_org_questions.py)
#---------------------------------------------------------

#---------------------------------------------------------
# APIs called from the Kitsa Management - Manage Organizations (moved to kitsa_admin_manage_orgs.py)
#---------------------------------------------------------

#---------------------------------------------------------
# APIs called from the Kitsa Management - Manage Users (moved to kitsa_admin_manage_users.py)
#---------------------------------------------------------

#---------------------------------------------------------
# APIs called from the Kitsa Management - Manage Layers (moved to kitsa_admin_manage_layers.py)
#---------------------------------------------------------

#---------------------------------------------------------
# APIs called from the Kitsa Management - Manage Prescreening (moved to kitsa_admin_manage_prescreening_routes.py)
#---------------------------------------------------------
