import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.my_trials.prescreening.pre_screening import MyPreScreening, PreScreeningStatus


logger = logging.getLogger(__name__)


class RequestSmartmatchForm(BaseModel):
    """Request parameters for updating prescreening"""
    user_id:            int = Field(..., description="User ID making the request")
    org_id:             int = Field(..., description="Organization ID")
    prescreening_id:    str = Field(..., description="Trial ID to update")

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "prescreening_id": 123,
            }
        }
    }


async def request_smartmatch(form: RequestSmartmatchForm, db: DBSession):
    """
    Update prescreening status, notes, and/or tags.
    """

    # Get existing prescreening
    query = select(MyPreScreening).where(
        MyPreScreening.org_id == form.org_id,
        MyPreScreening.id == form.prescreening_id
    )
    
    result = await db.execute(query)
    prescreening = result.scalar_one_or_none()
    
    if prescreening is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prescreening not found for id: {form.prescreening_id}"
        )
    
    # TODO: implement the logic to request smart match. Probably initiate the ECS Fargate task here.

    try:
        await db.commit()
        await db.refresh(prescreening)
    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"Error committing prescreening update: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update prescreening"
        )
    
    # Build response
    response_data = {
        "id": prescreening.id,
        "pre_screening_uq_id": prescreening.pre_screening_uq_id,
        "trial_id": prescreening.trial_id,
        "protocol_version_name": prescreening.protocol_version_name,
        "status": prescreening.status.value if prescreening.status else None,
        "notes": prescreening.notes,
        "tags": prescreening.tags,
    }
    
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message=f"It's not implemented yet.",
        data=response_data
    )


async def handler(form: RequestSmartmatchForm, db: DBSession):
    """
    Update prescreening status, notes, and/or tags.
    At least one field must be provided for the update.
    """
    try:
        return await request_smartmatch(form, db)
            
    except SQLAlchemyError as dbe:
        logger.error(f"Database error requesting smartmatch: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while requesting smartmatch"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error requesting smartmatch: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred requesting smartmatch"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = RequestSmartmatchForm(
        user_id=47,
        org_id=881,
        prescreening_id=123,
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
