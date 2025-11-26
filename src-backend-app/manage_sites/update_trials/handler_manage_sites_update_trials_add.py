import logging
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field
from typing import Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site_data import SiteDataCtGovTrials
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaCtGovSiteMapping
from common.sqlalchemy_models.ctgov_clone import IdInformation, Facilities

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AddSiteTrialForm(BaseModel):
    profile_id: str = Field(..., description="Profile ID of the site to which the trial will be added")
    nct_id: str = Field(..., description="NCT ID of the trial to be added")
    is_visible: Optional[bool] = Field(None, description="Visibility setting for the trial")
    recruitment_status: Optional[str] = Field(None, description="Custom recruitment status for the trial")


class AddSiteTrialResponse(BaseModel):
    nct_id: str = Field(..., description="NCT ID of the added/updated trial")
    is_visible: Optional[bool] = Field(None, description="Visibility setting for the trial")
    recruitment_status: Optional[str] = Field(None, description="Custom recruitment status for the trial")



async def _validate_site_information(db: DBSession, profile_id: str) -> KitsaSite:
    """Validate and retrieve site information for the given profile ID."""
    stmt = select(KitsaSite).where(KitsaSite.profile_id == profile_id)
    result = await db.execute(stmt)
    
    site_info = result.scalar_one_or_none()
    if not site_info:
        logger.warning(f"No site information found for profile_id: {profile_id}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Site Information not found",
            data=None
        )
    logger.info(f"Site information validated for profile_id: {profile_id}")
    return site_info


async def handler(form: AddSiteTrialForm, db: DBSession) -> StandardResponse:
    """
    Upsert a trial to a site with optional visibility and recruitment status settings.
    
    If the trial already exists for the site, it will update the existing record.
    If the trial doesn't exist, it will create a new record.
    
    The from_user flag is set based on whether the trial exists in ctgov mapping:
    - from_user = True: Trial is NOT in ctgov mapping for this site (user-added)
    - from_user = False: Trial IS in ctgov mapping for this site (from ctgov data)
    
    Args:
        form: Contains profile_id, nct_id, and optional is_visible and recruitment_status
        db: Database session
        
    Returns:
        StandardResponse with operation result and trial details
    """
    try:
        # Validate site information and get site
        site = await _validate_site_information(db, form.profile_id)
        if type(site) is StandardResponse:
            return site
        
        site_id = site.id
        
        # Check if this trial is already in ctgov mapping for this site
        # If it exists in ctgov, from_user should be False
        # If it doesn't exist in ctgov, from_user should be True (user-added)
        ctgov_check_query = select(KitsaCtGovSiteMapping.site_id).select_from(
            KitsaCtGovSiteMapping
        ).join(
            Facilities, KitsaCtGovSiteMapping.ctgov_facility_id == Facilities.id
        ).where(
            KitsaCtGovSiteMapping.site_id == site_id,
            Facilities.nct_id == form.nct_id
        )
        
        ctgov_result = await db.execute(ctgov_check_query)
        exists_in_ctgov = ctgov_result.scalar_one_or_none() is not None
        
        # Set from_user based on whether trial exists in ctgov mapping
        from_user_value = not exists_in_ctgov
        
        # Prepare values for upsert
        insert_values = {
            'site_id': site_id,
            'trial_id': form.nct_id,
            'from_user': from_user_value,
        }
        
        # Add optional fields if provided
        if form.is_visible is not None:
            insert_values['is_visible'] = form.is_visible
        if form.recruitment_status is not None:
            insert_values['recruitment_status'] = form.recruitment_status
        
        # Prepare update values (exclude primary key fields)
        update_values = {
            'from_user': from_user_value,
        }
        
        # Add optional fields to update if provided
        if form.is_visible is not None:
            update_values['is_visible'] = form.is_visible
        if form.recruitment_status is not None:
            update_values['recruitment_status'] = form.recruitment_status
        
        # Perform upsert using PostgreSQL ON CONFLICT
        stmt = insert(SiteDataCtGovTrials).values(**insert_values)
        stmt = stmt.on_conflict_do_update(
            constraint='uq_site_data_ctgov_trials',
            set_=update_values
        )
        
        result = await db.execute(stmt)
        await db.commit()
        
        # Determine if this was an insert or update
        # Note: PostgreSQL doesn't directly tell us, but we can infer from the context
        
        logger.info(f"Trial upserted successfully for profile ID: {form.profile_id}, NCT ID: {form.nct_id}, from_user: {from_user_value}, exists_in_ctgov: {exists_in_ctgov}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Trial upserted successfully",
            data=AddSiteTrialResponse(
                nct_id=form.nct_id,
                is_visible=form.is_visible,
                recruitment_status=form.recruitment_status
            ).model_dump(mode='json')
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
        profile_id='zydus-worldwide-sugarloaf-pennsylvania-a5f47e',
        nct_id="NCT04181684",
        is_visible=True,
        recruitment_status="NOT_YET_RECRUITING"
    )
    print("\nTest 2 - Upsert with visibility and recruitment status:")
    result = test_handler(handler, request, stage='dev')
    print(result)
