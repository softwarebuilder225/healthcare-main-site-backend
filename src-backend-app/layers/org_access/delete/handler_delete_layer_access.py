import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import HTTPException, status
from fastapi import Depends
from sqlalchemy import select, or_, and_
from collections import defaultdict
from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

# Import the models
from common.sqlalchemy_models.operations.map_layers import LayerList, LayerOrgAccess
from common.sqlalchemy_models.user.org import Organization
from common.utils.util_user_permissions import check_kitsa_user_permissions


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class AdminDeleteAccess(BaseModel):
    """Fetch organization layers request model"""
    user_id: int = Field(..., description="User ID making the request - Added by system")
    target_org_id: Optional[int] = Field(None, description="Organisation id to delete access to")
    target_layer_id: Optional[int] = Field(None, description="Layer id to delete access to")
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 5,
                "target_org_id": 15,
                "target_layer_id": 20
            }
        }
    }


class AccessDeletionResponse(BaseModel):
    """Response model for organization layers"""
    org_id: Optional[int] = Field(None, description="Organization ID")
    layer_id: Optional[int] = Field(None, description="Layer ID")
    status: str = Field(..., description="Status of the access deletion")
    message: str = Field(..., description="Detailed message about the access deletion status")




async def _delete_access(db: DBSession, target_org_id: Optional[int] = None, target_layer_id: Optional[int] = None):
    # Check if access already exists
    existing = await db.execute(
        select(LayerOrgAccess).where(
            LayerOrgAccess.org_id == target_org_id,
            LayerOrgAccess.layer_id == target_layer_id
        )
    )
    existing_access = existing.scalar_one_or_none()
    if not existing_access:
        raise HTTPException(
            status_code=400,
            detail="Access for this organization and layer does not exist."
        )

    # Delete the access entry
    await db.delete(existing_access)
    await db.commit()

    return





async def handler(form: AdminDeleteAccess, db: DBSession):
    try:
        admin_user_id   = form.user_id
        # Check if admin has appropriate permissions using standardized function
        _, is_kitsa_admin, is_kitsa_superadmin = await check_kitsa_user_permissions(admin_user_id, 1, db, False)

        if not is_kitsa_admin and not is_kitsa_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to fetch organization's layers. Kitsa admin or superadmin role required."
            )
        if not form.target_org_id or not form.target_layer_id:
            raise HTTPException(
                status_code = status.HTTP_400_BAD_REQUEST,
                detail="Target organization ID and layer ID must be provided."
            )
        # Create access for the organization and layer
        deleted_access = await _delete_access(
            db,
            target_org_id=form.target_org_id,
            target_layer_id=form.target_layer_id
        )
        return AccessDeletionResponse(
            org_id=form.target_org_id,
            layer_id=form.target_layer_id,
            status=ResponseStatus.SUCCESS,
            message="Access deleted successfully."
        )
        
    except Exception as e:
        logger.error(f"Error deleting access: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error deleting access: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = AdminDeleteAccess(
        user_id=123,
        target_org_id=1,
        target_layer_id=24
    )   
    result = test_handler(handler, request, stage='dev')
    print(result)