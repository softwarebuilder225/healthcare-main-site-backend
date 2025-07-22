import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrganizationRoleType
from common.sqlalchemy_models.user.user import User

# Set up logging
logger = logging.getLogger(__name__)

async def handler(user_id: int, db: DBSession):
    """
    Get a user's active organization.
    """
    try:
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
            Organization.website,
            Organization.logo_url,
            OrganizationMember.role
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
            # No active organization set, get all user's organizations
            orgs_query = select(
                OrganizationMember.org_id,
                Organization.id,
                Organization.name,
                Organization.org_type,
                Organization.org_uq_id,
                Organization.description,
                Organization.website,
                Organization.logo_url,
                OrganizationMember.role
            ).join(
                Organization,
                Organization.id == OrganizationMember.org_id
            ).where(
                OrganizationMember.user_id == user_id
            )
            
            orgs_result = await db.execute(orgs_query)
            orgs = orgs_result.all()
            
            if not orgs:
                # User doesn't belong to any organization
                return StandardResponse(
                    status=ResponseStatus.SUCCESS,
                    message="User doesn't belong to any organization",
                    data={
                        "active_organization": None,
                        "available_organizations": []
                    }
                )
            
            # Auto-activate the first organization
            first_org = orgs[0]
            org_member_id, org_id, name, org_type, org_uq_id, description, website, logo_url, role = first_org
            
            # Update the organization member to set it as active
            update_query = update(OrganizationMember).where(
                and_(
                    OrganizationMember.user_id == user_id,
                    OrganizationMember.org_id == org_id
                )
            ).values(is_active=True)
            
            await db.execute(update_query)
            await db.commit()
            
            logger.info(f"Auto-activated organization {org_id} for user {user_id}")
            
            # Return the newly activated organization
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Active organization set automatically",
                data={
                    "active_org": {
                        "id": org_id,
                        "name": name,
                        "org_type": org_type.value,
                        "org_uq_id": org_uq_id,
                        "description": description,
                        "website": website,
                        "logo_url": logo_url,
                        "role": role.value
                    }
                }
            )
        
        # Extract data from active organization
        org_id, name, org_type, org_uq_id, description, website, logo_url, role = active_org
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Active organization retrieved successfully",
            data={
                "active_org": {
                    "id": org_id,
                    "name": name,
                    "org_type": org_type.value,
                    "org_uq_id": org_uq_id,
                    "description": description,
                    "website": website,
                    "logo_url": logo_url,
                    "role": role.value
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
    user_id = 10
    result = test_handler(handler, user_id, stage='dev')
    print(result)