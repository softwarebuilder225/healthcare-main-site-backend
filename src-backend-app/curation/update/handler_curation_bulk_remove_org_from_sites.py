import logging
from typing import List
from pydantic import BaseModel, Field
from sqlalchemy import select, delete, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import OrganizationSiteAssociation, KitsaSite
from common.sqlalchemy_models.user.org import Organization


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class BulkRemoveOrgFromSitesForm(BaseModel):
    """Request model for bulk removing an organization from multiple sites"""
    site_ids: List[int] = Field(..., description="List of site IDs to disassociate from the organization")
    org_id: int = Field(..., description="Organization ID to disassociate from all specified sites")

    model_config = {
        "json_schema_extra": {
            "example": {
                "site_ids": [123, 456, 789],
                "org_id": 1,
            }
        }
    }


class BulkDisassociationResponse(BaseModel):
    """Response model for bulk organization-site disassociation"""
    org_id: int = Field(..., description="Organization ID")
    org_name: str = Field(..., description="Organization name")
    total_sites_requested: int = Field(..., description="Total number of sites requested for disassociation")
    removed_associations: List[int] = Field(default_factory=list, description="Site IDs where associations were removed")
    non_associated_sites: List[int] = Field(default_factory=list, description="Site IDs that were not associated")
    invalid_site_ids: List[int] = Field(default_factory=list, description="Site IDs that don't exist")
    status: str = Field(..., description="Status of the bulk disassociation")
    message: str = Field(..., description="Detailed message about the bulk disassociation status")


async def handler(form: BulkRemoveOrgFromSitesForm, db: DBSession):
    """Remove an organization from multiple sites at once"""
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

        # Check which sites are currently associated with this organization
        existing_associations_query = await db.execute(
            select(OrganizationSiteAssociation.site_id)
            .where(
                and_(
                    OrganizationSiteAssociation.org_id == org_id,
                    OrganizationSiteAssociation.site_id.in_(valid_site_ids)
                )
            )
        )
        associated_site_ids = [row.site_id for row in existing_associations_query.fetchall()]

        # Determine which sites are not associated
        non_associated_sites = list(set(valid_site_ids) - set(associated_site_ids))

        # Remove associations for sites that are currently associated
        removed_associations = []
        if associated_site_ids:
            delete_stmt = delete(OrganizationSiteAssociation).where(
                and_(
                    OrganizationSiteAssociation.org_id == org_id,
                    OrganizationSiteAssociation.site_id.in_(associated_site_ids)
                )
            )
            await db.execute(delete_stmt)
            removed_associations = associated_site_ids

        await db.commit()

        # Build response message
        message_parts = []
        if removed_associations:
            message_parts.append(f"Removed associations for {len(removed_associations)} sites")
        if non_associated_sites:
            message_parts.append(f"Found {len(non_associated_sites)} sites that were not associated")
        if invalid_site_ids:
            message_parts.append(f"Ignored {len(invalid_site_ids)} invalid site IDs")

        message = ". ".join(message_parts) + "." if message_parts else "No changes made."

        return BulkDisassociationResponse(
            org_id=org_id,
            org_name=org_name,
            total_sites_requested=len(site_ids),
            removed_associations=removed_associations,
            non_associated_sites=non_associated_sites,
            invalid_site_ids=invalid_site_ids,
            status=ResponseStatus.SUCCESS,
            message=message
        )

    except Exception as e:
        await db.rollback()
        logger.error(f"Error in bulk organization-site disassociation: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error in bulk organization-site disassociation: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = BulkRemoveOrgFromSitesForm(
        site_ids=[5, 272077, 999999],  # Mix of valid and invalid site IDs
        org_id=1,  # Organization to disassociate from
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)