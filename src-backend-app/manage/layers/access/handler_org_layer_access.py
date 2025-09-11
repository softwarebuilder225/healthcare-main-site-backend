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
from common.sqlalchemy_models.operations.map_layers import LayerList, GroupOrgAccess,LayerGroupList
from common.sqlalchemy_models.user.org import Organization
from common.utils.util_user_permissions import check_kitsa_admin_superadmin


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class AdminUpdateOrgLayerAccess(BaseModel):
    """Organization layer access update request model"""
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")
    target_org_id: int = Field(..., description="Organisation id to add access to")
    target_group_ids: List[int] = Field(..., description="List of layer ids to add access to", min_length=0)
    model_config = {
        "json_schema_extra": {
            "example": {
                "target_org_id": 15,
                "target_group_ids": [20, 21, 22]
            }
        }
    }


class AccessUpdateResponse(BaseModel):
    """Response model for organization layer access creation"""
    org_id: Optional[int] = Field(None, description="Organization ID")
    created_group_ids: List[int] = Field(default_factory=list, description="Group IDs that were newly created")
    existing_group_ids: List[int] = Field(default_factory=list, description="Group IDs that already existed")
    invalid_group_ids: List[int] = Field(default_factory=list, description="Group IDs that don't exist")
    deleted_group_ids: List[int] = Field(default_factory=list, description="Group IDs that were deleted")
    status: str = Field(..., description="Status of the access update")
    message: str = Field(..., description="Detailed message about the access update status")


async def handler(form: AdminUpdateOrgLayerAccess, db: DBSession):
    try:
        admin_user_id = form.user_id
        target_org_id = form.target_org_id
        target_group_ids = set(form.target_group_ids)

        # Check permissions
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(admin_user_id, db)
        
        if not is_kitsa_admin_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to create organization layer access. Kitsa admin or superadmin role required."
            )

        # Fetch all layers and existing accesses for the org in one go
        groups_query = await db.execute(select(LayerGroupList))
        groups = groups_query.scalars().all()
        groups_id_map = {group.id: group for group in groups}

        access_query = await db.execute(
            select(GroupOrgAccess).where(GroupOrgAccess.org_id == target_org_id)
        )
        existing_accesses = access_query.scalars().all()
        existing_access_group_ids = {access.layer_group_id for access in existing_accesses}

        # Categorize layers
        valid_group_ids = set(groups_id_map.keys())
        # public_group_ids = {gid for gid in target_group_ids if gid in valid_group_ids and groups_id_map[gid].is_public}
        # private_group_ids = {gid for gid in target_group_ids if gid in valid_group_ids and not groups_id_map[gid].is_public}
        invalid_group_ids = list(set(target_group_ids) - valid_group_ids)

        target_group_ids = target_group_ids - set(invalid_group_ids)

        # Groups to create: private groups in target that don't already have access
        groups_to_create = list(target_group_ids - existing_access_group_ids)
        # Groups to delete: existing accesses not in target_group_ids
        groups_to_delete = list(existing_access_group_ids - target_group_ids)
        print("These are groups to delete", groups_to_delete)
        # Groups that already had access and are in target list
        already_access_group_ids = list(existing_access_group_ids & target_group_ids)

        # Delete accesses
        if groups_to_delete:
            for access in existing_accesses:
                if access.layer_group_id in groups_to_delete:
                    await db.delete(access)
            await db.commit()

        # Create accesses
        created_group_ids = []
        for group_id in groups_to_create:
            new_access = GroupOrgAccess(org_id=target_org_id, layer_group_id=group_id)
            db.add(new_access)
            created_group_ids.append(group_id)
        if created_group_ids:
            await db.commit()

        # Build message
        message_parts = []
        if created_group_ids:
            message_parts.append(f"Created access for {len(created_group_ids)} groups")
        if groups_to_delete:
            message_parts.append(f"Deleted access for {len(groups_to_delete)} groups")
        if already_access_group_ids:
            message_parts.append(f"{len(already_access_group_ids)} already had access")
        if invalid_group_ids:
            message_parts.append(f"{len(invalid_group_ids)} group IDs were invalid")

        message = ". ".join(message_parts) + "." if message_parts else "No changes made."

        return AccessUpdateResponse(
            org_id=target_org_id,
            created_group_ids=created_group_ids,
            existing_group_ids=already_access_group_ids,
            invalid_group_ids=invalid_group_ids,
            deleted_group_ids=groups_to_delete,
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

    request = AdminUpdateOrgLayerAccess(
        user_id=1,
        target_org_id=1,
        target_group_ids=[1,3,15]
    )
    result = test_handler(handler, request, stage='dev')
    print(result)