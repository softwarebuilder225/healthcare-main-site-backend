import logging
from sqlalchemy import delete, select, update
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site_data import SiteDataCtGovTrials

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DeleteSiteTrialForm(BaseModel):
    site_id: int = Field(..., description="ID of the site from which the trial will be removed")
    nct_id: str = Field(..., description="NCT ID of the trial to be removed")


class DeleteSiteTrialResponse(BaseModel):
    nct_id: str = Field(..., description="NCT ID of the processed trial")
    operation: str = Field(..., description="Operation performed: 'deleted' or 'hidden'")


async def handler(form: DeleteSiteTrialForm, db: DBSession) -> StandardResponse:
    """
    Delete or hide a trial from a site based on its source.
    
    Logic:
    - If from_user = True: Delete the record completely (user-added trial)
    - If from_user = False: Set is_visible = False (ctgov trial, just hide it)
    """
    try:
        # Check if the trial exists and get its from_user status
        check_stmt = select(
            SiteDataCtGovTrials.from_user,
            SiteDataCtGovTrials.is_visible
        ).where(
            SiteDataCtGovTrials.site_id == form.site_id,
            SiteDataCtGovTrials.trial_id == form.nct_id
        )
        
        check_result = await db.execute(check_stmt)
        trial_record = check_result.mappings().first()
        
        if not trial_record:
            logger.info(f"No trial record found for site ID: {form.site_id} and NCT ID: {form.nct_id}")
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Trial record not found",
                data=None
            )
        
        from_user = trial_record.from_user
        operation = ""
        
        if from_user:
            # User-added trial: Delete completely
            delete_stmt = delete(SiteDataCtGovTrials).where(
                SiteDataCtGovTrials.site_id == form.site_id,
                SiteDataCtGovTrials.trial_id == form.nct_id
            )
            result = await db.execute(delete_stmt)
            operation = "deleted"
            logger.info(f"User-added trial deleted for NCT ID: {form.nct_id}")
            
        else:
            # CTGov trial: Just hide it
            update_stmt = update(SiteDataCtGovTrials).where(
                SiteDataCtGovTrials.site_id == form.site_id,
                SiteDataCtGovTrials.trial_id == form.nct_id
            ).values(is_visible=False)
            
            result = await db.execute(update_stmt)
            operation = "hidden"
            logger.info(f"CTGov trial hidden for NCT ID: {form.nct_id}")
        
        await db.commit()

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Trial {operation} successfully",
            data=DeleteSiteTrialResponse(
                nct_id=form.nct_id, 
                operation=operation
            )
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

    # Test case: Delete/hide trial
    request = DeleteSiteTrialForm(
        site_id=5,
        nct_id="NCT00001177"
    )
    print("Test - Delete/Hide trial (will delete if from_user=True, hide if from_user=False):")
    result = test_handler(handler, request, stage='dev')
    print(result)
