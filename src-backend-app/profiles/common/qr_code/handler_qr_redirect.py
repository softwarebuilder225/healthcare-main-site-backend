"""
Handler for redirecting QR code URLs to profile pages
"""
import logging
from pydantic import BaseModel, Field
from fastapi import HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from common.db.dependencies import DBSession
from common.sqlalchemy_models.user.org import Organization
from common.sqlalchemy_models.user.user import User
from common.sqlalchemy_models.sites.site import KitsaSite
from common.utils.config_settings import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class QRRedirectRequest(BaseModel):
    """Request model for QR code redirect"""
    profile_type: str = Field(..., description="Profile type: 'org', 'site', or 'user'")
    unique_id: str = Field(..., description="The org_uq_id, kitsa_id, or user_uq_id")


async def handler(request: QRRedirectRequest, db: DBSession) -> RedirectResponse:
    """
    Redirect QR code URL to appropriate profile page
    
    Args:
        request: QRRedirectRequest with profile_type and unique_id
        db: Database session
        
    Returns:
        RedirectResponse to the profile page
    """
    try:
        if request.profile_type == "org":
            # Look up organization by org_uq_id
            query = select(Organization).where(Organization.org_uq_id == request.unique_id)
            result = await db.execute(query)
            entity = result.scalars().first()
            
            if not entity:
                logger.warning(f"Organization not found for org_uq_id: {request.unique_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Organization not found"
                )
            
            redirect_url = f"{settings.FRONTEND_URL}/o/{entity.profile_id}"
            logger.info(f"Redirecting org QR code {request.unique_id} to {redirect_url}")
            
        elif request.profile_type == "site":
            # Look up site by kitsa_id
            query = select(KitsaSite).where(KitsaSite.kitsa_id == request.unique_id)
            result = await db.execute(query)
            entity = result.scalars().first()
            
            if not entity:
                logger.warning(f"Site not found for kitsa_id: {request.unique_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Site not found"
                )
            
            redirect_url = f"{settings.FRONTEND_URL}/s/{entity.profile_id}"
            logger.info(f"Redirecting site QR code {request.unique_id} to {redirect_url}")

        elif request.profile_type == "user":
            # Look up user by user_uq_id
            query = select(User).where(User.user_uq_id == request.unique_id)
            result = await db.execute(query)
            entity = result.scalars().first()

            if not entity:
                logger.warning(f"User not found for user_uq_id: {request.unique_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="User not found"
                )

            redirect_url = f"{settings.FRONTEND_URL}/u/{entity.profile_id}"
            logger.info(f"Redirecting user QR code {request.unique_id} to {redirect_url}")

        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid profile type: {request.profile_type}"
            )
        
        # Return redirect response with 301 (permanent redirect)
        return RedirectResponse(
            url=redirect_url,
            status_code=status.HTTP_301_MOVED_PERMANENTLY
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error redirecting QR code: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error processing QR code redirect"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = QRRedirectRequest(
        profile_type="org",
        unique_id="ko-9f4b7f06"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
