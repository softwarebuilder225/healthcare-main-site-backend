import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.my_trials.prescreening.ie import IESource, IESourceTrialInfo


logger = logging.getLogger(__name__)


class BasicCriterion(BaseModel):
    """Basic eligibility criteria item"""
    criteria_id: int = Field(..., description="Criteria ID")
    criteria_type: str = Field(..., description="Criteria type (minimum_age, maximum_age, gender)")
    criteria_text: str = Field(..., description="Criteria value")
    
    @field_validator('criteria_type')
    @classmethod
    def validate_criteria_type(cls, v):
        valid_types = ['minimum_age', 'maximum_age', 'gender']
        if v not in valid_types:
            raise ValueError(f"Invalid criteria_type. Valid values are: {', '.join(valid_types)}")
        return v


class UpdateIESourceForm(BaseModel):
    """Request parameters for creating or updating an IESource (Inclusion/Exclusion criteria source)"""
    user_id: Optional[int] = Field(None, description="User ID making the request")

    # Trial identification - these are the primary identifiers
    trial_id:       Optional[int]   = Field(None, description="PK")
    version_name:   Optional[str]   = Field(None, description="Protocol version name")

    # Trial information (for display/reference only, not stored in IESource)
    trial_display_name: Optional[str]               = Field(None, description="Display name for the trial")
    trial_title:        Optional[str]               = Field(None, description="Trial title/brief title")
    conditions:         Optional[List[str]]         = Field(default_factory=list, description="List of conditions")
    sponsors:           Optional[List[str]]         = Field(default_factory=list, description="List of sponsors")

    # Eligibility criteria - stored in IESource
    eligibility_criteria:   Optional[str]                   = Field(None, description="Full eligibility criteria text")
    basic_criteria:         Optional[List[BasicCriterion]]  = Field(default_factory=list, description="Basic criteria (age, gender)")
    
    # Metadata
    tags:   Optional[List[str]] = Field(default_factory=list, description="Tags for categorization")
    notes:  Optional[str]       = Field(None, description="Notes about the IE source")

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "trial_id": 456,
                "version_name": "Protocol v1.2",
                "trial_display_name": "Drug X Diabetes Study",
                "trial_title": "Phase III Study of Drug X in Type 2 Diabetes",
                "conditions": ["Type 2 Diabetes", "Hyperglycemia"],
                "sponsors": ["Pharma Corporation"],
                "eligibility_criteria": "Inclusion Criteria:\n- Age 18-65\n- Diagnosed with Type 2 Diabetes\n\nExclusion Criteria:\n- Pregnant or nursing",
                "basic_criteria": [
                    {
                        "criteria_id": 1,
                        "criteria_type": "minimum_age",
                        "criteria_text": "18"
                    },
                    {
                        "criteria_id": 2,
                        "criteria_type": "maximum_age",
                        "criteria_text": "65"
                    },
                    {
                        "criteria_id": 3,
                        "criteria_type": "gender",
                        "criteria_text": "All"
                    }
                ],
                "tags": ["diabetes", "phase-3"],
                "notes": "New IE source for Q1 2025"
            }
        }
    }


