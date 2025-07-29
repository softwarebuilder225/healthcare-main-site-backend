import logging
import uuid
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timezone

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.manage.claim_register_site import RegisterSiteRequest, RequestSiteStatus
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMaster, CurationStatus, CurationVerificationStatus,
    SiteCurationName, SiteCurationLocation, SiteCurationCoordinates, SiteCurationVisibility
)
from common.sqlalchemy_models.user.user import User
from common.sqlalchemy_models.user.org import Organization
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation, OrganizationSiteAssociation


# Set up logging
logger = logging.getLogger(__name__)


def generate_profile_id(site_name: str, city: str) -> str:
    """Generate a SEO-friendly profile ID from site name and city"""
    # Clean and format the strings
    clean_name = ''.join(char.lower() for char in site_name if char.isalnum() or char.isspace())
    clean_city = ''.join(char.lower() for char in city if char.isalnum() or char.isspace())
    
    # Replace spaces with hyphens and create profile ID
    profile_parts = []
    if clean_name.strip():
        profile_parts.append('-'.join(clean_name.strip().split()))
    if clean_city.strip():
        profile_parts.append('-'.join(clean_city.strip().split()))
    
    profile_id = '-'.join(profile_parts)
    
    # Add timestamp suffix to ensure uniqueness
    unique_part = uuid.uuid4().hex[:6]
    return f"{profile_id}-{unique_part}"


async def approve_handler(
    request_id: int,
    org_id: int,
    db: DBSession = None, 
    user_id: Optional[int] = None
) -> StandardResponse:
    """
    Approve a site registration request using an existing organization.
    
    Args:
        request_id: ID of the site registration request to approve
        org_id: ID of the existing organization to associate with the site
        db: Database session
        user_id: ID of the user approving the request
        
    Returns:
        StandardResponse with the approval details
    """
    try:
        logger.debug(f"Approving site registration request ID: {request_id} with organization ID: {org_id}")
        
        # 1. Find and validate the site registration request
        request_stmt = select(RegisterSiteRequest).where(RegisterSiteRequest.id == request_id)
        result = await db.execute(request_stmt)
        site_request = result.scalar_one_or_none()
        
        if not site_request:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Site registration request with ID {request_id} not found"
            )
        
        if site_request.status != RequestSiteStatus.NEW_REQUEST and site_request.status != RequestSiteStatus.IN_REVIEW:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Site registration request is already {site_request.status.value} and cannot be approved"
            )
        
        # 2. Validate that the organization exists
        org_stmt = select(Organization).where(Organization.id == org_id)
        org_result = await db.execute(org_stmt)
        organization = org_result.scalar_one_or_none()
        
        if not organization:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with ID {org_id} not found"
            )
        
        # 3. Create entries in sites.sites
        profile_id = generate_profile_id(site_request.site_name, site_request.site_city)

        kitsa_site = KitsaSite(
            kitsa_id=KitsaSite.generate_kitsa_id(),
            phone=site_request.contact_phone,
            email=site_request.contact_email,
            profile_id=profile_id,
            created_by=user_id,
            updated_by=user_id
        )
        db.add(kitsa_site)
        await db.flush()

        # 4. Create Site Curation Master entry
        logger.debug("Creating site curation master entry")
        
        site_curation_master = SiteCurationMaster(
            kitsa_id=kitsa_site.kitsa_id,
            ctgov_name=site_request.site_name,
            ctgov_city=site_request.site_city,
            ctgov_state=site_request.site_state,
            ctgov_zip=site_request.site_zip_code,
            ctgov_country=site_request.site_country,
            ctgov_latitude=site_request.site_latitude,
            ctgov_longitude=site_request.site_longitude,
            action_type=CurationStatus.CREATED,
            profile_id=profile_id
        )
        db.add(site_curation_master)
        await db.flush()
        
        # 5. Create Site Curation Name entry
        site_name_entry = SiteCurationName(
            kitsa_id=kitsa_site.kitsa_id,
            name=site_request.site_name,
            is_current=True,
            change_reason="Initial site creation from registration request",
            status=CurationVerificationStatus.APPROVED
        )
        db.add(site_name_entry)
        
        # 6. Create Site Curation Location entry
        site_location_entry = SiteCurationLocation(
            kitsa_id=kitsa_site.kitsa_id,
            address=site_request.site_address,
            address2=site_request.site_address2,
            city=site_request.site_city,
            state=site_request.site_state,
            zip=site_request.site_zip_code,
            country=site_request.site_country,
            is_current=True,
            change_reason="Initial site creation from registration request",
            status=CurationVerificationStatus.APPROVED
        )
        db.add(site_location_entry)
        
        # 7. Create Site Curation Coordinates entry (if coordinates provided)
        if site_request.site_latitude and site_request.site_longitude:
            site_coordinates_entry = SiteCurationCoordinates(
                kitsa_id=kitsa_site.kitsa_id,
                latitude=site_request.site_latitude,
                longitude=site_request.site_longitude,
                coordinate_source="registration_request",
                is_current=True,
                change_reason="Initial coordinates from registration request",
                status=CurationVerificationStatus.APPROVED
            )
            db.add(site_coordinates_entry)
        
        # 8. Create Site Curation Visibility entry
        site_visibility_entry = SiteCurationVisibility(
            kitsa_id=kitsa_site.kitsa_id,
            is_visible=True,
            is_current=True,
            change_reason="Initial visibility setting from registration approval",
            status=CurationVerificationStatus.APPROVED
        )
        db.add(site_visibility_entry)
        
        # 9. Create Organization-Site Association
        logger.debug(f"Creating organization-site association: org_id={org_id}, site_id={kitsa_site.id}")
        
        org_site_association = OrganizationSiteAssociation(
            org_id=org_id,
            site_id=kitsa_site.id,
            created_by=user_id,
            updated_by=user_id
        )
        db.add(org_site_association)

        # 10. Create location entry (if you have Location model)
        site_location = KitsaSiteNameLocation(
                site_id=kitsa_site.id,
                name=site_request.site_name,
                city=site_request.site_city,
                state=site_request.site_state,
                zip=site_request.site_zip_code,
                country=site_request.site_country,
                latitude=site_request.site_latitude,
                longitude=site_request.site_longitude,
                address=site_request.site_address,
                address2=site_request.site_address2,
                created_by=user_id,
                updated_by=user_id
            )
        db.add(site_location)
        
        # 11. Update the site registration request status
        site_request.status = RequestSiteStatus.APPROVED.value
        site_request.updated_by = user_id
        site_request.updated_at = datetime.now(timezone.utc)
        
        # Commit all changes
        await db.commit()
        
        logger.info(
            f"Site registration request {request_id} approved successfully. Created site with Kitsa ID: {kitsa_site.kitsa_id},"
            f" associated with organization {org_id}"
        )

        # TODO: Need to send email notification to the requester about approval
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site registration request approved and site created successfully",
            data={
                "request_id": request_id,
                "kitsa_id": kitsa_site.kitsa_id,
                "profile_id": profile_id,
                "site_id": kitsa_site.id,
                "site_name": site_request.site_name,
                "org_id": org_id,
                "organization_name": organization.name,
                "approved_at": str(datetime.now(timezone.utc)),
                "approved_by": user_id,
                "site_url": f"/sites/{profile_id}",
            }
        )
        
    except HTTPException:
        await db.rollback()
        raise
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error approving site registration request {request_id}: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while approving site registration request"
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error approving site registration request {request_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while approving site registration request"
        )


