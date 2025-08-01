import logging
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timezone
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.manage.claim_register_site import RegisterSiteRequest, RequestSiteStatus
from common.sqlalchemy_models.user.user import User
from common.sqlalchemy_models.user.org import Organization
from common.sqlalchemy_models.sites.site import KitsaSite, OrganizationSiteAssociation


class SiteRegistrationApproveForm(BaseModel):
    """Form for approving a site"""
    request_id: int = Field(..., description="ID of the site registration request to approve")
    site_id: int = Field(..., description="ID of the site")
    org_id: int = Field(..., description="ID of the organization to associate with the site")
    user_id: Optional[int] = Field(None, description="ID of the user approving the request")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "site_": 123,
                "org_id": 123,
                "user_id": 1
            }
        }
    }


class SiteRegistrationRejectForm(BaseModel):
    request_id: int = Field(..., description="ID of the site registration request to reject")
    rejection_reason: str = Field(..., description="Reason for rejecting the site registration request")
    internal_notes: Optional[str] = Field(None, description="Internal notes for the rejection")
    user_id: Optional[int] = Field(None, description="ID of the user rejecting the request")

    model_config = {
        "json_schema_extra": {
            "example": {
                "request_id": 123,
                "rejection_reason": "Incomplete information",
                "internal_notes": "Needs more details about the site",
                "user_id": 1
            }
        }
    }


# Set up logging
logger = logging.getLogger(__name__)


async def approve_handler(
    form: SiteRegistrationApproveForm,
    db: DBSession = None, 
) -> StandardResponse:
    """
    Approve a site registration request using an existing organization.
    
    Args:
        form: SiteRegistrationApproveForm containing request_id and org_id
        db: Database session

    Returns:
        StandardResponse with the approval details
    """
    try:
        logger.debug(f"Approving site registration request ID: {form.site_id} with organization ID: {form.org_id}")
        
        # 1. Find and validate the site
        site_stmt = select(KitsaSite).where(KitsaSite.id == form.site_id)
        result = await db.execute(site_stmt)
        kitsa_site = result.scalar_one_or_none()
        
        if not kitsa_site:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Site with ID {form.site_id} not found"
            )
        
        # 2. Validate that the site is not already approved
        request_stmt = select(RegisterSiteRequest).where(RegisterSiteRequest.id == form.request_id)
        result = await db.execute(request_stmt)
        site_request = result.scalar_one_or_none()
        
        if not site_request:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Site registration request with ID {form.request_id} not found"
            )
        
        if site_request.status != RequestSiteStatus.NEW_REQUEST and site_request.status != RequestSiteStatus.IN_REVIEW:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Site registration request is already {site_request.status.value} and cannot be approved"
            )

        # 3. Validate that the organization exists
        org_stmt = select(Organization).where(Organization.id == form.org_id)
        org_result = await db.execute(org_stmt)
        organization = org_result.scalar_one_or_none()
        
        if not organization:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with ID {form.org_id} not found"
            )

        # 4. Create Organization-Site Association
        logger.debug(f"Creating organization-site association: org_id={form.org_id}, site_id={kitsa_site.id}")
        
        org_site_association = OrganizationSiteAssociation(
            org_id=form.org_id,
            site_id=kitsa_site.id,
            created_by=form.user_id,
            updated_by=form.user_id
        )
        db.add(org_site_association)

        # 11. Update the site registration request status
        site_request.status = RequestSiteStatus.APPROVED.value
        site_request.updated_by = form.user_id
        site_request.updated_at = datetime.now(timezone.utc)

        # Commit all changes
        await db.commit()
        
        logger.info(
            f"Site registration request {form.request_id} approved successfully. Created site with Kitsa ID: {kitsa_site.kitsa_id},"
            f" associated with organization {form.org_id}"
        )

        # TODO: Need to send email notification to the requester about approval
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site registration request approved and site created successfully",
            data={
                "request_id": form.request_id,
                "kitsa_id": kitsa_site.kitsa_id,
                "site_id": kitsa_site.id,
                "site_name": site_request.site_name,
                "org_id": form.org_id,
                "approved_at": str(datetime.now(timezone.utc)),
                "approved_by": form.user_id
            }
        )
        
    except HTTPException:
        await db.rollback()
        raise
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error approving site registration request {form.request_id}: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while approving site registration request"
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error approving site registration request {form.request_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while approving site registration request"
        )


async def reject_handler(
    form: SiteRegistrationRejectForm,
    db: DBSession
) -> StandardResponse:
    """
    Reject a site registration request.
    
    Args:
        form: SiteRegistrationRejectForm containing request_id, rejection_reason, and internal_notes
        db: Database session
        
    Returns:
        StandardResponse with the rejection details
    """
    try:
        logger.debug(f"Rejecting site registration request ID: {form.request_id}")
        
        # Find and validate the site registration request
        request_stmt = select(RegisterSiteRequest).where(RegisterSiteRequest.id == form.request_id)
        result = await db.execute(request_stmt)
        site_request = result.scalar_one_or_none()
        
        if not site_request:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Site registration request with ID {form.request_id} not found"
            )
        
        if site_request.status != RequestSiteStatus.NEW_REQUEST and site_request.status != RequestSiteStatus.IN_REVIEW:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Site registration request is already {site_request.status.value} and cannot be rejected"
            )
        
        # Update the site registration request status
        site_request.status = RequestSiteStatus.REJECTED.value
        site_request.notes = form.internal_notes
        site_request.updated_by = form.user_id
        site_request.updated_at = datetime.now(timezone.utc)
        
        await db.commit()
        
        logger.info(f"Site registration request {form.request_id} rejected successfully")

        # TODO: need to send email notification to the requester with the rejection_reason info

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site registration request rejected",
            data={
                "request_id": form.request_id,
                "site_name": site_request.site_name,
                "rejection_reason": form.rejection_reason,
                "internal_notes": form.internal_notes,
                "rejected_at": str(datetime.now(timezone.utc)),
                "rejected_by": form.user_id
            }
        )
        
    except HTTPException:
        await db.rollback()
        raise
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error rejecting site registration request {form.request_id}: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while rejecting site registration request"
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error rejecting site registration request {form.request_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while rejecting site registration request"
        )
