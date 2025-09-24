import logging
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from sqlalchemy import select, insert, and_, or_
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timezone

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.apps.app import AppList, OrgAppAccess
from common.sqlalchemy_models.user.org import Organization

logger = logging.getLogger(__name__)


class AddOrgAppAccessForm(BaseModel):
    """Form for adding organization app access"""
    
    app_id: int = Field(..., description="App ID to grant access to")
    org_ids: List[int] = Field(..., min_items=1, description="List of organization IDs to grant access to")
    access_level: str = Field("basic", description="Access level (basic, premium, enterprise)")
    subscription_start: Optional[datetime] = Field(None, description="Subscription start date")
    subscription_end: Optional[datetime] = Field(None, description="Subscription end date")
    tags: List[str] = Field(default_factory=list, description="Access tags")
    notes: Optional[str] = Field(None, description="Access notes")
    additional_config: Dict[str, Any] = Field(default_factory=dict, description="Additional configuration")
    usage_metrics: Dict[str, Any] = Field(default_factory=dict, description="Usage metrics")

    model_config = {
        "json_schema_extra": {
            "example": {
                "app_id": 1,
                "org_ids": [1, 2, 3],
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
    """Response model for organization app access creation"""
    app_id: int = Field(..., description="App ID")
    created_org_ids: List[int] = Field(default_factory=list, description="Organization IDs that were newly granted access")
    existing_org_ids: List[int] = Field(default_factory=list, description="Organization IDs that already had access")
    invalid_org_ids: List[int] = Field(default_factory=list, description="Organization IDs that don't exist")
    invalid_app_id: bool = Field(False, description="Whether the app ID is invalid")
    status: str = Field(..., description="Status of the access update")
    message: str = Field(..., description="Detailed message about the access update status")


async def handler(form: AddOrgAppAccessForm, db: DBSession) -> StandardResponse:
    """Add organization app access"""
    try:
        app_id = form.app_id
        target_org_ids = set(form.org_ids)

        # Check if app exists
        app_query = await db.execute(select(AppList).where(AppList.id == app_id))
        app = app_query.scalar_one_or_none()
        
        if not app:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"App with ID {app_id} not found",
                data=None
            )

        # Fetch all organizations (existing and target) with their app access status
        access_query = await db.execute(
            select(Organization.id, OrgAppAccess.org_id)
            .select_from(Organization)
            .outerjoin(
                OrgAppAccess,
                and_(
                    OrgAppAccess.org_id == Organization.id,
                    OrgAppAccess.app_id == app_id
                )
            )
            .where(or_(Organization.id.in_(target_org_ids), OrgAppAccess.app_id == app_id))
        )
        
        existing_accesses = access_query.fetchall()
        existing_access_org_ids = [access.id for access in existing_accesses if access.org_id is not None]
        valid_org_ids = [org.id for org in existing_accesses]
        
        # Filter target org IDs to only include valid ones
        target_org_ids = list(set(target_org_ids).intersection(set(valid_org_ids)))
        
        # Categorize organizations
        orgs_access_to_be_created = list(set(target_org_ids) - set(existing_access_org_ids))
        already_access_org_ids = list(set(target_org_ids) & set(existing_access_org_ids))
        invalid_org_ids = list(set(form.org_ids) - set(valid_org_ids))
        
        # Create new access records
        if orgs_access_to_be_created:
            access_records = []
            for org_id in orgs_access_to_be_created:
                access_record = {
                    "app_id": app_id,
                    "org_id": org_id,
                    "is_active": True,
                    "access_level": form.access_level,
                    "subscription_start": form.subscription_start,
                    "subscription_end": form.subscription_end,
                    "tags": form.tags,
                    "notes": form.notes,
                    "additional_config": form.additional_config,
                    "usage_metrics": form.usage_metrics
                }
                access_records.append(access_record)
            
            create_stmt = insert(OrgAppAccess).values(access_records)
            await db.execute(create_stmt)
            await db.commit()
        
        # Build message
        message_parts = []
        if orgs_access_to_be_created:
            message_parts.append(f"Created access for {len(orgs_access_to_be_created)} organizations")
        if already_access_org_ids:
            message_parts.append(f"{len(already_access_org_ids)} organizations already had access")
        if invalid_org_ids:
            message_parts.append(f"{len(invalid_org_ids)} organization IDs were invalid")

        message = ". ".join(message_parts) + "." if message_parts else "No changes made."

        response = AccessUpdateResponse(
            app_id=app_id,
            created_org_ids=orgs_access_to_be_created,
            existing_org_ids=already_access_org_ids,
            invalid_org_ids=invalid_org_ids,
            invalid_app_id=False,
            status=ResponseStatus.SUCCESS,
            message=message
        )

        logger.info(f"Organization app access updated: app_id={app_id}, created={len(orgs_access_to_be_created)}, existing={len(already_access_org_ids)}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization app access updated successfully",
            data=response.model_dump()
        )

    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating organization app access: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while updating organization app access",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error updating organization app access: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred while updating organization app access",
            data=None
        )


# Test handler
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = AddOrgAppAccessForm(
        app_id=1,
        org_ids=[1, 2, 3],
        access_level="premium",
        subscription_start=datetime.now(timezone.utc),
        subscription_end=datetime(2024, 12, 31, 23, 59, 59, tzinfo=timezone.utc),
        tags=["clinical", "research"],
        notes="Premium access for clinical research",
        additional_config={"api_rate_limit": "1000/hour"},
        usage_metrics={"monthly_calls": 0}
    )
    
    print("Testing org app access add...")
    result = test_handler(handler, form, stage='dev')
    print(result)
