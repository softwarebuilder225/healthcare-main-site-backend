import logging
from typing import List
from pydantic import BaseModel, Field
from sqlalchemy import select, delete, insert, and_, or_
from sqlalchemy.dialects.postgresql import insert as pg_insert

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import OrganizationSiteAssociation
from common.sqlalchemy_models.user.org import Organization


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class UpdateOrganisationSiteAssociationForm(BaseModel):
    """Request model for updating organisation-site associations"""
    site_id: int = Field(..., description="ID of the site to manage associations for")
    org_ids: List[int] = Field(..., description="List of organization IDs that should be associated with the site")
    user_id: int = Field(..., description="ID of the user performing the operation")

    model_config = {
        "json_schema_extra": {
            "example": {
                "site_id": 123,
                "org_ids": [1, 2, 3],
                "user_id": 1
            }
        }
    }


class AssociationUpdateResponse(BaseModel):
    """Response model for organization-site association updates"""
    site_id: int = Field(..., description="Site ID")
    created_org_ids: List[int] = Field(default_factory=list, description="Organization IDs that were newly associated")
    existing_org_ids: List[int] = Field(default_factory=list, description="Organization IDs that were already associated")
    deleted_org_ids: List[int] = Field(default_factory=list, description="Organization IDs that were disassociated")
    invalid_org_ids: List[int] = Field(default_factory=list, description="Organization IDs that don't exist")
    status: str = Field(..., description="Status of the association update")
    message: str = Field(..., description="Detailed message about the association update status")


async def handler(form: UpdateOrganisationSiteAssociationForm, db: DBSession):
    """Update organization-site associations - only specified org_ids will remain associated"""
    try:
        site_id = form.site_id
        target_org_ids = set(form.org_ids)
        user_id = form.user_id

        # Fetch all organizations and existing associations for the site
        # This LEFT JOIN ensures we get all organizations in target_org_ids,
        # with association data where it exists, and NULL where it doesn't
        associations_query = await db.execute(
            select(Organization.id, OrganizationSiteAssociation.site_id)
            .select_from(Organization)
            .outerjoin(
                OrganizationSiteAssociation,
                and_(
                    OrganizationSiteAssociation.org_id == Organization.id,
                    OrganizationSiteAssociation.site_id == site_id
                )
            )
            .where(or_(
                Organization.id.in_(target_org_ids), 
                OrganizationSiteAssociation.site_id == site_id
            ))
        )
        
        existing_associations = associations_query.fetchall()
        existing_associated_org_ids = [assoc.id for assoc in existing_associations if assoc.site_id is not None]
        valid_org_ids = [org.id for org in existing_associations]
        target_org_ids = list(set(target_org_ids).intersection(set(valid_org_ids)))
        
        # Determine what operations need to be performed
        orgs_to_be_disassociated = list(set(existing_associated_org_ids) - set(target_org_ids))
        orgs_to_be_associated = list(set(target_org_ids) - set(existing_associated_org_ids))
        existing_org_ids = list(set(target_org_ids).intersection(set(existing_associated_org_ids)))
        invalid_org_ids = list(set(form.org_ids) - set(valid_org_ids))
        
        # Delete associations that should no longer exist
        if orgs_to_be_disassociated:
            delete_stmt = delete(OrganizationSiteAssociation).where(
                and_(
                    OrganizationSiteAssociation.site_id == site_id,
                    OrganizationSiteAssociation.org_id.in_(orgs_to_be_disassociated)
                )
            )
            await db.execute(delete_stmt)
        
        # Create new associations
        if orgs_to_be_associated:
            insert_stmt = pg_insert(OrganizationSiteAssociation).values([
                {"site_id": site_id, "org_id": org_id} 
                for org_id in orgs_to_be_associated
            ])
            insert_stmt = insert_stmt.on_conflict_do_nothing(index_elements=['org_id', 'site_id'])
            await db.execute(insert_stmt)
        
        await db.commit()
        
        # Build response message
        message_parts = []
        if orgs_to_be_associated:
            message_parts.append(f"Created associations for {len(orgs_to_be_associated)} organizations")
        if orgs_to_be_disassociated:
            message_parts.append(f"Removed associations for {len(orgs_to_be_disassociated)} organizations")
        if existing_org_ids:
            message_parts.append(f"Maintained {len(existing_org_ids)} existing associations")
        if invalid_org_ids:
            message_parts.append(f"Ignored {len(invalid_org_ids)} invalid organization IDs")

        message = ". ".join(message_parts) + "." if message_parts else "No changes made."

        return AssociationUpdateResponse(
            site_id=site_id,
            created_org_ids=orgs_to_be_associated,
            existing_org_ids=existing_org_ids,
            deleted_org_ids=orgs_to_be_disassociated,
            invalid_org_ids=invalid_org_ids,
            status=ResponseStatus.SUCCESS,
            message=message
        )

    except Exception as e:
        await db.rollback()
        logger.error(f"Error updating organization-site associations: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error updating organization-site associations: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = UpdateOrganisationSiteAssociationForm(
        site_id=5,
        org_ids=[1, 2, 3],  # Only these orgs will be associated, others will be removed
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)