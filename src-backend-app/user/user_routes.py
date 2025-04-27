import logging
from fastapi import APIRouter, Depends, HTTPException, status
from typing import Annotated

from common.db.dependencies import DBSession
from common.auth.dependencies import get_current_user_id

# Import handlers
from user.profile.handler_get_user_profile          import handler as get_profile_handler
from user.profile.handler_put_user_profile          import handler as put_profile_handler, UserProfileContactForm
from user.data_deletion.handler_user_data_deletion  import handler as data_deletion_handler, UserDataDeletionForm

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
async def update_profile(profile_data: UserProfileContactForm, user_id: UserID, db: DBSession):
    """Update user profile - requires authentication"""
    return await profile_handler(profile_data, user_id, db)


# Optional: Get user profile endpoint
@user_router.get("/saved-sites")
async def get_profile(user_id: UserID, db: DBSession):
    """Get user profile - requires authentication"""
    # You would need to implement this handler
    # return await get_profile_handler(user_id, db)
    pass


# --------------------------------------
# Data Deletion - Request
# --------------------------------------

# Request data deletion endpoint
@user_router.post("/data-deletion")
async def request_data_deletion(deletion_data: UserDataDeletionForm, user_id: UserID, db: DBSession):
    """Request user data deletion - requires authentication"""
    return await data_deletion_handler(deletion_data, user_id, db)
