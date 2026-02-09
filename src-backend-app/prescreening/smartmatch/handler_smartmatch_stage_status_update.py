# handler_smartmatch_stage_update.py

import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import delete
from pydantic import BaseModel, Field
from typing import Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.ehr.patschema import MyVolunteers     # Don't delete this record even thought it's not used.
from common.sqlalchemy_models.my_trials.prescreening.smart_match import SmartMatch


logger = logging.getLogger(__name__)


class UpdateSmartMatchStageForm(BaseModel):
    """Request parameters for updating smart match stage"""
    trial_id:       int = Field(..., description="PreScreening ID")
    volunteer_id:   int = Field(..., description="Volunteer ID")

    status:     Optional[str] = Field(None, description="status (e.g., 'smart_match_failure', 'evaluation_in_progress', 'patient_qualified', 'patient_disqualified)")
    user_id:    Optional[int] = Field(None, description="User ID making the request")
    org_id:     Optional[int] = Field(None, description="Organization ID")

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 47,
                "org_id": 1,
                "trial_id": 1,
                "volunteer_id": 1,
                "status": "smart_match_failure",
            }
        }
    }


async def update_smartmatch_stage(form: UpdateSmartMatchStageForm, db: DBSession):
    """
    Update smart match stage for a volunteer.
    """

    # Get smart match record
    smart_match_query = select(SmartMatch).where(
        SmartMatch.org_id == form.org_id,
        SmartMatch.volunteer_id == form.volunteer_id,
        SmartMatch.trial_id == form.trial_id,
    )

    result = await db.execute(smart_match_query)
    smart_match: SmartMatch = result.scalar_one_or_none()

    if smart_match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Smart match record not found for volunteer {form.volunteer_id}"
        )

    smart_match.status = form.status
    # Commit changes
    try:
        await db.commit()
        await db.refresh(smart_match)
    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"Error committing smart match stage update: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update smart match stage"
        )

    # Build response
    response_data = {
        "org_id": smart_match.org_id,
        "volunteer_id": smart_match.volunteer_id,
        "prescreening_id": form.trial_id,
        "status": smart_match.status,
    }

    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Smart match stage updated successfully",
        data=response_data
    )


async def handler(form: UpdateSmartMatchStageForm, db: DBSession):
    """
    Update smart match stage for a volunteer.

    """
    try:
        return await update_smartmatch_stage(form, db)

    except SQLAlchemyError as dbe:
        logger.error(f"Database error updating smart match stage: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating smart match stage"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating smart match stage: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred updating smart match stage"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = UpdateSmartMatchStageForm(
        user_id=47,
        org_id=1,
        trial_id=1,
        volunteer_id=76426,
        status="smart_match_failure",
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
