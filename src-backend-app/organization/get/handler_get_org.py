import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrganizationContact
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)

async def handler(org_id: int, db: DBSession):
    """
    Get organization information for general settings page.
    Returns basic organization info without sites list.
    For sites list, use the /organization/detail/sites endpoint with pagination.
    """
    try:
        settings = get_settings()
        
        # Get organization with contact info
        org_query = select(Organization, OrganizationContact).outerjoin(
            OrganizationContact,
            Organization.id == OrganizationContact.org_id
        ).where(Organization.id == org_id)
        org_result = await db.execute(org_query)
        result_row = org_result.first()
        
        if not result_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with ID {org_id} not found"
            )
        
        org, org_contact = result_row
        
        # Build organization response
        org_data = {
            "id": org.id,
            "org_uq_id": org.org_uq_id,
            "profile_id": org.profile_id,
            "name": org.name,
            "org_type": org.org_type.value,
            "description": org.description,
            "website": org_contact.website_url if org_contact else None,
            "phone": org_contact.phone if org_contact else None,
            "email": org_contact.email if org_contact else None,
            "logo_url": (
                settings.s3_key_to_datastore_url(org.profile_photo_thumbnail_url)
                if org.profile_photo_thumbnail_url else None
            ),
            "address": {
                "address1": org.address1,
                "address2": org.address2,
                "city": org.city,
                "state": org.state,
                "postal_code": org.postal_code,
                "country": org.country
            }
        }
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization information retrieved successfully",
            data=org_data
        )
        
    except SQLAlchemyError as dbe:
        logger.error(f"Database error getting organization: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while getting organization information"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error getting organization: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while getting organization information"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    org_id = 1
    result = test_handler(handler, org_id, stage='dev')
    print(result)

