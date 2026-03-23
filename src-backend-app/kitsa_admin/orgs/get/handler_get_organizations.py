import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, or_, func
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrgType, OrganizationRoleType, OrganizationContact
from common.sqlalchemy_models.user.user import User
from common.utils.pagination import get_pagination_dict
from common.utils.config_settings import get_settings



# Set up logging
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

class GetOrganizationsForm(BaseModel):
    """Request parameters for retrieving organizations"""
    user_id     : int = Field(..., description="User ID making the request")
    org_id      : Optional[int] = Field(None, description="Specific organization ID to fetch")
    name        : Optional[str] = Field(None, description="Filter by name (partial match)")
    website     : Optional[str] = Field(None, description="Filter by website (partial match)")
    org_type    : Optional[str] = Field(None, description="Filter by organization type")
    page        : int = Field(0, ge=0, description="Page number (0-based indexing)")
    limit       : int = Field(50, gt=0,le=100, description="Results per page")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": None,
                "name": "Research",
                "website": "www",
                "org_type": "SMO",
                "page": 0,
                "limit": 50,
            }
        }
    }

async def get_organizations(form: GetOrganizationsForm, db: DBSession):
    """
    Get organizations with optional filters.
    """
    # Build the base query - select both Organization and OrganizationContact
    query = select(Organization, OrganizationContact).outerjoin(
        OrganizationContact,
        Organization.id == OrganizationContact.org_id
    )
    user_id = form.user_id
    settings = get_settings()
    
    # Apply filters if provided
    if form.org_id:
        query = query.where(Organization.id == form.org_id)

    if form.name:
        query = query.where(Organization.name.ilike(f"%{form.name}%"))

    if form.website:
        query = query.where(OrganizationContact.website_url.ilike(f"%{form.website}%"))
    
    if form.org_type:
        # Handle both string and enum
        org_type_filter = OrgType(form.org_type) if isinstance(form.org_type, str) else form.org_type
        query = query.where(Organization.org_type == org_type_filter)
    
    # Create count query before applying pagination
    count_query = select(func.count()).select_from(query.subquery())
    
    # Apply pagination to main query
    query = query.offset(form.page * form.limit).limit(form.limit)
    
    # Execute queries
    result = await db.execute(query)
    org_rows = result.all()
    
    count_result = await db.execute(count_query)
    total_count = count_result.scalar()
    
    # Format the response
    orgs_data = []
    for org, org_contact in org_rows:
        # Manually set the contact relationship to avoid lazy loading
        if org_contact:
            org.contact = org_contact
            
        org_dict = {
            "id": org.id,
            "org_uq_id": org.org_uq_id,
            "profile_id": org.profile_id,
            "name": org.name,
            "org_type": org.org_type.value,
            "description": org.description,
            "website": org_contact.website_url if org_contact else None,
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
            },
            "contact": {
                "phone": org_contact.phone if org_contact else None,
                "email": org_contact.email if org_contact else None
            },
            "is_profile_visible": org.is_profile_visible
        }
               
        orgs_data.append(org_dict)
    
    # Get pagination metadata
    pagination = get_pagination_dict(
        total_count=total_count,
        page=form.page,
        limit=form.limit
    )
    
    # Return response
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Organizations retrieved successfully",
        data={
            "organizations": orgs_data,
            "pagination": pagination
        }
    )

async def handler(form: GetOrganizationsForm, db: DBSession):
    """
    Get organizations based on search parameters.
    - All users can see organizations they are members of
    - Kitsa admins and superadmins can see all organizations
    """
    try:
        return await get_organizations(form, db)
            
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving organizations: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving organizations"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error retrieving organizations: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred retrieving organizations"
        )


    
if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetOrganizationsForm(
        user_id=50,
        # name=None,
        # org_id=1,
        # org_type='smo',
        page=0,
        limit=10
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)