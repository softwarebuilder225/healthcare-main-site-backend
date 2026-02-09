import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field
from typing import Optional, List

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.my_trials.prescreening.ie import IESource, IESourceTrialInfo


logger = logging.getLogger(__name__)


class GetIESourceDetailsForm(BaseModel):
    """Request parameters for getting IESource details"""
    user_id: int = Field(..., description="User ID making the request")
    trial_id: int = Field(..., description="PK")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "trial_id": 456,
            }
        }
    }


class BasicCriterionResponse(BaseModel):
    """Basic criterion response structure"""
    criteria_id: int
    criteria_type: str
    criteria_text: Optional[str]


async def get_ie_source_details(form: GetIESourceDetailsForm, db: DBSession):
    """
    Get complete IESource (Inclusion/Exclusion criteria source) details.
    """
    
    # Query IESource with left join to IESourceTrialInfo
    query = (
        select(IESource, IESourceTrialInfo)
        .outerjoin(IESourceTrialInfo, IESource.id == IESourceTrialInfo.ie_source_id)
        .where(IESource.id == form.trial_id)
    )
    
    result = await db.execute(query)
    row = result.first()
    
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"IESource not found for trial {form.trial_id}"
        )
    
    ie_source, trial_info = row
    
    # Build basic criteria from IESource
    basic_criteria = [
        {
            "criteria_id": 1,
            "criteria_type": "minimum_age",
            "criteria_text": ie_source.minimum_age
        },
        {
            "criteria_id": 2,
            "criteria_type": "maximum_age",
            "criteria_text": ie_source.maximum_age
        },
        {
            "criteria_id": 3,
            "criteria_type": "gender",
            "criteria_text": ie_source.gender
        }
    ]
    
    # Build trial info from the joined IESourceTrialInfo
    trial_info_data = None
    if trial_info:
        trial_info_data = {
            "trial_display_name": trial_info.trial_display_name,
            "trial_title": trial_info.trial_title,
            "conditions": trial_info.conditions or [],
            "trial_info": trial_info.trial_info,
            "sponsors": trial_info.sponsors or [],
        }
    
    # Build response
    response_data = {
        "id": ie_source.id,
        "trial_id": ie_source.trial_id,
        "version_id": ie_source.version_id,
        "version_name": ie_source.version_name or "",
        "eligibility_criteria": ie_source.criteria or "",
        "basic_criteria": basic_criteria,
        "trial_info": trial_info_data,
        "tags": ie_source.tags or [],
        "notes": ie_source.notes,
        "source": ie_source.source,
        "split_yn": ie_source.split_yn,
        "query_mapped_yn": ie_source.query_mapped_yn,
        "query_registered_yn": ie_source.query_registered_yn,
        "query_dnf_yn": ie_source.query_dnf_yn,
        "criteria_final_yn": ie_source.criteria_final_yn,
        "interim_yn": ie_source.interim_yn,
        "status": ie_source.status or {},
        # Additional demographic fields
        "gender": ie_source.gender,
        "minimum_age": ie_source.minimum_age,
        "maximum_age": ie_source.maximum_age,
        "healthy_volunteers": ie_source.healthy_volunteers,
        "population": ie_source.population,
        "gender_description": ie_source.gender_description,
        "gender_based": ie_source.gender_based,
        "adult": ie_source.adult,
        "child": ie_source.child,
        "older_adult": ie_source.older_adult,
    }
    
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message=f"IESource details retrieved successfully for trial {form.trial_id}",
        data=response_data
    )


async def handler(form: GetIESourceDetailsForm, db: DBSession):
    """
    Get complete IESource details by PK.
    Returns all information about the inclusion/exclusion criteria source.
    """
    try:
        return await get_ie_source_details(form, db)
            
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving IESource details: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving IESource details"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error retrieving IESource details: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred retrieving IESource details"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetIESourceDetailsForm(
        user_id=47,
        trial_id=123,
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
