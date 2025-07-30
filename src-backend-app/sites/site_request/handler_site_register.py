import logging
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.manage.claim_register_site import RegisterSiteRequest, RequestSiteStatus

from .forms import CreateSiteRegistrationForm


# Set up logging
logger = logging.getLogger(__name__)


async def handler(
    form: CreateSiteRegistrationForm, 
    db: DBSession, 
    user_id: Optional[int] = None
) -> StandardResponse:
    """
    Create a new site registration request.
    
    Args:
        form: The site registration form data
        db: Database session
        user_id: ID of the user creating the request
        
    Returns:
        StandardResponse with the created request details
    """
    try:
        logger.debug(f"Creating site registration request for site: {form.site_name}")
        
        # Check if a similar site registration already exists
        existing_request_stmt = select(RegisterSiteRequest).where(
            RegisterSiteRequest.site_name == form.site_name,
            RegisterSiteRequest.site_address == form.site_address,
            RegisterSiteRequest.site_city == form.site_city,
            RegisterSiteRequest.site_state == form.site_state,
            RegisterSiteRequest.contact_email == form.contact_email,
            RegisterSiteRequest.status.in_([RequestSiteStatus.NEW_REQUEST, RequestSiteStatus.IN_REVIEW])
        )
        
        existing_request = await db.execute(existing_request_stmt)
        existing_request = existing_request.scalar_one_or_none()
        
        if existing_request:
            logger.warning(f"Duplicate site registration request attempted for {form.site_name} at {form.site_address}")
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A similar site registration request already exists and is pending review"
            )
        
        # Create the new site registration request
        site_request = RegisterSiteRequest(
            site_name=form.site_name,
            site_address=form.site_address,
            site_address2=form.site_address2,
            site_city=form.site_city,
            site_state=form.site_state,
            site_zip_code=form.site_zip_code,
            site_country=form.site_country,
            site_latitude=form.site_latitude,
            site_longitude=form.site_longitude,
            contact_name=form.contact_name,
            contact_email=form.contact_email,
            contact_phone=form.contact_phone,
            role=form.role,
            comment=form.comment,
            status=RequestSiteStatus.NEW_REQUEST,
            tags=[],  # Default empty tags
            notes=None,  # Will be filled by admin during review
            created_by=user_id,
            updated_by=user_id
        )
        
        # Add to session and commit
        db.add(site_request)
        await db.commit()
        await db.refresh(site_request)
        
        logger.info(f"Site registration request created successfully: ID {site_request.id} for {form.site_name}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site registration request submitted successfully",
            data={
                "id": site_request.id,
                "site_name": site_request.site_name,
                "site_address": site_request.site_address,
                "site_city": site_request.site_city,
                "site_state": site_request.site_state,
                "site_country": site_request.site_country,
                "contact_name": site_request.contact_name,
                "contact_email": site_request.contact_email,
                "status": site_request.status.value,
                "created_at": str(site_request.created_at) if hasattr(site_request, 'created_at') else None,
                "reference_number": f"SR-{site_request.id:06d}"  # Generate a human-readable reference number
            }
        )
        
    except HTTPException:
        await db.rollback()
        raise
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error creating site registration request: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while creating site registration request"
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error creating site registration request: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while creating site registration request"
        )
