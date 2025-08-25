import logging
from pydantic import BaseModel, Field
from typing import List
from sqlalchemy import  delete, select, update, and_
from sqlalchemy.dialects.postgresql import insert

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import OrganizationSiteAssociation


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class RemoveOrganisationAssociationForm(BaseModel):
    """Request model for removing organisation-site associations"""
    org_id: int = Field(..., description="List of Kitsa IDs to disassociate from organisations")
    site_id: int = Field(..., description="ID of the site to disassociate from organisations")
    user_id: int = Field(..., description="ID of the user performing the disassociation")

    model_config = {
        "json_schema_extra": {
            "example": {
                "org_id": 123,
                "site_id": 123,
                "user_id" : 1
            }
        }
    }


async def handler(form: RemoveOrganisationAssociationForm, db: DBSession):
    """Approve pending site renames"""
    try:
        org_id = form.org_id
        site_id = form.site_id

        stmt = delete(OrganizationSiteAssociation).where(
            and_(
                OrganizationSiteAssociation.org_id == org_id,
                OrganizationSiteAssociation.site_id == site_id
            )
        )
        result = await db.execute(stmt)
        if result.rowcount == 0:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Organisation-site association does not exist",
                data=None
            )
        await db.commit()
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organisation-site association removed successfully",
            data=None
        )

    except Exception as e:
        await db.rollback()
        logger.error(f"Error removing organisation-site association: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error removing organisation-site association: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = RemoveOrganisationAssociationForm(
        org_id=1,
        site_id=5
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)