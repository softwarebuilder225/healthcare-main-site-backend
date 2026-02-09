import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field
from typing import Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.my_trials.prescreening.pre_screening import (
    MyPreScreening,
    PreScreeningTrialInfo,
    PreScreeningStatus,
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
    is_admin:           Optional[bool] = Field(False, description="Flag to indicate if the user is a Kitsa admin")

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
    # Build query with explicit join to trial info
    query = (
        select(
            MyPreScreening.id,
            MyPreScreening.pre_screening_uq_id,
            MyPreScreening.org_id,
            MyPreScreening.trial_identifier,
            MyPreScreening.protocol_version_name,
            MyPreScreening.status,
            MyPreScreening.tags,
            MyPreScreening.notes,
            PreScreeningTrialInfo.trial_title,
            PreScreeningTrialInfo.conditions,
            PreScreeningTrialInfo.trial_info,
            PreScreeningTrialInfo.sponsors,
        )
        .outerjoin(
            PreScreeningTrialInfo,
            MyPreScreening.id == PreScreeningTrialInfo.trial_id
        )
        .where(
            MyPreScreening.id == form.prescreening_id
        )
    )

    if not form.is_admin:
        query = query.where(
            MyPreScreening.org_id == form.org_id,
            MyPreScreening.status != PreScreeningStatus.ARCHIVED.value
        )

    # Execute query
    result = await db.execute(query)
    row = result.first()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prescreening not found for prescreening_id: {form.prescreening_id}"
        )

    # Build response data
    prescreening_data = {
        "id": row.id,
        "pre_screening_uq_id": row.pre_screening_uq_id,
        "org_id": row.org_id,
        "trial_identifier": row.trial_identifier,
        "protocol_version_name": row.protocol_version_name,
        "status": row.status.value if row.status else None,
        "tags": row.tags,
        "notes": row.notes,
        "trial_title": row.trial_title,
        "conditions": row.conditions,
        "trial_info": row.trial_info,
        "sponsors": row.sponsors,
    }

    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Prescreening details retrieved successfully",
        data=prescreening_data
    )


async def handler(form: GetPreScreeningDetailsForm, db: DBSession):
    """
    Get detailed information for a specific prescreening.
    Returns all prescreening details including trial info.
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
