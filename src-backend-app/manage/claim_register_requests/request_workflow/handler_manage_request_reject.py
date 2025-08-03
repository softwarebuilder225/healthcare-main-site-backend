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


class RequestType(str, Enum):
    CLAIM = "claim-site"
    REGISTER = "register-site"


class SiteOwnershipRejectForm(BaseModel):
    """Form for rejecting a site ownership request"""
    request_id: int                 = Field(..., description="ID of the site ownership request to reject")
    request_type: RequestType       = Field(..., description="Type of request: 'claim-site' or 'register-site'")
    rejection_reason: Optional[str] = Field(None, min_length=3, max_length=1000, description="Reason for rejecting the site ownership request")
    user_id: Optional[int]          = Field(None, description="ID of the user rejecting the request")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "request_id": 123,
                "request_type": "register-site",
                "rejection_reason": "Incomplete information provided. Please submit additional documentation.",
                "user_id": 1
            }
        }
    }


# Set up logging
logger = logging.getLogger(__name__)


async def handler(
    form: SiteOwnershipRejectForm,
    db: DBSession
) -> StandardResponse:
    """
    Reject a site ownership request (either claim or register).

    Args:
        form: SiteOwnershipRejectForm containing request_id, request_type, rejection_reason
        db: Database session
        
    Returns:
        StandardResponse with the rejection details
    """
    try:
        logger.debug(f"Rejecting {form.request_type} site ownership request ID: {form.request_id}")

        # Get the appropriate request model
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

        # Find and validate the site ownership request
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
                detail=f"{request_type_name} request is already {site_request.status.value} and cannot be rejected"
            )
        
        # Update the site ownership request status
        site_request.status = RequestSiteStatus.REJECTED.value
        site_request.updated_by = form.user_id
        site_request.updated_at = datetime.now(timezone.utc)
        
        await db.commit()
        
        # Get site name based on request type
        site_name = getattr(site_request, 'site_name', getattr(site_request, 'name', 'Unknown'))
        
        logger.info(f"{request_type_name} request {form.request_id} rejected successfully")

        # TODO: need to send email notification to the requester with the rejection_reason info
        # TODO: Also store Rejection / Approval Message in the database for future reference

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"{request_type_name} request rejected",
            data={
                "request_id": form.request_id,
                "request_type": form.request_type,
                "site_name": site_name,
                "rejection_reason": form.rejection_reason,
                "rejected_at": str(datetime.now(timezone.utc)),
                "rejected_by": form.user_id
            }
        )
        
    except HTTPException:
        await db.rollback()
        raise
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error rejecting {form.request_type} site ownership request {form.request_id}: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error occurred while rejecting {form.request_type} site ownership request"
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error rejecting {form.request_type} site ownership request {form.request_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An unexpected error occurred while rejecting {form.request_type} site ownership request"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    form = SiteOwnershipRejectForm(
        request_id=5,
        request_type='claim-site',
        rejection_reason="Incomplete documentation provided",
        user_id=1
    )
    
    result = test_handler(handler, form, stage='dev')
    print(result)