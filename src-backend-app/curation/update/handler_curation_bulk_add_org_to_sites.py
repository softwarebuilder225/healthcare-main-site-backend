import logging
from typing import List
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import OrganizationSiteAssociation, KitsaSite
from common.sqlalchemy_models.user.org import Organization


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class BulkAddOrgToSitesForm(BaseModel):
    """Request model for bulk adding an organization to multiple sites"""
    site_ids: List[int] = Field(..., description="List of site IDs to associate with the organization")
    org_id: int = Field(..., description="Organization ID to associate with all specified sites")

    model_config = {
        "json_schema_extra": {
            "example": {
                "site_ids": [123, 456, 789],
                "org_id": 1,
            }
        }
    }


class BulkAssociationResponse(BaseModel):
    """Response model for bulk organization-site association"""
    org_id: int = Field(..., description="Organization ID")
    status: str = Field(..., description="Status of the bulk association")
    message: str = Field(..., description="Detailed message about the bulk association status")


async def handler(form: BulkAddOrgToSitesForm, db: DBSession):
    """Add an organization to multiple sites at once. Duplicates are ignored."""
    try:
        # Validate organization exists
        org_result = await db.execute(
            select(Organization.id).where(Organization.id == form.org_id)
        )
        if not org_result.scalar_one_or_none():
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Organization with ID {form.org_id} does not exist",
                data=None
            )

        # Validate which site IDs exist
        sites_result = await db.execute(
            select(KitsaSite.id).where(KitsaSite.id.in_(form.site_ids))
        )
        valid_site_ids = [row[0] for row in sites_result.all()]
        
        if not valid_site_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="None of the provided site IDs exist",
                data=None
            )

        # Insert all associations, database will ignore duplicates
        insert_stmt = insert(OrganizationSiteAssociation).values([
            {"site_id": site_id, "org_id": form.org_id}
            for site_id in valid_site_ids
        ])
        insert_stmt = insert_stmt.on_conflict_do_nothing(index_elements=['org_id', 'site_id'])
        await db.execute(insert_stmt)
        await db.commit()

        message = f"Successfully added organization {form.org_id} to sites"

        return BulkAssociationResponse(
            org_id=form.org_id,
            status=ResponseStatus.SUCCESS,
            message=message
        )

    except Exception as e:
        await db.rollback()
        logger.error(f"Error in bulk organization-site association: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error in bulk organization-site association: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = BulkAddOrgToSitesForm(
        site_ids=[5, 1700, 150],  # Mix of valid and invalid site IDs
        org_id=1,  # Organization to associate with
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)