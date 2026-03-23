import logging
from typing import List, Optional
from pydantic import BaseModel, Field
from fastapi import Depends
from sqlalchemy import select, join, func, desc, and_, or_, outerjoin
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.util_user_permissions import check_kitsa_admin_superadmin

# Import the necessary models
from common.sqlalchemy_models.user.org import Organization, OrganizationContact

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class OrgSimplifiedDetailRequest(BaseModel):
    """Request model for retrieving an organization simplified detail"""
    profile_id    : str = Field(..., description="The Profile ID of the organization to retrieve")
    user_id       : Optional[int] = Field(None, description="User ID of the caller - Added by system")
    active_org_id : Optional[int] = Field(None, description="Active org ID of the caller - Added by system")

    model_config = {
        "json_schema_extra": {
            "example": {
                "profile_id": "example-org-profile-id",
            }
        }
    }


class OrgDetailResponse(BaseModel):
    """Response model for the organization simplified detail endpoint"""
    # Organization Details
    org_id: int
    profile_id: str
    org_uq_id: str
    org_type: str
    name: str
    description: Optional[str] = None
    is_profile_visible: bool = True
    
    # Location
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    
    # Contact
    website_url: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None


async def handler(request: OrgSimplifiedDetailRequest, db: DBSession):
    try:
        # Single query with join to get organization and contact data
        query = (
            select(
                Organization.id,
                Organization.profile_id,
                Organization.org_uq_id,
                Organization.org_type,
                Organization.name,
                Organization.description,
                Organization.is_profile_visible,
                Organization.city,
                Organization.state,
                Organization.country,
                Organization.latitude,
                Organization.longitude,
                OrganizationContact.website_url,
                OrganizationContact.phone,
                OrganizationContact.email
            )
            .outerjoin(OrganizationContact, Organization.id == OrganizationContact.org_id)
            .where(Organization.profile_id == request.profile_id)
        )
        
        result = await db.execute(query)
        row = result.first()
        
        if not row:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Organization with profile_id {request.profile_id} not found",
                data=None
            )

        # Enforce visibility: if profile is private, only org members and Kitsa admins may view it
        if not row.is_profile_visible:
            is_org_member = request.active_org_id == row.id
            if not is_org_member:
                is_kitsa_admin = (
                    request.user_id is not None and
                    await check_kitsa_admin_superadmin(request.user_id, db)
                )
                if not is_kitsa_admin:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Organization with profile_id {request.profile_id} not found",
                        data=None
                    )

        # Initialize the response with organization details
        response = OrgDetailResponse(
            org_id=row.id,
            profile_id=row.profile_id,
            org_uq_id=row.org_uq_id,
            org_type=row.org_type.value,
            name=row.name,
            description=row.description,
            is_profile_visible=row.is_profile_visible if row.is_profile_visible is not None else True,
            city=row.city,
            state=row.state,
            country=row.country,
            latitude=float(row.latitude) if row.latitude else None,
            longitude=float(row.longitude) if row.longitude else None,
            website_url=row.website_url,
            phone=row.phone,
            email=row.email
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization details retrieved successfully",
            data=response.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error retrieving organization detail: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving organization detail: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = OrgSimplifiedDetailRequest(
        profile_id="f8bece33-7201-4d6b-a44b-820351b24425",
        active_org_id=40,
        user_id=73
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
