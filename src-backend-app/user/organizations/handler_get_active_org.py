import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrganizationRoleType, OrganizationContact
from common.sqlalchemy_models.user.user import User
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)

async def handler(user_id: int, db: DBSession):
    """
    Get a user's active organization.
    """
    try:
        settings = get_settings()
        # Check if user exists
        user_query = select(User).where(User.id == user_id)
        user_result = await db.execute(user_query)
        user = user_result.scalars().first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {user_id} not found"
            )
        
        # Get user's active organization
        active_org_query = select(
            Organization.id,
            Organization.name,
            Organization.org_type,
            Organization.org_uq_id,
            Organization.description,
            Organization.logo_url,
            Organization.profile_id,
            Organization.profile_photo_original_url,
            Organization.profile_photo_thumbnail_url,
            Organization.profile_photo_medium_url,
            Organization.address1,
            Organization.address2,
            Organization.city,
            Organization.state,
            Organization.postal_code,
            Organization.country,
            OrganizationContact.website_url,
            OrganizationContact.phone,
            OrganizationContact.email,
            OrganizationMember.role,
        ).outerjoin(
            OrganizationContact,
            Organization.id == OrganizationContact.org_id
        ).join(
            OrganizationMember,
            and_(
                OrganizationMember.org_id == Organization.id,
                OrganizationMember.user_id == user_id,
                OrganizationMember.is_active == True
            )
        )
        
        active_org_result = await db.execute(active_org_query)
        active_org = active_org_result.first()
        
        if not active_org:
            logger.info(f"return No Org for user {user_id}")
            
            # Return a response indicating no active organization
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No active organization found for user",
                data={
                    "active_org": {
                        "id": None,
                        "name": "No Organization",
                        "org_type": "no-org",
                        "org_uq_id": "no-org",
                        "description": "No Organization",
                        "website": None,
                        "logo_url": None,
                        "role": "viewer" # Default role when no org is active
                    }
                }
            )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Active organization retrieved successfully",
            data={
                "active_org": {
                    "user_id": user_id,
                    "id": active_org.id,
                    "profile_id": active_org.profile_id,
                    "name": active_org.name,
                    "org_type": active_org.org_type.value,
                    "org_uq_id": active_org.org_uq_id,
                    "description": active_org.description,
                    "website": active_org.website_url,  # from OrganizationContact
                    "logo_url": (
                        settings.s3_key_to_datastore_url(active_org.profile_photo_thumbnail_url)
                        if active_org.profile_photo_thumbnail_url else None
                    ),
                     "address": {
                        "address1": active_org.address1,
                        "address2": active_org.address2,
                        "city": active_org.city,
                        "state": active_org.state,
                        "postal_code": active_org.postal_code,
                        "country": active_org.country
                    },
                    "contact": {
                        "phone": active_org.phone,  # from OrganizationContact
                        "email": active_org.email   # from OrganizationContact
                    },
                    "role": active_org.role.value
                }
            }
        )
        
    except SQLAlchemyError as dbe:
        logger.error(f"Database error getting active organization: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while getting active organization"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error getting active organization: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while getting active organization"
        )
    
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    user_id = 1
    result = test_handler(handler, user_id, stage='dev')
    print(result)