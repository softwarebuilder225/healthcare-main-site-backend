import logging
from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site_data import SiteDataCtGovTrials
from common.sqlalchemy_models.sites.site import KitsaSite
from common.sqlalchemy_models.ctgov_clone import IdInformation

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DeleteSiteTrialForm(BaseModel):
    site_id: int = Field(..., description="ID of the site from which the trial will be removed")
    nct_id: str = Field(..., description="NCT ID of the trial to be removed")


class DeleteSiteTrialResponse(BaseModel):
    nct_id: str = Field(..., description="NCT ID of the removed trial")


async def _validate_id_information(db: DBSession, nct_id: str) -> IdInformation:
    """Validate and retrieve ID information for the given NCT ID."""
    stmt = select(IdInformation.nct_id).where(IdInformation.nct_id == nct_id).distinct()
    result = await db.execute(stmt)
    
    id_info = result.scalar_one_or_none()
    if not id_info:
        logger.warning(f"No ID information found for NCT ID: {nct_id}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="ID Information not found"
        )
    logger.info(f"ID information validated for NCT ID: {nct_id}")
    return id_info


async def _validate_site_information(db: DBSession, site_id: int) -> KitsaSite:
    """Validate and retrieve site information for the given site ID."""
    stmt = select(KitsaSite.id).where(KitsaSite.id == site_id)
    result = await db.execute(stmt)
    
    site_info = result.scalar_one_or_none()
    if not site_info:
        logger.warning(f"No site information found for site ID: {site_id}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Site Information not found"
        )
    logger.info(f"Site information validated for site ID: {site_id}")
    return site_info


async def handler(form: DeleteSiteTrialForm, db: DBSession) -> StandardResponse:
    """Delete a trial from a site."""
    try:
        # Validate both ID information and site information
        await _validate_id_information(db, form.nct_id)
        await _validate_site_information(db, form.site_id)

        # Delete site trial record
        stmt = delete(SiteDataCtGovTrials).where(
            SiteDataCtGovTrials.site_id == form.site_id,
            SiteDataCtGovTrials.trial_id == form.nct_id
        )
        result = await db.execute(stmt)
        
        # Check if any rows were deleted
        if result.rowcount == 0:
            logger.info(f"No trial record found to delete for site ID: {form.site_id} and NCT ID: {form.nct_id}")
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Trial record not found",
                data=None
            )

        await db.execute(stmt)
        await db.commit()

        logger.info(f"Trial removed successfully for NCT ID: {form.nct_id}")
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Trial removed successfully",
            data=DeleteSiteTrialResponse(nct_id=form.nct_id).model_dump(mode='json')
        )

    except SQLAlchemyError as e:
        logger.error(f"Database error occurred: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred",
            data=None
        )
    except Exception as e:
        logger.error(f"Unexpected error occurred: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Unexpected error occurred",
            data=None
        )
if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = DeleteSiteTrialForm(
        site_id=7,
        nct_id="NCT06068491"
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