async def update_ie_source(form: UpdateIESourceForm, db: DBSession):
    """
    Update an IESource (Inclusion/Exclusion criteria source).
    """
    try:
        # -------------------------
        # Handle IESource
        # -------------------------

        logger.info(f"Updating IESource for trial: {form.trial_id}")

        # Query IESource with left join to IESourceTrialInfo
        ie_query = (
            select(IESource, IESourceTrialInfo)
            .outerjoin(IESourceTrialInfo, IESource.id == IESourceTrialInfo.ie_source_id)
            .where(IESource.id == form.trial_id)
        )
        ie_result = await db.execute(ie_query)
        row = ie_result.first()
        
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"IESource not found for trial {form.trial_id}"
            )

        ie_source, trial_info = row

        # Update IESource fields
        if form.eligibility_criteria and form.eligibility_criteria != ie_source.criteria:
            ie_source.criteria = form.eligibility_criteria
            ie_source.split_yn = False
            ie_source.query_mapped_yn = False
            ie_source.query_registered_yn = False

        if form.version_name:
            ie_source.version_name = form.version_name
        
        if form.tags:
            ie_source.tags = form.tags

        if form.notes:
            ie_source.notes = form.notes

        # Update basic criteria
        for criterion in form.basic_criteria:
            if criterion.criteria_type == 'minimum_age':
                ie_source.minimum_age = criterion.criteria_text
            elif criterion.criteria_type == 'maximum_age':
                ie_source.maximum_age = criterion.criteria_text
            elif criterion.criteria_type == 'gender':
                ie_source.gender = criterion.criteria_text.upper()

        ie_source.updated_by = form.user_id

        # Update or create IESourceTrialInfo if trial info provided
        if form.trial_title or form.trial_display_name or form.conditions or form.sponsors:
            if trial_info is None:
                # Create new IESourceTrialInfo
                trial_info = IESourceTrialInfo(
                    ie_source_id=ie_source.id,
                    trial_display_name=form.trial_display_name,
                    trial_title=form.trial_title,
                    conditions=form.conditions or [],
                    trial_info=None,  # Could be populated later if needed
                    sponsors=form.sponsors or [],
                    created_by=form.user_id,
                    updated_by=form.user_id,
                )
                db.add(trial_info)
                if form.conditions:
                    ie_source.interim_yn = False
            else:
                # Update existing IESourceTrialInfo
                if form.trial_display_name:
                    trial_info.trial_display_name = form.trial_display_name
                if form.trial_title:
                    trial_info.trial_title = form.trial_title
                if form.conditions:
                    if set(form.conditions) != set(trial_info.conditions or []):
                        trial_info.conditions = form.conditions
                        ie_source.interim_yn = False
                    else:
                        trial_info.conditions = form.conditions
                if form.sponsors:
                    trial_info.sponsors = form.sponsors

                trial_info.updated_by = form.user_id

        # Commit changes
        await db.commit()
        await db.refresh(ie_source)
        if trial_info:
            await db.refresh(trial_info)
        
        # Build trial info response
        trial_info_response = None
        if trial_info:
            trial_info_response = {
                "trial_display_name": trial_info.trial_display_name,
                "trial_title": trial_info.trial_title,
                "conditions": trial_info.conditions or [],
                "trial_info": trial_info.trial_info,
                "sponsors": trial_info.sponsors or [],
            }
        
        # Build response
        response_data = {
            "ie_source": {
                "id": ie_source.id,
                "trial_id": ie_source.trial_id,
                "version_id": ie_source.version_id,
                "version_name": ie_source.version_name,
                "gender": ie_source.gender,
                "minimum_age": ie_source.minimum_age,
                "maximum_age": ie_source.maximum_age,
                "tags": ie_source.tags,
                "notes": ie_source.notes,
            },
            "trial_info": trial_info_response,
            "version_id": ie_source.version_id
        }
        
        message = f"IESource updated successfully for trial {form.trial_id}"
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=message,
            data=response_data
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error creating/updating IESource: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error occurred: {str(dbe)}"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error creating/updating IESource: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred: {str(e)}"
        )


async def handler(form: UpdateIESourceForm, db: DBSession):
    """
    Update an IESource (Inclusion/Exclusion criteria source).
    """
    return await update_ie_source(form, db)


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test updating an existing IESource
    request_update = UpdateIESourceForm(
        user_id=47,
        trial_id=456,
        version_name="Protocol v1.3 - Updated",
        trial_title="Phase III Study of Drug X in Type 2 Diabetes - Updated",
        conditions=["Type 2 Diabetes", "Hyperglycemia", "Obesity"],
        sponsors=["Pharma Corporation"],
        eligibility_criteria="Updated eligibility criteria",
        basic_criteria=[
            BasicCriterion(criteria_id=1, criteria_type="minimum_age", criteria_text="21"),
            BasicCriterion(criteria_id=2, criteria_type="maximum_age", criteria_text="70"),
            BasicCriterion(criteria_id=3, criteria_type="gender", criteria_text="All")
        ],
        tags=["diabetes", "phase-3", "updated"],
        notes="Updated IE source"
    )
    
    result_update = test_handler(handler, request_update, stage='dev')
    print("Update result:", result_update)
