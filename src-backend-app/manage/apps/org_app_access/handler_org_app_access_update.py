import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import HTTPException, status
from sqlalchemy import select, or_, and_
from collections import defaultdict
from datetime import datetime, timezone

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.apps.app import AppList, OrgAppAccess
from common.sqlalchemy_models.user.org import Organization
from common.utils.util_user_permissions import check_kitsa_admin_superadmin

logger = logging.getLogger(__name__)


class AdminUpdateOrgAppAccess(BaseModel):
    """Organization app access update request model"""
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")
    target_org_id: int = Field(..., description="Organization ID to update access for")
    target_app_ids: List[int] = Field(..., description="List of app IDs to grant access to", min_length=0)
    access_level: str = Field("basic", description="Access level for new access records")
    subscription_start: Optional[datetime] = Field(None, description="Subscription start date")
    subscription_end: Optional[datetime] = Field(None, description="Subscription end date")
    tags: List[str] = Field(default_factory=list, description="Access tags")
    notes: Optional[str] = Field(None, description="Access notes")
    additional_config: Dict[str, Any] = Field(default_factory=dict, description="Additional configuration")
    usage_metrics: Dict[str, Any] = Field(default_factory=dict, description="Usage metrics")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "target_org_id": 15,
                "target_app_ids": [1, 2, 3],
                "access_level": "premium",
                "subscription_start": "2024-01-01T00:00:00Z",
                "subscription_end": "2024-12-31T23:59:59Z",
                "tags": ["clinical", "research"],
                "notes": "Premium access for clinical research",
                "additional_config": {"api_rate_limit": "1000/hour"},
                "usage_metrics": {"monthly_calls": 0}
            }
        }
    }


class AccessUpdateResponse(BaseModel):
    """Response model for organization app access update"""
    org_id: Optional[int] = Field(None, description="Organization ID")
    created_app_ids: List[int] = Field(default_factory=list, description="App IDs that were newly granted access")
    existing_app_ids: List[int] = Field(default_factory=list, description="App IDs that already had access")
    invalid_app_ids: List[int] = Field(default_factory=list, description="App IDs that don't exist")
    deleted_app_ids: List[int] = Field(default_factory=list, description="App IDs that had access removed")
    status: str = Field(..., description="Status of the access update")
    message: str = Field(..., description="Detailed message about the access update status")


async def handler(form: AdminUpdateOrgAppAccess, db: DBSession):
    """Update organization app access - add new access and remove old access"""
    try:
        admin_user_id = form.user_id
        target_org_id = form.target_org_id
        target_app_ids = set(form.target_app_ids)

        # Check permissions
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(admin_user_id, db)
        
        if not is_kitsa_admin_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to update organization app access. Kitsa admin or superadmin role required."
            )

        # Check if organization exists
        org_query = await db.execute(select(Organization).where(Organization.id == target_org_id))
        org = org_query.scalar_one_or_none()
        
        if not org:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Organization with ID {target_org_id} not found",
                data=None
            )

        # Fetch all apps and existing accesses for the org in one go
        apps_query = await db.execute(select(AppList))
        apps = apps_query.scalars().all()
        apps_id_map = {app.id: app for app in apps}

        access_query = await db.execute(
            select(OrgAppAccess).where(OrgAppAccess.org_id == target_org_id)
        )
        existing_accesses = access_query.scalars().all()
        existing_access_app_ids = {access.app_id for access in existing_accesses}

        # Categorize apps
        valid_app_ids = set(apps_id_map.keys())
        invalid_app_ids = list(set(target_app_ids) - valid_app_ids)

        target_app_ids = target_app_ids - set(invalid_app_ids)

        # Apps to create: apps in target that don't already have access
        apps_to_create = list(target_app_ids - existing_access_app_ids)
        # Apps to delete: existing accesses not in target_app_ids
        apps_to_delete = list(existing_access_app_ids - target_app_ids)
        # Apps that already had access and are in target list
        already_access_app_ids = list(existing_access_app_ids & target_app_ids)

        # Delete accesses
        if apps_to_delete:
            for access in existing_accesses:
                if access.app_id in apps_to_delete:
                    await db.delete(access)
            await db.commit()

        # Create accesses
        created_app_ids = []
        for app_id in apps_to_create:
            new_access = OrgAppAccess(
                org_id=target_org_id,
                app_id=app_id,
                is_active=True,
                access_level=form.access_level,
                subscription_start=form.subscription_start,
                subscription_end=form.subscription_end,
                tags=form.tags,
                notes=form.notes,
                additional_config=form.additional_config,
                usage_metrics=form.usage_metrics
            )
            db.add(new_access)
            created_app_ids.append(app_id)
        
        if created_app_ids:
            await db.commit()

        # Build message
        message_parts = []
        if created_app_ids:
            message_parts.append(f"Created access for {len(created_app_ids)} apps")
        if apps_to_delete:
            message_parts.append(f"Deleted access for {len(apps_to_delete)} apps")
        if already_access_app_ids:
            message_parts.append(f"{len(already_access_app_ids)} already had access")
        if invalid_app_ids:
            message_parts.append(f"{len(invalid_app_ids)} app IDs were invalid")

        message = ". ".join(message_parts) + "." if message_parts else "No changes made."

        response = AccessUpdateResponse(
            org_id=target_org_id,
            created_app_ids=created_app_ids,
            existing_app_ids=already_access_app_ids,
            invalid_app_ids=invalid_app_ids,
            deleted_app_ids=apps_to_delete,
            status=ResponseStatus.SUCCESS,
            message=message
        )

        logger.info(f"Organization app access updated: org_id={target_org_id}, created={len(created_app_ids)}, deleted={len(apps_to_delete)}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization app access updated successfully",
            data=response.model_dump()
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating organization app access: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error updating organization app access: {str(e)}",
            data=None
        )


# Test handler
if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = AdminUpdateOrgAppAccess(
        user_id=1,
        target_org_id=1,
        target_app_ids=[1, 2, 3],
        access_level="premium",
        subscription_start=datetime.now(timezone.utc),
        subscription_end=datetime(2024, 12, 31, 23, 59, 59, tzinfo=timezone.utc),
        tags=["clinical", "research"],
        notes="Premium access for clinical research",
        additional_config={"api_rate_limit": "1000/hour"},
        usage_metrics={"monthly_calls": 0}
    )
    
    print("Testing org app access update...")
    result = test_handler(handler, request, stage='dev')
    print(result)
