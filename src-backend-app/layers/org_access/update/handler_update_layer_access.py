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


class AdminUpdateAccess(BaseModel):
    """Fetch organization layers request model"""
    user_id: int = Field(..., description="User ID making the request - Added by system")
    target_org_id: Optional[int] = Field(None, description="Organisation id to add access to")
    addition_layer_ids: Optional[List[int]] = Field(None, description="Layer ids to add access to")
    removal_layer_ids: Optional[List[int]] = Field(None, description="Layer ids to remove access from")
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 5,
                "target_org_id": 15,
                "addition_layer_ids": [20, 21],
                "removal_layer_ids": [22, 23]
            }
        }
    }


class AccessUpdationResponse(BaseModel):
    """Response model for organization layers"""
    org_id: Optional[int] = Field(None, description="Organization ID")
    added_layer_ids: Optional[List[int]] = Field(None, description="List of added layer IDs")
    removed_layer_ids: Optional[List[int]] = Field(None, description="List of removed layer IDs")
    status: str = Field(..., description="Status of the access update")
    message: str = Field(..., description="Detailed message about the access update status")




async def _update_access(
    db: DBSession,
    target_org_id: Optional[int] = None,
    addition_layer_ids: Optional[List[int]] = None,
    removal_layer_ids: Optional[List[int]] = None
):
    # Batch fetch all relevant LayerOrgAccess entries
    layer_ids = set((addition_layer_ids or []) + (removal_layer_ids or []))
    if not layer_ids:
        return

    result = await db.execute(
        select(LayerOrgAccess).where(
            LayerOrgAccess.org_id == target_org_id,
            LayerOrgAccess.layer_id.in_(layer_ids)
        )
    )
    existing_accesses = {access.layer_id: access for access in result.scalars().all()}

    # Add new accesses (skip if already exists)
    to_add = [
        LayerOrgAccess(org_id=target_org_id, layer_id=layer_id)
        for layer_id in (addition_layer_ids or [])
        if layer_id not in existing_accesses
    ]
    db.add_all(to_add)

    # Remove accesses (only if exists)
    to_remove = [
        existing_accesses[layer_id]
        for layer_id in (removal_layer_ids or [])
        if layer_id in existing_accesses
    ]
    for access in to_remove:
        await db.delete(access)

    if to_add or to_remove:
        await db.commit()
    return




async def handler(form: AdminUpdateAccess, db: DBSession):
    try:
        admin_user_id   = form.user_id
        # Check if admin has appropriate permissions using standardized function
        _, is_kitsa_admin, is_kitsa_superadmin = await check_kitsa_user_permissions(admin_user_id, 1, db, False)

        if not is_kitsa_admin and not is_kitsa_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to fetch organization's layers. Kitsa admin or superadmin role required."
            )
        
        if set(form.addition_layer_ids or []) & set(form.removal_layer_ids or []):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Layer IDs to add and remove cannot overlap."
            )
        if not form.target_org_id or (not form.addition_layer_ids and not form.removal_layer_ids):
            raise HTTPException(
                status_code = status.HTTP_400_BAD_REQUEST,
                detail="Target organization ID and at least one layer ID (to add or remove) must be provided."
            )
        # Create access for the organization and layer
        await _update_access(
            db,
            target_org_id=form.target_org_id,
            addition_layer_ids=form.addition_layer_ids,
            removal_layer_ids=form.removal_layer_ids
        )
        return AccessUpdationResponse(
            org_id=form.target_org_id,
            added_layer_ids=form.addition_layer_ids,
            removed_layer_ids=form.removal_layer_ids,
            status=ResponseStatus.SUCCESS,
            message="Access updated successfully."
        )
        
    except Exception as e:
        logger.error(f"Error updating access: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error updating access: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = AdminUpdateAccess(
        user_id=1,
        target_org_id=1,
        addition_layer_ids=[25,24],
        removal_layer_ids=[]
    )
    result = test_handler(handler, request, stage='dev')
    print(result)