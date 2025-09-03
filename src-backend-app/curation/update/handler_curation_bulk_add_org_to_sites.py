import logging
from typing import List
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.dialects.postgresql import insert as pg_insert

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
    org_name: str = Field(..., description="Organization name")
    total_sites_requested: int = Field(..., description="Total number of sites requested for association")
    created_associations: List[int] = Field(default_factory=list, description="Site IDs where new associations were created")
    existing_associations: List[int] = Field(default_factory=list, description="Site IDs that were already associated")
    invalid_site_ids: List[int] = Field(default_factory=list, description="Site IDs that don't exist")
    status: str = Field(..., description="Status of the bulk association")
    message: str = Field(..., description="Detailed message about the bulk association status")


async def handler(form: BulkAddOrgToSitesForm, db: DBSession):
    """Add an organization to multiple sites at once"""
    try:
        site_ids = form.site_ids
        org_id = form.org_id

        # Validate that the organization exists
        org_query = await db.execute(
            select(Organization.id, Organization.name)
            .where(Organization.id == org_id)
        )
        org_result = org_query.fetchone()
        
        if not org_result:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Organization with ID {org_id} does not exist",
                data=None
            )
        
        org_name = org_result.name

        # Validate which site IDs exist
        sites_query = await db.execute(
            select(KitsaSite.id)
            .where(KitsaSite.id.in_(site_ids))
        )
        valid_site_ids = [row.id for row in sites_query.fetchall()]
        invalid_site_ids = list(set(site_ids) - set(valid_site_ids))

        if not valid_site_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="None of the provided site IDs exist",
                data=None
            )

        # Check which sites are already associated with this organization
        existing_associations_query = await db.execute(
            select(OrganizationSiteAssociation.site_id)
            .where(
                and_(
                    OrganizationSiteAssociation.org_id == org_id,
                    OrganizationSiteAssociation.site_id.in_(valid_site_ids)
                )
            )
        )
        existing_associated_site_ids = [row.site_id for row in existing_associations_query.fetchall()]

        # Determine which sites need new associations
        sites_to_associate = list(set(valid_site_ids) - set(existing_associated_site_ids))

        # Create new associations for sites that aren't already associated
        created_associations = []
        if sites_to_associate:
            insert_values = [
                {"site_id": site_id, "org_id": org_id} 
                for site_id in sites_to_associate
            ]
            
            insert_stmt = pg_insert(OrganizationSiteAssociation).values(insert_values)
            insert_stmt = insert_stmt.on_conflict_do_nothing(index_elements=['org_id', 'site_id'])
            await db.execute(insert_stmt)
            created_associations = sites_to_associate

        await db.commit()

        # Build response message
        message_parts = []
        if created_associations:
            message_parts.append(f"Created associations for {len(created_associations)} sites")
        if existing_associated_site_ids:
            message_parts.append(f"Found {len(existing_associated_site_ids)} existing associations")
        if invalid_site_ids:
            message_parts.append(f"Ignored {len(invalid_site_ids)} invalid site IDs")

        message = ". ".join(message_parts) + "." if message_parts else "No changes made."

        return BulkAssociationResponse(
            org_id=org_id,
            org_name=org_name,
            total_sites_requested=len(site_ids),
            created_associations=created_associations,
            existing_associations=existing_associated_site_ids,
            invalid_site_ids=invalid_site_ids,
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
        site_ids=[5, 272077, 150],  # Mix of valid and invalid site IDs
        org_id=1,  # Organization to associate with
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)