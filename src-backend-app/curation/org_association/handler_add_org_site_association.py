import logging
from pydantic import BaseModel, Field
from typing import List
from sqlalchemy import  select, update, and_
from sqlalchemy.dialects.postgresql import insert

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import OrganizationSiteAssociation


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class AddOrganisationAssociationForm(BaseModel):
    """Request model for adding organisation-site associations"""
    org_id: int = Field(..., description="List of Kitsa IDs to associate with organisations")
    site_id: int = Field(..., description="ID of the site to associate with organisations")
    user_id: int = Field(..., description="ID of the user performing the association")

    model_config = {
        "json_schema_extra": {
            "example": {
                "org_id": 123,
                "site_id": 123,
                "user_id": 1
            }
        }
    }


async def handler(form: AddOrganisationAssociationForm, db: DBSession):
    """Approve pending site renames"""
    try:
        org_id = form.org_id
        site_id = form.site_id

        stmt= insert(OrganizationSiteAssociation).values(
            org_id=org_id,
            site_id=site_id
        )
        stmt = stmt.on_conflict_do_nothing(index_elements=['org_id', 'site_id'])
        result = await db.execute(stmt)
        if result.rowcount == 0:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Organisation-site association already exists",
                data=None
            )
        await db.commit()
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organisation-site association added successfully",
            data=None
        )

    except Exception as e:
        await db.rollback()
        logger.error(f"Error adding organisation-site association: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error adding organisation-site association: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = AddOrganisationAssociationForm(
        org_id=1,
        site_id=5
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)