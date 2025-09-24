import logging
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from sqlalchemy import select, delete, and_
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.apps.app import AppList, OrgAppAccess
from common.sqlalchemy_models.user.org import Organization

logger = logging.getLogger(__name__)


class RemoveOrgAppAccessForm(BaseModel):
    """Form for removing organization app access"""
    
    app_id: int = Field(..., description="App ID to remove access from")
    org_ids: List[int] = Field(..., min_items=1, description="List of organization IDs to remove access from")

    model_config = {
        "json_schema_extra": {
            "example": {
                "app_id": 1,
                "org_ids": [1, 2, 3]
            }
        }
    }


class AccessRemovalResponse(BaseModel):
    """Response model for organization app access removal"""
    app_id: int = Field(..., description="App ID")
    removed_org_ids: List[int] = Field(default_factory=list, description="Organization IDs that had access removed")
    not_found_org_ids: List[int] = Field(default_factory=list, description="Organization IDs that didn't have access")
    invalid_org_ids: List[int] = Field(default_factory=list, description="Organization IDs that don't exist")
    invalid_app_id: bool = Field(False, description="Whether the app ID is invalid")
    status: str = Field(..., description="Status of the access removal")
    message: str = Field(..., description="Detailed message about the access removal status")


async def handler(form: RemoveOrgAppAccessForm, db: DBSession) -> StandardResponse:
    """Remove organization app access"""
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

        # Fetch existing access records for the specified app and orgs
        access_query = await db.execute(
            select(OrgAppAccess.org_id)
            .where(
                and_(
                    OrgAppAccess.app_id == app_id,
                    OrgAppAccess.org_id.in_(target_org_ids)
                )
            )
        )
        
        existing_access_org_ids = [access.org_id for access in access_query.fetchall()]
        
        # Fetch all valid organization IDs to check for invalid ones
        org_query = await db.execute(
            select(Organization.id)
            .where(Organization.id.in_(target_org_ids))
        )
        valid_org_ids = [org.id for org in org_query.fetchall()]
        
        # Categorize organizations
        orgs_to_remove = list(set(target_org_ids) & set(existing_access_org_ids))
        not_found_org_ids = list(set(target_org_ids) - set(existing_access_org_ids))
        invalid_org_ids = list(set(target_org_ids) - set(valid_org_ids))
        
        # Remove access records
        if orgs_to_remove:
            delete_stmt = delete(OrgAppAccess).where(
                and_(
                    OrgAppAccess.app_id == app_id,
                    OrgAppAccess.org_id.in_(orgs_to_remove)
                )
            )
            await db.execute(delete_stmt)
            await db.commit()
        
        # Build message
        message_parts = []
        if orgs_to_remove:
            message_parts.append(f"Removed access for {len(orgs_to_remove)} organizations")
        if not_found_org_ids:
            message_parts.append(f"{len(not_found_org_ids)} organizations didn't have access")
        if invalid_org_ids:
            message_parts.append(f"{len(invalid_org_ids)} organization IDs were invalid")

        message = ". ".join(message_parts) + "." if message_parts else "No changes made."

        response = AccessRemovalResponse(
            app_id=app_id,
            removed_org_ids=orgs_to_remove,
            not_found_org_ids=not_found_org_ids,
            invalid_org_ids=invalid_org_ids,
            invalid_app_id=False,
            status=ResponseStatus.SUCCESS,
            message=message
        )

        logger.info(f"Organization app access removed: app_id={app_id}, removed={len(orgs_to_remove)}, not_found={len(not_found_org_ids)}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization app access removed successfully",
            data=response.model_dump()
        )

    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error removing organization app access: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while removing organization app access",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error removing organization app access: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred while removing organization app access",
            data=None
        )


# Test handler
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = RemoveOrgAppAccessForm(
        app_id=1,
        org_ids=[1, 2, 3]
    )
    
    print("Testing org app access remove...")
    result = test_handler(handler, form, stage='dev')
    print(result)
