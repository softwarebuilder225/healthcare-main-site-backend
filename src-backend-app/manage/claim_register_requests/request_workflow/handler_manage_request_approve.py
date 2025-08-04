import logging
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timezone
from pydantic import BaseModel, Field
from enum import Enum

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.manage.claim_register_site import RegisterSiteRequest, ClaimSiteRequest, RequestSiteStatus
from common.sqlalchemy_models.user.user import User
from common.sqlalchemy_models.user.org import Organization
from common.sqlalchemy_models.sites.site import KitsaSite, OrganizationSiteAssociation


class RequestType(str, Enum):
    CLAIM = "claim-site"
    REGISTER = "register-site"


class SiteOwnershipApproveForm(BaseModel):
    """Form for approving a site ownership request"""
    request_id: Optional[int] = Field(..., description="ID of the site ownership request to approve")
    request_type: Optional[RequestType] = Field(..., description="Type of request: 'claim-site' or 'register-site'")
    site_id: int = Field(..., description="ID of the site")
    org_id: int = Field(..., description="ID of the organization to associate with the site")
    user_id: Optional[int] = Field(None, description="ID of the user approving the request")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "request_id": 123,
                "request_type": "register-site",
                "site_id": 456,
                "org_id": 789,
                "user_id": 1
            }
        }
    }


# Set up logging
logger = logging.getLogger(__name__)


async def handler(
    form: SiteOwnershipApproveForm,
    db: DBSession
) -> StandardResponse:
    """
    Approve a site ownership request (either claim or register) using an existing organization.

    Args:
        form: SiteOwnershipApproveForm containing request_id, request_type, site_id, and org_id
        db: Database session

    Returns:
        StandardResponse with the approval details
    """
    try:
        logger.debug(f"Approving {form.request_type} site ownership request ID: {form.request_id} with organization ID: {form.org_id}")
        
        # 1. Find and validate the site
        site_stmt = select(KitsaSite).where(KitsaSite.id == form.site_id)
        result = await db.execute(site_stmt)
        kitsa_site = result.scalar_one_or_none()
        
        if not kitsa_site:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Site with ID {form.site_id} not found"
            )
        
        # 2. Get the appropriate request model and validate the request
        if form.request_type == RequestType.REGISTER:
            request_model = RegisterSiteRequest
            request_type_name = "Site registration"
        elif form.request_type == RequestType.CLAIM:
            request_model = ClaimSiteRequest
            request_type_name = "Site claim"
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid request type. Must be 'claim-site' or 'register-site'."
            )
        
        request_stmt = select(request_model).where(request_model.id == form.request_id)
        result = await db.execute(request_stmt)
        site_request = result.scalar_one_or_none()
        
        if not site_request:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"{request_type_name} request with ID {form.request_id} not found"
            )
        
        if site_request.status != RequestSiteStatus.NEW_REQUEST and site_request.status != RequestSiteStatus.IN_REVIEW:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{request_type_name} request is already {site_request.status.value} and cannot be approved"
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

        # 5. Update the site ownership request status
        site_request.status = RequestSiteStatus.APPROVED.value
        site_request.updated_by = form.user_id
        site_request.updated_at = datetime.now(timezone.utc)

        # Commit all changes
        await db.commit()
        
        # Get site name based on request type
        site_name = getattr(site_request, 'site_name', getattr(site_request, 'name', 'Unknown'))
        
        logger.info(
            f"{request_type_name} request {form.request_id} approved successfully. Created site with Kitsa ID: {kitsa_site.kitsa_id},"
            f" associated with organization {form.org_id}"
        )

        # TODO: Need to send email notification to the requester about approval
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"{request_type_name} request approved and site created successfully",
            data={
                "request_id": form.request_id,
                "request_type": form.request_type,
                "kitsa_id": kitsa_site.kitsa_id,
                "site_id": kitsa_site.id,
                "site_name": site_name,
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
        logger.error(f"Database error approving {form.request_type} site ownership request {form.request_id}: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error occurred while approving {form.request_type} site ownership request"
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error approving {form.request_type} site ownership request {form.request_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An unexpected error occurred while approving {form.request_type} site ownership request"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    form = SiteOwnershipApproveForm(
        request_id=6,
        request_type='claim-site',
        site_id=4,
        org_id=1,
        user_id=1
    )
    
    result = test_handler(handler, form, stage='dev')
    print(result)
