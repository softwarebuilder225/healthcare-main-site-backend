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
    """Delete organization layer access request model"""
    user_id: int = Field(..., description="User ID making the request - Added by system")
    target_org_id: int = Field(..., description="Organisation id to delete access from")
    target_layer_ids: List[int] = Field(..., description="List of layer ids to delete access from", min_length=1)
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 5,
                "target_org_id": 15,
                "target_layer_ids": [20, 21, 22]
            }
        }
    }


class AccessDeletionResponse(BaseModel):
    """Response model for organization layer access deletion"""
    org_id: Optional[int] = Field(None, description="Organization ID")
    deleted_layer_ids: List[int] = Field(default_factory=list, description="Layer IDs that were deleted")
    not_found_layer_ids: List[int] = Field(default_factory=list, description="Layer IDs that didn't exist")
    status: str = Field(..., description="Status of the access deletion")
    message: str = Field(..., description="Detailed message about the access deletion status")


async def handler(form: AdminDeleteAccess, db: DBSession):
    try:
        admin_user_id = form.user_id
        target_org_id = form.target_org_id
        target_layer_ids = form.target_layer_ids

        # Check if admin has appropriate permissions using standardized function
        _, is_kitsa_admin, is_kitsa_superadmin = await check_kitsa_user_permissions(admin_user_id, 1, db, False)

        if not is_kitsa_admin and not is_kitsa_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to delete organization layer access. Kitsa admin or superadmin role required."
            )

        # Find existing accesses
        existing_query = await db.execute(
            select(LayerOrgAccess).where(
                and_(
                    LayerOrgAccess.org_id == target_org_id,
                    LayerOrgAccess.layer_id.in_(target_layer_ids)
                )
            )
        )
        existing_accesses = existing_query.scalars().all()
        existing_layer_ids = [access.layer_id for access in existing_accesses]
        
        # Determine which layers were not found
        not_found_layer_ids = [layer_id for layer_id in target_layer_ids if layer_id not in existing_layer_ids]
        
        # Delete existing accesses
        deleted_layer_ids = []
        for access in existing_accesses:
            await db.delete(access)
            deleted_layer_ids.append(access.layer_id)
        
        if deleted_layer_ids:
            await db.commit()

        # Generate appropriate message
        if deleted_layer_ids and not_found_layer_ids:
            message = f"Deleted access for {len(deleted_layer_ids)} layers, {len(not_found_layer_ids)} were already removed."
        elif deleted_layer_ids:
            message = f"Access deleted successfully for {len(deleted_layer_ids)} layers."
        else:
            message = f"All {len(not_found_layer_ids)} layers already had no access - no changes made."

        return AccessDeletionResponse(
            org_id=target_org_id,
            deleted_layer_ids=deleted_layer_ids,
            not_found_layer_ids=not_found_layer_ids,
            status=ResponseStatus.SUCCESS,
            message=message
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
        user_id=1,
        target_org_id=1,
        target_layer_ids=[24, 25, 26]
    )   
    result = test_handler(handler, request, stage='dev')
    print(result)