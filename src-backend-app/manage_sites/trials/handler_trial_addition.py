import logging
from fastapi import HTTPException, status
from sqlalchemy import select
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


class AddSiteTrialForm(BaseModel):
    site_id: int = Field(..., description="ID of the site to which the trial will be added")
    nct_id: str = Field(..., description="NCT ID of the trial to be added")


class AddSiteTrialResponse(BaseModel):
    nct_id: str = Field(..., description="NCT ID of the added trial")


async def _validate_id_information(db: DBSession, nct_id: str) -> IdInformation:
    """Validate and retrieve ID information for the given NCT ID."""
    stmt = select(IdInformation.nct_id).where(IdInformation.nct_id == nct_id).distinct()
    result = await db.execute(stmt)
    
    id_info = result.scalar_one_or_none()
    if not id_info:
        logger.warning(f"No ID information found for NCT ID: {nct_id}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="ID Information not found",
            data=None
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
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Site Information not found",
            data=None
        )
    logger.info(f"Site information validated for site ID: {site_id}")
    return site_info


async def handler(form: AddSiteTrialForm, db: DBSession) -> StandardResponse:
    """Add a trial to a site."""
    try:
        # Validate both ID information and site information
        response = await _validate_id_information(db, form.nct_id)
        if type(response) is StandardResponse:
            return response
        response = await _validate_site_information(db, form.site_id)
        if type(response) is StandardResponse:
            return response
        
        # Insert new site trial record
        stmt = insert(SiteDataCtGovTrials).values(
            site_id=form.site_id,
            trial_id=form.nct_id,
            from_user=True
        ).on_conflict_do_nothing(constraint='uq_site_data_ctgov_trials')
        result = await db.execute(stmt)
        await db.commit()
        
        if result.rowcount == 0:
            logger.info(f"Trial already exists for site ID: {form.site_id} and NCT ID: {form.nct_id}")
            return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Trial already exists",
            data=AddSiteTrialResponse(nct_id=form.nct_id).model_dump(mode='json')
            )
        logger.info(f"Trial added successfully for NCT ID: {form.nct_id}")
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Trial added successfully",
            data=AddSiteTrialResponse(nct_id=form.nct_id).model_dump(mode='json')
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

    request = AddSiteTrialForm(
        site_id=5,
        nct_id="NCT00001177"
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
