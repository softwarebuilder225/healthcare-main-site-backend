"""
Handler for updating an existing site team member.
"""

import logging
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, EmailStr
from sqlalchemy import select, and_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import SiteTeamMember, KitsaSite, OrganizationSiteAssociation
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin


logger = logging.getLogger(__name__)


class UpdateSiteMemberForm(BaseModel):
    """Request model for updating a site team member"""
    member_id: Optional[int] = Field(None, description="ID of the team member to update")
    
    # Personal Information (all optional for partial updates)
    first_name: Optional[str] = Field(None, min_length=1, max_length=100, description="First name")
    last_name: Optional[str] = Field(None, min_length=1, max_length=100, description="Last name")
    middle_name: Optional[str] = Field(None, max_length=100, description="Middle name")
    title: Optional[str] = Field(None, max_length=255, description="Title (Dr., Prof., etc.)")
    email: Optional[EmailStr] = Field(None, description="Email address")
    phone: Optional[str] = Field(None, max_length=50, description="Phone number")
    mobile_phone: Optional[str] = Field(None, max_length=50, description="Mobile phone number")
    
    # Role and Status
    department: Optional[str] = Field(None, max_length=255, description="Department")
    role: Optional[str] = Field(None, min_length=1, max_length=100, description="Role")
    job_title: Optional[str] = Field(None, max_length=255, description="Job title")
    is_active: Optional[bool] = Field(None, description="Whether the member is active")
    
    # Professional Information
    credentials: Optional[List[str]] = Field(None, description="Credentials (MD, PhD, RN, etc.)")
    qualifications: Optional[Dict[str, Any]] = Field(None, description="Additional qualifications")
    social_profiles: Optional[Dict[str, Any]] = Field(None, description="Social media profiles")
    
    # CV and Documents
    cv_url: Optional[str] = Field(None, max_length=512, description="URL to CV document")
    cv_filename: Optional[str] = Field(None, max_length=255, description="Original CV filename")
    cv_info: Optional[List[str]] = Field(None, description="CV information")
    
    # Additional metadata
    tags: Optional[List[str]] = Field(None, description="Tags for skills, expertise, etc.")
    notes: Optional[str] = Field(None, description="Internal notes")
    external_references: Optional[Dict[str, Any]] = Field(None, description="External profile links")

    # System fields - will be set by the route handler
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")
    active_org_id: Optional[int] = Field(None, description="Active organization ID - Added by system")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "member_id": 123,
                "email": "john.smith.updated@example.com",
                "phone": "+1-555-9999",
                "department": "Clinical Research",
                "is_active": True,
                "tags": ["oncology", "clinical trials", "immunotherapy", "CAR-T"]
            }
        }
    }


async def handler(request: UpdateSiteMemberForm, db: DBSession):
    """
    Update an existing site team member.
    Only updates fields that are provided (partial updates supported).
    Organization admins/superadmins can update members from sites their org has access to.
    Kitsa admins/superadmins can update members from any site regardless of organization association.
    """
    try:
        user_id = request.user_id
        active_org_id = request.active_org_id
        
        # 1. Get the existing member with site information
        member_query = (
            select(SiteTeamMember)
            .where(SiteTeamMember.id == request.member_id)
            .options(joinedload(SiteTeamMember.site))
        )
        member_result = await db.execute(member_query)
        member = member_result.scalars().first()
        
        if not member:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Team member not found with id: {request.member_id}",
                data=None
            )
        
        # Get the associated site
        site = member.site
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Associated site not found for this team member",
                data=None
            )
        
        # 2. Check if user is a Kitsa admin/superadmin (they can update members from any site)
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(user_id, db)
        
        if not is_kitsa_admin_superadmin:
            # If not Kitsa admin, check organization-site association and org permissions
            
            # Check if the organization has access to this site
            org_site_query = select(OrganizationSiteAssociation).where(
                and_(
                    OrganizationSiteAssociation.org_id == active_org_id,
                    OrganizationSiteAssociation.site_id == site.id
                )
            )
            org_site_result = await db.execute(org_site_query)
            org_site_association = org_site_result.scalars().first()
            
            if not org_site_association:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Organization does not have access to this site",
                    data=None
                )

            # Check user permissions - must be admin/superadmin of the organization
            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
            
            if not has_permission:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="You don't have permission to update site team members. Organization admin or superadmin role required.",
                    data=None
                )
        
        # 3. Update only the fields that were provided
        # Exclude member_id and system fields (user_id, active_org_id)
        update_data = request.model_dump(
            exclude_unset=True, 
            exclude={'member_id', 'user_id', 'active_org_id'}
        )
        
        for field, value in update_data.items():
            if hasattr(member, field):
                setattr(member, field, value)
        
        await db.commit()
        await db.refresh(member)
        
        # 4. Return updated member data
        member_data = {
            "id": member.id,
            "display_name": member.display_name,
            "full_name": member.full_name,
            "first_name": member.first_name,
            "last_name": member.last_name,
            "middle_name": member.middle_name,
            "title": member.title,
            "email": member.email,
            "phone": member.phone,
            "mobile_phone": member.mobile_phone,
            "department": member.department,
            "role": member.role,
            "job_title": member.job_title,
            "is_active": member.is_active,
            "credentials": member.credentials,
            "qualifications": member.qualifications,
            "social_profiles": member.social_profiles,
            "cv_url": member.cv_url,
            "cv_filename": member.cv_filename,
            "cv_info": member.cv_info,
            "tags": member.tags,
            "notes": member.notes,
            "external_references": member.external_references,
            "site_id": member.site_id
        }
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site team member updated successfully",
            data=member_data
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating site team member: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while updating site team member",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Error updating site team member: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error updating site team member: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test update
    request = UpdateSiteMemberForm(
        member_id=2,
        email="updated.email@example.com",
        phone="+1-555-8888",
        department="Advanced Research",
        tags=["updated", "research", "oncology"],
        user_id=47,
        active_org_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
