"""
Handler for creating a new site team member.
"""

import logging
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, EmailStr
from sqlalchemy import select, and_
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite, SiteTeamMember, OrganizationSiteAssociation
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin


logger = logging.getLogger(__name__)


class CreateSiteMemberForm(BaseModel):
    """Request model for creating a new site team member"""
    profile_id: Optional[str] = Field(None, description="Profile ID of the site")

    # Personal Information (required)
    first_name: str = Field(..., min_length=1, max_length=100, description="First name of the team member")
    last_name: str = Field(..., min_length=1, max_length=100, description="Last name of the team member")
    role: str = Field(..., min_length=1, max_length=100, description="Role of the team member")
    
    # Personal Information (optional)
    middle_name: Optional[str] = Field(None, max_length=100, description="Middle name")
    title: Optional[str] = Field(None, max_length=255, description="Title (Dr., Prof., etc.)")
    email: Optional[EmailStr] = Field(None, description="Email address")
    phone: Optional[str] = Field(None, max_length=50, description="Phone number")
    mobile_phone: Optional[str] = Field(None, max_length=50, description="Mobile phone number")
    
    # Role and Status
    department: Optional[str] = Field(None, max_length=255, description="Department")
    job_title: Optional[str] = Field(None, max_length=255, description="Job title")
    is_active: bool = Field(True, description="Whether the member is active")
    
    # Professional Information
    credentials: Optional[List[str]] = Field(default_factory=list, description="Credentials (MD, PhD, RN, etc.)")
    qualifications: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional qualifications")
    social_profiles: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Social media profiles")
    
    # CV and Documents
    cv_url: Optional[str] = Field(None, max_length=512, description="URL to CV document")
    cv_filename: Optional[str] = Field(None, max_length=255, description="Original CV filename")
    cv_info: Optional[List[str]] = Field(default_factory=list, description="CV information")
    
    # Additional metadata
    tags: Optional[List[str]] = Field(default_factory=list, description="Tags for skills, expertise, etc.")
    notes: Optional[str] = Field(None, description="Internal notes")
    external_references: Optional[Dict[str, Any]] = Field(default_factory=dict, description="External profile links")
    
    # System fields - will be set by the route handler
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")
    active_org_id: Optional[int] = Field(None, description="Active organization ID - Added by system")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "profile_id": "clinical-resear-philadelph-pennsylvania-f7b195",
                "first_name": "John",
                "last_name": "Smith",
                "middle_name": "Michael",
                "title": "Dr.",
                "email": "john.smith@example.com",
                "phone": "+1-555-0123",
                "mobile_phone": "+1-555-0124",
                "department": "Oncology",
                "role": "Principal Investigator",
                "job_title": "Lead Researcher",
                "is_active": True,
                "credentials": ["MD", "PhD"],
                "qualifications": {
                    "board_certified": True,
                    "specialties": ["Medical Oncology", "Hematology"]
                },
                "tags": ["oncology", "clinical trials", "immunotherapy"],
                "notes": "Leading investigator for Phase III trials"
            }
        }
    }


async def handler(request: CreateSiteMemberForm, db: DBSession):
    """
    Create a new site team member.
    Organization admins/superadmins can create members for sites their org has access to.
    Kitsa admins/superadmins can create members for any site regardless of organization association.
    """
    try:
        user_id = request.user_id
        active_org_id = request.active_org_id
        
        # 1. Verify site exists
        site_query = select(KitsaSite).where(KitsaSite.profile_id == request.profile_id)
        site_result = await db.execute(site_query)
        site = site_result.scalars().first()
        
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site not found with profile_id: {request.profile_id}",
                data=None
            )
        
        # 2. Check if user is a Kitsa admin/superadmin (they can create members for any site)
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
                    message="You don't have permission to create site team members. Organization admin or superadmin role required.",
                    data=None
                )
        
        # 3. Create new team member
        new_member = SiteTeamMember(
            site_id=site.id,
            first_name=request.first_name,
            last_name=request.last_name,
            middle_name=request.middle_name,
            title=request.title,
            email=request.email,
            phone=request.phone,
            mobile_phone=request.mobile_phone,
            department=request.department,
            role=request.role,
            job_title=request.job_title,
            is_active=request.is_active,
            credentials=request.credentials or [],
            qualifications=request.qualifications or {},
            social_profiles=request.social_profiles or {},
            cv_url=request.cv_url,
            cv_filename=request.cv_filename,
            cv_info=request.cv_info or [],
            tags=request.tags or [],
            notes=request.notes,
            external_references=request.external_references or {}
        )
        
        db.add(new_member)
        await db.commit()
        await db.refresh(new_member)
        
        # 4. Return created member data
        member_data = {
            "id": new_member.id,
            "display_name": new_member.display_name,
            "full_name": new_member.full_name,
            "first_name": new_member.first_name,
            "last_name": new_member.last_name,
            "middle_name": new_member.middle_name,
            "title": new_member.title,
            "email": new_member.email,
            "phone": new_member.phone,
            "mobile_phone": new_member.mobile_phone,
            "department": new_member.department,
            "role": new_member.role,
            "job_title": new_member.job_title,
            "is_active": new_member.is_active,
            "credentials": new_member.credentials,
            "qualifications": new_member.qualifications,
            "social_profiles": new_member.social_profiles,
            "cv_url": new_member.cv_url,
            "cv_filename": new_member.cv_filename,
            "cv_info": new_member.cv_info,
            "tags": new_member.tags,
            "notes": new_member.notes,
            "external_references": new_member.external_references
        }
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site team member created successfully",
            data=member_data
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error creating site team member: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while creating site team member",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Error creating site team member: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error creating site team member: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test creation
    request = CreateSiteMemberForm(
        profile_id="clinical-resear-philadelph-pennsylvania-f7b195",
        first_name="Jane",
        last_name="Doe",
        title="Dr.",
        email="jane.doe@example.com",
        role="Clinical Coordinator",
        credentials=["RN", "MSN"],
        tags=["nursing", "patient care"],
        user_id=47,
        active_org_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
