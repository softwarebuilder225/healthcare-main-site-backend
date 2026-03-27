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


class SiteMemberInputData(BaseModel):
    """Per-member fields used for both single and bulk creation"""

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


class CreateSiteMemberForm(SiteMemberInputData):
    """
    Request model for creating site team member(s).

    Supports two modes:
    - **Single** (backward-compatible): populate the top-level member fields directly.
    - **Bulk**: provide a non-empty ``members`` list; top-level member fields are ignored.

    The required fields (``first_name``, ``last_name``, ``role``) are only enforced
    when using the single-member mode (i.e. when ``members`` is not supplied).
    """

    # Override required fields as optional so the model can be instantiated
    # even when only `members` is provided for bulk mode.
    first_name: Optional[str] = Field(None, min_length=1, max_length=100, description="First name (single-member mode)")
    last_name: Optional[str] = Field(None, min_length=1, max_length=100, description="Last name (single-member mode)")
    role: Optional[str] = Field(None, min_length=1, max_length=100, description="Role (single-member mode)")

    # Bulk mode: list of members to create in one request
    members: Optional[List[SiteMemberInputData]] = Field(
        None,
        description="List of members to create (bulk mode). When provided, top-level member fields are ignored."
    )

    # System fields - will be set by the route handler
    profile_id: Optional[str] = Field(None, description="Profile ID of the site")
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")
    active_org_id: Optional[int] = Field(None, description="Active organization ID - Added by system")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "summary": "Single member",
                    "value": {
                        "first_name": "John",
                        "last_name": "Smith",
                        "title": "Dr.",
                        "email": "john.smith@example.com",
                        "role": "Principal Investigator",
                        "credentials": ["MD", "PhD"],
                        "tags": ["oncology", "clinical trials"]
                    }
                },
                {
                    "summary": "Multiple members",
                    "value": {
                        "members": [
                            {
                                "first_name": "John",
                                "last_name": "Smith",
                                "role": "Principal Investigator",
                                "credentials": ["MD", "PhD"]
                            },
                            {
                                "first_name": "Jane",
                                "last_name": "Doe",
                                "role": "Clinical Coordinator",
                                "email": "jane.doe@example.com"
                            }
                        ]
                    }
                }
            ]
        }
    }


def _build_member_data(member: SiteTeamMember) -> dict:
    """Serialize a SiteTeamMember ORM object into a response dict."""
    return {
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
    }


def _orm_member_from_input(site_id: int, data: SiteMemberInputData) -> SiteTeamMember:
    """Build a SiteTeamMember ORM object from a SiteMemberInputData instance."""
    return SiteTeamMember(
        site_id=site_id,
        first_name=data.first_name,
        last_name=data.last_name,
        middle_name=data.middle_name,
        title=data.title,
        email=data.email,
        phone=data.phone,
        mobile_phone=data.mobile_phone,
        department=data.department,
        role=data.role,
        job_title=data.job_title,
        is_active=data.is_active,
        credentials=data.credentials or [],
        qualifications=data.qualifications or {},
        social_profiles=data.social_profiles or {},
        cv_url=data.cv_url,
        cv_filename=data.cv_filename,
        cv_info=data.cv_info or [],
        tags=data.tags or [],
        notes=data.notes,
        external_references=data.external_references or {},
    )


async def handler(request: CreateSiteMemberForm, db: DBSession):
    """
    Create one or more site team members.

    - **Single mode** (backward-compatible): top-level member fields are used.
    - **Bulk mode**: when ``request.members`` is a non-empty list, each entry in
      that list is created atomically; top-level member fields are ignored.

    Organization admins/superadmins can create members for sites their org has
    access to. Kitsa admins/superadmins can create members for any site.
    """
    try:
        user_id = request.user_id
        active_org_id = request.active_org_id
        bulk_mode = bool(request.members)

        # ------------------------------------------------------------------
        # Validate request fields for single-member mode
        # ------------------------------------------------------------------
        if not bulk_mode:
            missing = [f for f in ("first_name", "last_name", "role") if not getattr(request, f)]
            if missing:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Missing required field(s) for single-member creation: {', '.join(missing)}",
                    data=None
                )

        # ------------------------------------------------------------------
        # 1. Verify site exists
        # ------------------------------------------------------------------
        site_query = select(KitsaSite).where(KitsaSite.profile_id == request.profile_id)
        site_result = await db.execute(site_query)
        site = site_result.scalars().first()

        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site not found with profile_id: {request.profile_id}",
                data=None
            )

        # ------------------------------------------------------------------
        # 2. Permission checks
        # ------------------------------------------------------------------
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(user_id, db)

        if not is_kitsa_admin_superadmin:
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
                    message="Organization does not have access to this site",
                    data=None
                )

            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
            if not has_permission:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="You don't have permission to create site team members. Organization admin or superadmin role required.",
                    data=None
                )

        # ------------------------------------------------------------------
        # 3. Create member(s)
        # ------------------------------------------------------------------
        if bulk_mode:
            new_members = [_orm_member_from_input(site.id, m) for m in request.members]
            for m in new_members:
                db.add(m)
            await db.commit()
            for m in new_members:
                await db.refresh(m)

            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=f"{len(new_members)} site team member(s) created successfully",
                data={"members": [_build_member_data(m) for m in new_members]}
            )

        else:
            new_member = _orm_member_from_input(site.id, request)
            db.add(new_member)
            await db.commit()
            await db.refresh(new_member)

            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Site team member created successfully",
                data=_build_member_data(new_member)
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

    # --- Single-member mode ---
    single_request = CreateSiteMemberForm(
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
    result = test_handler(handler, single_request, stage='dev')
    print("Single:", result)

    # --- Bulk mode ---
    bulk_request = CreateSiteMemberForm(
        profile_id="clinical-resear-philadelph-pennsylvania-f7b195",
        members=[
            SiteMemberInputData(
                first_name="Alice",
                last_name="Johnson",
                role="Sub-Investigator",
                credentials=["MD"],
            ),
            SiteMemberInputData(
                first_name="Bob",
                last_name="Williams",
                role="Study Coordinator",
                email="bob.williams@example.com",
            ),
        ],
        user_id=47,
        active_org_id=1
    )
    result = test_handler(handler, bulk_request, stage='dev')
    print("Bulk:", result)
