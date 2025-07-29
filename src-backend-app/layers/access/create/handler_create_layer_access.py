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


class AdminCreateAccess(BaseModel):
    """Create organization layer access request model"""
    user_id: int = Field(..., description="User ID making the request - Added by system")
    target_org_id: int = Field(..., description="Organisation id to add access to")
    target_layer_ids: List[int] = Field(..., description="List of layer ids to add access to", min_length=1)
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 5,
                "target_org_id": 15,
                "target_layer_ids": [20, 21, 22]
            }
        }
    }


class AccessCreationResponse(BaseModel):
    """Response model for organization layer access creation"""
    org_id: Optional[int] = Field(None, description="Organization ID")
    created_layer_ids: List[int] = Field(default_factory=list, description="Layer IDs that were newly created")
    existing_layer_ids: List[int] = Field(default_factory=list, description="Layer IDs that already existed")
    public_layer_ids: List[int] = Field(default_factory=list, description="Layer IDs that are public (no access needed)")
    invalid_layer_ids: List[int] = Field(default_factory=list, description="Layer IDs that don't exist")
    status: str = Field(..., description="Status of the access creation")
    message: str = Field(..., description="Detailed message about the access creation status")


async def handler(form: AdminCreateAccess, db: DBSession):
    try:
        admin_user_id = form.user_id
        target_org_id = form.target_org_id
        target_layer_ids = form.target_layer_ids

        # Check if admin has appropriate permissions using standardized function
        _, is_kitsa_admin, is_kitsa_superadmin = await check_kitsa_user_permissions(admin_user_id, 1, db, False)

        if not is_kitsa_admin and not is_kitsa_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to create organization layer access. Kitsa admin or superadmin role required."
            )
        
        # First, check which layers exist and their public status
        layers_query = await db.execute(
            select(LayerList).where(LayerList.id.in_(target_layer_ids))
        )
        layers = layers_query.scalars().all()
        
        # Categorize layers
        valid_layer_ids = [layer.id for layer in layers]
        public_layer_ids = [layer.id for layer in layers if layer.is_public]
        private_layer_ids = [layer.id for layer in layers if not layer.is_public]
        invalid_layer_ids = [layer_id for layer_id in target_layer_ids if layer_id not in valid_layer_ids]
        
        # Check which private layers already have access
        existing_accesses = []
        existing_layer_ids = []
        if private_layer_ids:
            existing_query = await db.execute(
                select(LayerOrgAccess).where(
                    and_(
                        LayerOrgAccess.org_id == target_org_id,
                        LayerOrgAccess.layer_id.in_(private_layer_ids)
                    )
                )
            )
            existing_accesses = existing_query.scalars().all()
            existing_layer_ids = [access.layer_id for access in existing_accesses]
        
        # Determine which private layers need access created
        layers_to_create = [layer_id for layer_id in private_layer_ids if layer_id not in existing_layer_ids]
        
        # Create new access entries for private layers that don't have access yet
        created_layer_ids = []
        for layer_id in layers_to_create:
            new_access = LayerOrgAccess(
                org_id=target_org_id,
                layer_id=layer_id
            )
            db.add(new_access)
            created_layer_ids.append(layer_id)
        
        if created_layer_ids:
            await db.commit()

        # Generate appropriate message
        message_parts = []
        if created_layer_ids:
            message_parts.append(f"Created access for {len(created_layer_ids)} layers")
        if existing_layer_ids:
            message_parts.append(f"{len(existing_layer_ids)} already had access")
        if public_layer_ids:
            message_parts.append(f"{len(public_layer_ids)} are public (no access needed)")
        if invalid_layer_ids:
            message_parts.append(f"{len(invalid_layer_ids)} layer IDs were invalid")
        
        if message_parts:
            message = ". ".join(message_parts) + "."
        else:
            message = "No changes made."

        return AccessCreationResponse(
            org_id=target_org_id,
            created_layer_ids=created_layer_ids,
            existing_layer_ids=existing_layer_ids,
            public_layer_ids=public_layer_ids,
            invalid_layer_ids=invalid_layer_ids,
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
    
    request = AdminCreateAccess(
        user_id=1,
        target_org_id=1,
        target_layer_ids=[24, 25, 26]
    )   
    result = test_handler(handler, request, stage='dev')
    print(result)