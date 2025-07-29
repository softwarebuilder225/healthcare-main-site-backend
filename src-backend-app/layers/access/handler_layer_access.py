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
    """Organization layer access update request model"""
    user_id: int = Field(..., description="User ID making the request - Added by system")
    target_org_id: int = Field(..., description="Organisation id to add access to")
    target_layer_ids: List[int] = Field(..., description="List of layer ids to add access to", min_items=1)
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 5,
                "target_org_id": 15,
                "target_layer_ids": [20, 21, 22]
            }
        }
    }


class AccessUpdateResponse(BaseModel):
    """Response model for organization layer access creation"""
    org_id: Optional[int] = Field(None, description="Organization ID")
    created_layer_ids: List[int] = Field(default_factory=list, description="Layer IDs that were newly created")
    existing_layer_ids: List[int] = Field(default_factory=list, description="Layer IDs that already existed")
    public_layer_ids: List[int] = Field(default_factory=list, description="Layer IDs that are public (no access needed)")
    invalid_layer_ids: List[int] = Field(default_factory=list, description="Layer IDs that don't exist")
    deleted_layer_ids: List[int] = Field(default_factory=list, description="Layer IDs that were deleted")
    status: str = Field(..., description="Status of the access update")
    message: str = Field(..., description="Detailed message about the access update status")


async def handler(form: AdminUpdateAccess, db: DBSession):
    try:
        admin_user_id = form.user_id
        target_org_id = form.target_org_id
        target_layer_ids = set(form.target_layer_ids)

        # Check permissions
        _, is_kitsa_admin, is_kitsa_superadmin = await check_kitsa_user_permissions(admin_user_id, 1, db, False)
        if not is_kitsa_admin and not is_kitsa_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to create organization layer access. Kitsa admin or superadmin role required."
            )

        # Fetch all layers and existing accesses for the org in one go
        layers_query = await db.execute(select(LayerList))
        layers = layers_query.scalars().all()
        layer_id_map = {layer.id: layer for layer in layers}

        access_query = await db.execute(
            select(LayerOrgAccess).where(LayerOrgAccess.org_id == target_org_id)
        )
        existing_accesses = access_query.scalars().all()
        existing_access_layer_ids = {access.layer_id for access in existing_accesses}

        # Categorize layers
        valid_layer_ids = set(layer_id_map.keys())
        public_layer_ids = {lid for lid in target_layer_ids if lid in valid_layer_ids and layer_id_map[lid].is_public}
        private_layer_ids = {lid for lid in target_layer_ids if lid in valid_layer_ids and not layer_id_map[lid].is_public}
        invalid_layer_ids = list(target_layer_ids - valid_layer_ids)

        # Layers to create: private layers in target that don't already have access
        layers_to_create = list(private_layer_ids - existing_access_layer_ids)
        # Layers to delete: existing accesses not in target_layer_ids
        layers_to_delete = list(existing_access_layer_ids - target_layer_ids)
        # Layers that already had access
        already_access_layer_ids = list(private_layer_ids & existing_access_layer_ids)

        # Delete accesses
        if layers_to_delete:
            for access in existing_accesses:
                if access.layer_id in layers_to_delete:
                    await db.delete(access)
            await db.commit()

        # Create accesses
        created_layer_ids = []
        for layer_id in layers_to_create:
            new_access = LayerOrgAccess(org_id=target_org_id, layer_id=layer_id)
            db.add(new_access)
            created_layer_ids.append(layer_id)
        if created_layer_ids:
            await db.commit()

        # Build message
        message_parts = []
        if created_layer_ids:
            message_parts.append(f"Created access for {len(created_layer_ids)} layers")
        if layers_to_delete:
            message_parts.append(f"Deleted access for {len(layers_to_delete)} layers")
        if already_access_layer_ids:
            message_parts.append(f"{len(already_access_layer_ids)} already had access")
        if public_layer_ids:
            message_parts.append(f"{len(public_layer_ids)} are public (no access needed)")
        if invalid_layer_ids:
            message_parts.append(f"{len(invalid_layer_ids)} layer IDs were invalid")

        message = ". ".join(message_parts) + "." if message_parts else "No changes made."

        return AccessUpdateResponse(
            org_id=target_org_id,
            created_layer_ids=created_layer_ids,
            existing_layer_ids=already_access_layer_ids,
            public_layer_ids=list(public_layer_ids),
            invalid_layer_ids=invalid_layer_ids,
            deleted_layer_ids=layers_to_delete,
            status=ResponseStatus.SUCCESS,
            message=message
        )

    except Exception as e:
        logger.error(f"Error creating access: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error creating access: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = AdminUpdateAccess(
        user_id=1,
        target_org_id=1,
        target_layer_ids=[29, 26]
    )
    result = test_handler(handler, request, stage='dev')
    print(result)