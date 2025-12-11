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


class AppAccessConfig(BaseModel):
    """Configuration for a single app access"""
    app_id: int = Field(..., description="App ID")
    is_active: bool = Field(True, description="Whether the app access is active")
    access_level: str = Field("basic", description="Access level for this app")
    subscription_start: Optional[datetime] = Field(None, description="Subscription start date for this app")
    subscription_end: Optional[datetime] = Field(None, description="Subscription end date for this app")
    tags: List[str] = Field(default_factory=list, description="Access tags for this app")
    notes: Optional[str] = Field(None, description="Access notes for this app")
    additional_config: Dict[str, Any] = Field(default_factory=dict, description="Additional configuration for this app")
    usage_metrics: Dict[str, Any] = Field(default_factory=dict, description="Usage metrics for this app")


class AdminUpdateOrgAppAccess(BaseModel):
    """Organization app access update request model"""
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")
    target_org_id: int = Field(..., description="Organization ID to update access for")
    target_apps: List[AppAccessConfig] = Field(..., description="List of app configurations to grant access to", min_length=0)
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "target_org_id": 15,
                "target_apps": [
                    {
                        "app_id": 1,
                        "is_active": True,
                        "access_level": "premium",
                        "subscription_start": "2024-01-01T00:00:00Z",
                        "subscription_end": "2024-12-31T23:59:59Z",
                        "tags": ["clinical", "research"],
                        "notes": "Premium access for clinical research",
                        "additional_config": {"api_rate_limit": "1000/hour"},
                        "usage_metrics": {"monthly_calls": 0}
                    },
                    {
                        "app_id": 2,
                        "is_active": True,
                        "access_level": "basic",
                        "tags": ["general"],
                        "notes": "Basic access"
                    }
                ]
            }
        }
    }


class AccessUpdateResponse(BaseModel):
    """Response model for organization app access update"""
    org_id: Optional[int] = Field(None, description="Organization ID")
    created_apps: List[Dict[str, Any]] = Field(default_factory=list, description="Apps that were newly granted access")
    updated_apps: List[Dict[str, Any]] = Field(default_factory=list, description="Apps that had their access updated")
    invalid_app_ids: List[int] = Field(default_factory=list, description="App IDs that don't exist")
    deleted_app_ids: List[int] = Field(default_factory=list, description="App IDs that had access removed")
    status: str = Field(..., description="Status of the access update")
    message: str = Field(..., description="Detailed message about the access update status")


async def handler(form: AdminUpdateOrgAppAccess, db: DBSession):
    """Update organization app access with app-level configurations"""
    try:
        admin_user_id = form.user_id
        target_org_id = form.target_org_id
        target_apps = form.target_apps
        target_app_ids = {app.app_id for app in target_apps}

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

        # Fetch only the apps mentioned in the request
        apps_query = await db.execute(select(AppList).where(AppList.id.in_(target_app_ids)))
        apps = apps_query.scalars().all()
        apps_id_map = {app.id: app for app in apps}

        access_query = await db.execute(
            select(OrgAppAccess).where(OrgAppAccess.org_id == target_org_id)
        )
        existing_accesses = access_query.scalars().all()
        existing_access_map = {access.app_id: access for access in existing_accesses}
        existing_access_app_ids = set(existing_access_map.keys())

        # Validate app IDs - check if any requested apps don't exist
        valid_app_ids = set(apps_id_map.keys())
        invalid_app_ids = list(target_app_ids - valid_app_ids)
        
        # Filter out invalid apps from processing
        valid_target_apps = [app for app in target_apps if app.app_id in valid_app_ids]
        valid_target_app_ids = {app.app_id for app in valid_target_apps}

        # Categorize operations
        apps_to_create = []
        apps_to_update = []
        apps_to_delete = list(existing_access_app_ids - valid_target_app_ids)

        for app_config in valid_target_apps:
            if app_config.app_id in existing_access_app_ids:
                apps_to_update.append(app_config)
            else:
                apps_to_create.append(app_config)

        # Delete accesses for apps not in target list
        deleted_app_ids = []
        for app_id in apps_to_delete:
            if app_id in existing_access_map:
                await db.delete(existing_access_map[app_id])
                deleted_app_ids.append(app_id)
        
        if deleted_app_ids:
            await db.commit()

        # Create new accesses
        created_apps = []
        for app_config in apps_to_create:
            new_access = OrgAppAccess(
                org_id=target_org_id,
                app_id=app_config.app_id,
                is_active=app_config.is_active,
                access_level=app_config.access_level,
                subscription_start=app_config.subscription_start,
                subscription_end=app_config.subscription_end,
                tags=app_config.tags,
                notes=app_config.notes,
                additional_config=app_config.additional_config,
                usage_metrics=app_config.usage_metrics
            )
            db.add(new_access)
            created_apps.append({
                "app_id": app_config.app_id,
                "app_name": apps_id_map[app_config.app_id].name
            })
        
        if created_apps:
            await db.commit()

        # Update existing accesses
        updated_apps = []
        for app_config in apps_to_update:
            existing_access = existing_access_map[app_config.app_id]
            
            # Update fields
            existing_access.is_active = app_config.is_active
            existing_access.access_level = app_config.access_level
            existing_access.subscription_start = app_config.subscription_start
            existing_access.subscription_end = app_config.subscription_end
            existing_access.tags = app_config.tags
            existing_access.notes = app_config.notes
            existing_access.additional_config = app_config.additional_config
            existing_access.usage_metrics = app_config.usage_metrics
            
            updated_apps.append({
                "app_id": app_config.app_id,
                "app_name": apps_id_map[app_config.app_id].name
            })
        
        if updated_apps:
            await db.commit()

        # Build message
        message_parts = []
        if created_apps:
            message_parts.append(f"Created access for {len(created_apps)} apps")
        if updated_apps:
            message_parts.append(f"Updated access for {len(updated_apps)} apps")
        if deleted_app_ids:
            message_parts.append(f"Deleted access for {len(deleted_app_ids)} apps")
        if invalid_app_ids:
            message_parts.append(f"{len(invalid_app_ids)} app IDs were invalid")

        message = ". ".join(message_parts) + "." if message_parts else "No changes made."

        response = AccessUpdateResponse(
            org_id=target_org_id,
            created_apps=created_apps,
            updated_apps=updated_apps,
            invalid_app_ids=invalid_app_ids,
            deleted_app_ids=deleted_app_ids,
            status=ResponseStatus.SUCCESS,
            message=message
        )

        logger.info(f"Organization app access updated: org_id={target_org_id}, created={len(created_apps)}, updated={len(updated_apps)}, deleted={len(deleted_app_ids)}")
        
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
        target_org_id=3,
        target_apps=[
            AppAccessConfig(
                app_id=1,
                is_active=True,
                access_level="premium",
                subscription_start=datetime.now(timezone.utc),
                subscription_end=datetime(2024, 12, 31, 23, 59, 59, tzinfo=timezone.utc),
                tags=["clinical", "research"],
                notes="Premium access for clinical research",
                additional_config={"api_rate_limit": "1000/hour"},
                usage_metrics={"monthly_calls": 0}
            ),
            AppAccessConfig(
                app_id=2,
                is_active=True,
                access_level="basic",
                tags=["general"],
                notes="Basic access for general use"
            )
        ]
    )
    
    print("Testing org app access update...")
    result = test_handler(handler, request, stage='dev')
    print(result)
