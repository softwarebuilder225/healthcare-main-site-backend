import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import HTTPException, status
from fastapi import Depends
from sqlalchemy import select, delete, insert, and_, or_
from collections import defaultdict
from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

# Import the models
from common.sqlalchemy_models.operations.map_layers import LayerList, GroupOrgAccess,LayerGroupList
from common.sqlalchemy_models.user.org import Organization
from common.utils.util_user_permissions import check_kitsa_admin_superadmin


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class AdminUpdateLayerOrgAccess(BaseModel):
    """Layer organisation access update request model"""
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")
    target_group_id: int = Field(..., description="Layer group id to add access to")
    target_org_ids: List[int] = Field(..., description="List of organisation ids to add access to", min_items=1)
    model_config = {
        "json_schema_extra": {
            "example": {
                "target_layer_id": 15,
                "target_org_ids": [20, 21, 22]
            }
        }
    }
    
    
class AccessUpdateResponse(BaseModel):
    """Response model for organization layer access creation"""
    group_id: Optional[int] = Field(None, description="Layer group ID")
    created_org_ids: List[int] = Field(default_factory=list, description="Organisation IDs that were newly created")
    existing_org_ids: List[int] = Field(default_factory=list, description="Organisation IDs that already existed")
    public_org_ids: List[int] = Field(default_factory=list, description="Organisation IDs that are public (no access needed)")
    invalid_org_ids: List[int] = Field(default_factory=list, description="Organisation IDs that don't exist")
    deleted_org_ids: List[int] = Field(default_factory=list, description="Organisation IDs that were deleted")
    status: str = Field(..., description="Status of the access update")
    message: str = Field(..., description="Detailed message about the access update status")    


async def handler(form: AdminUpdateLayerOrgAccess, db: DBSession):
    try:
        admin_user_id = form.user_id
        target_group_id = form.target_group_id
        target_org_ids = set(form.target_org_ids)

        # Check permissions
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(admin_user_id, db)
        
        if not is_kitsa_admin_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to create layer organisation access. Kitsa admin or superadmin role required."
            )
        
        group = await db.execute(select(LayerGroupList).where(LayerGroupList.id == target_group_id))
        group = group.scalar_one_or_none()
        if not group:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Layer group not found"
            )
        # Fetch all layers and existing accesses for the org in one go
        layers_query = await db.execute(select(LayerList).where(LayerList.layer_group_id == target_group_id))
        layers = layers_query.scalars().all()


        # Fetch all organizations (existing and target) with their layer access status
        # This LEFT JOIN ensures we get all organizations in target_org_ids, 
        # with layer access data where it exists, and NULL where it doesn't
        access_query = await db.execute(
            select(Organization.id, GroupOrgAccess.layer_group_id)
            .select_from(Organization)
            .outerjoin(
                GroupOrgAccess,
                and_(
                    GroupOrgAccess.org_id == Organization.id,
                    GroupOrgAccess.layer_group_id == target_group_id
                )
            )
            .where(or_(Organization.id.in_(target_org_ids), GroupOrgAccess.layer_group_id == target_group_id))
        )
        
        existing_accesses = access_query.fetchall()
        existing_access_org_ids = [access.id for access in existing_accesses if access.layer_group_id is not None]
        correct_org_ids = [org.id for org in existing_accesses]
        target_org_ids = list(set(target_org_ids).intersection(set(correct_org_ids)))
        
        orgs_access_to_be_deleted = list(set(existing_access_org_ids) - set(target_org_ids))
        orgs_access_to_be_created = list(set(target_org_ids) - set(existing_access_org_ids))
        invalid_org_ids = list(set(target_org_ids) - set(correct_org_ids))
        if orgs_access_to_be_deleted:
            delete_stmt = delete(GroupOrgAccess).where(GroupOrgAccess.layer_group_id == target_group_id, GroupOrgAccess.org_id.in_(orgs_access_to_be_deleted))
            await db.execute(delete_stmt)
            await db.commit()
        
        if orgs_access_to_be_created:
            create_stmt = insert(GroupOrgAccess).values([{"layer_group_id": target_group_id, "org_id": org_id} for org_id in orgs_access_to_be_created])
            await db.execute(create_stmt)
            await db.commit()
        
        
        # Build message
        message_parts = []
        if orgs_access_to_be_created:
            message_parts.append(f"Created access for {len(orgs_access_to_be_created)} organisations")
        if orgs_access_to_be_deleted:
            message_parts.append(f"Deleted access for {len(orgs_access_to_be_deleted)} organisations")
        

        message = ". ".join(message_parts) + "." if message_parts else "No changes made."

        return AccessUpdateResponse(
            group_id=target_group_id,
            created_org_ids=orgs_access_to_be_created,
            existing_org_ids=existing_access_org_ids,
            deleted_org_ids=orgs_access_to_be_deleted,
            invalid_org_ids=invalid_org_ids,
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
    
    request = AdminUpdateLayerOrgAccess(
        user_id=1,
        target_group_id=1,
        target_org_ids=[1,4,3]                       # List of orgs that will get the access of the layer, missing org ids access will be deleted
    )
    result = test_handler(handler, request, stage='dev')
    print(result)        