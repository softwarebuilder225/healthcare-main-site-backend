import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field
from typing import Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.smart_match import (
    MyPreScreening,
    PreScreeningTrialInfo,
)

# Set up logging
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


class GetPreScreeningDetailsForm(BaseModel):
    """Request parameters for getting prescreening details"""
    prescreening_id:    int = Field(..., description="unique identifier")
    user_id:            int = Field(..., description="User ID making the request")
    org_id:             int = Field(..., description="Organization ID")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 47,
                "org_id": 1,
                "prescreening_id": 1
            }
        }
    }


async def get_prescreening_details(form: GetPreScreeningDetailsForm, db: DBSession):
    """
    Get detailed information for a specific prescreening.
    """
    # Build query with eager loading of related trial info
    query = (
        select(MyPreScreening)
        .options(selectinload(MyPreScreening.trial_info))
        .where(
            MyPreScreening.org_id == form.org_id,
            MyPreScreening.id == form.prescreening_id
        )
    )

    # Execute query
    result = await db.execute(query)
    prescreening = result.scalar_one_or_none()

    if prescreening is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prescreening not found for trialidid: {form.prescreening_id}"
        )

    # Build response data
    prescreening_data = {
        "id": prescreening.id,
        "pre_screening_uq_id": prescreening.pre_screening_uq_id,
        "org_id": prescreening.org_id,
        "trial_id": prescreening.trial_id,
        "protocol_version_name": prescreening.protocol_version_name,
        "status": prescreening.status.value if prescreening.status else None,
    }

    # Add trial info if available
    if prescreening.trial_info:
        trial_info = prescreening.trial_info
        prescreening_data.update({
            "trial_title": trial_info.trial_title,
            "conditions": trial_info.conditions,
            "background_scientific": trial_info.background_scientific,
            "trial_rationale": trial_info.trial_rationale,
            "trial_constraints": trial_info.trial_constraints,
            "target_demographic": trial_info.target_demographic,
            "sponsors": trial_info.sponsors,
            "primary_indication": trial_info.primary_indication,
            "study_phase": trial_info.study_phase,
            "study_type": trial_info.study_type,
            "intervention_model": trial_info.intervention_model,
            "primary_purpose": trial_info.primary_purpose,
            "study_design": trial_info.study_design,
        })

    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Prescreening details retrieved successfully",
        data=prescreening_data
    )


async def handler(form: GetPreScreeningDetailsForm, db: DBSession):
    """
    Get detailed information for a specific prescreening.
    Returns all prescreening details including trial info and central contacts.
    """
    try:
        return await get_prescreening_details(form, db)
            
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving prescreening details: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving prescreening details"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error retrieving prescreening details: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred retrieving prescreening details"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetPreScreeningDetailsForm(
        user_id=47,
        org_id=881,
        prescreening_id=1
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
