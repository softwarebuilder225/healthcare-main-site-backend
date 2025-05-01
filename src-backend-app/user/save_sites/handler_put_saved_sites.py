import logging
from pydantic import BaseModel, Field
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies                     import DBSession
from common.models.api_models                   import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.saved_sites  import UserSavedSite
from common.sqlalchemy_models.sites.site        import KitsaSite

# Set up logging
logger = logging.getLogger(__name__)

# Define request models
class SaveSiteForm(BaseModel):
    """Request model for saving a site"""
    user_id: int
    site_id: int
    

async def handler(save_data: SaveSiteForm, db: DBSession):
    """
    Toggle a site in user's saved sites list.
    If site is already saved, it will be removed.
    If site is not saved, it will be added.
    """
    try:
        user_id = save_data.user_id
        site_id = save_data.site_id
        
        # Check if site exists
        site_query = select(KitsaSite).where(KitsaSite.id == site_id)
        result = await db.execute(site_query)
        site = result.scalars().first()
        
        if not site:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Site with ID {site_id} not found"
            )
        
        # Check if the site is already saved by the user
        saved_site_query = select(UserSavedSite).where(
            UserSavedSite.user_id == user_id,
            UserSavedSite.site_id == site_id
        )
        result = await db.execute(saved_site_query)
        existing_saved_site = result.scalars().first()
        
        message = ""
        if existing_saved_site:
            # Site is already saved, so remove it
            await db.delete(existing_saved_site)
            message = "Site removed from saved list"
        else:
            # Site is not saved, so add it
            saved_site_data = {
                "user_id": user_id,
                "site_id": site_id,
            }
            saved_site_instance = UserSavedSite(**saved_site_data)
            saved_site = await db.merge(saved_site_instance)
            message = "Site saved successfully"
        
        # Commit the changes
        await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=message,
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error toggling saved site: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while processing your request"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error toggling saved site: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
            detail="An error occurred processing your request"
        )
    
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    save_site_data = SaveSiteForm(
        user_id=1,
        site_id=16,
 
    )
    result = test_handler(handler, save_site_data, stage='dev')
    print(result)