async def reject_handler(
    request_id: int,
    rejection_reason: str,
    internal_notes: Optional[str],
    db: DBSession, 
    user_id: Optional[int] = None
) -> StandardResponse:
    """
    Reject a site registration request.
    
    Args:
        request_id: ID of the site registration request to reject
        rejection_reason: Reason for rejection
        internal_notes: Internal notes (optional)
        db: Database session
        user_id: ID of the user rejecting the request
        
    Returns:
        StandardResponse with the rejection details
    """
    try:
        logger.debug(f"Rejecting site registration request ID: {request_id}")
        
        # Find and validate the site registration request
        request_stmt = select(RegisterSiteRequest).where(RegisterSiteRequest.id == request_id)
        result = await db.execute(request_stmt)
        site_request = result.scalar_one_or_none()
        
        if not site_request:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Site registration request with ID {request_id} not found"
            )
        
        if site_request.status != RequestSiteStatus.NEW_REQUEST and site_request.status != RequestSiteStatus.IN_REVIEW:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Site registration request is already {site_request.status.value} and cannot be rejected"
            )
        
        # Update the site registration request status
        site_request.status = RequestSiteStatus.REJECTED.value
        site_request.notes = internal_notes
        site_request.updated_by = user_id
        site_request.updated_at = datetime.now(timezone.utc)
        
        await db.commit()
        
        logger.info(f"Site registration request {request_id} rejected successfully")

        # TODO: need to send email notification to the requester with the rejection_reason info
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site registration request rejected",
            data={
                "request_id": request_id,
                "site_name": site_request.site_name,
                "rejection_reason": rejection_reason,
                "internal_notes": internal_notes,
                "rejected_at": str(datetime.now(timezone.utc)),
                "rejected_by": user_id,
                "reference_number": f"SR-{request_id:06d}"
            }
        )
        
    except HTTPException:
        await db.rollback()
        raise
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error rejecting site registration request {request_id}: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while rejecting site registration request"
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error rejecting site registration request {request_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while rejecting site registration request"
        )
