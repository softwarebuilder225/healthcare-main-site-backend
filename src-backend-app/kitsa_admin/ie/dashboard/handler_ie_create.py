import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import func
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


class CreateIESourceForm(BaseModel):
    """Request parameters for creating or updating an IESource (Inclusion/Exclusion criteria source)"""
    user_id:    Optional[int] = Field(None, description="User ID making the request")

    # Trial identification - these are the primary identifiers
    trial_id: str = Field(..., description="Trial identifier (NCT ID, e.g., NCT00001159)", min_length=1, max_length=20)
    version_id: Optional[int] = Field(None, description="Version ID for update (if None, creates new version)")
    version_name: str = Field(..., description="Protocol version name")

    # Trial information (for display/reference only, not stored in IESource)
    trial_display_name: Optional[str] = Field(None, description="Display name for the trial")
    trial_title: Optional[str] = Field(None, description="Trial title/brief title")

    conditions: List[str] = Field(default_factory=list, description="List of conditions")
    sponsors:   List[str] = Field(default_factory=list, description="List of sponsors")

    # Eligibility criteria - stored in IESource
    eligibility_criteria: str = Field(..., description="Full eligibility criteria text")
    basic_criteria: List[BasicCriterion] = Field(default_factory=list, description="Basic criteria (age, gender)")
    
    # Metadata
    tags: List[str] = Field(default_factory=list, description="Tags for categorization")
    notes: Optional[str] = Field(None, description="Notes about the IE source")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "trial_id": "NCT00001159",
                "version_id": None,
                "version_name": "Protocol v1.2",
                "trial_display_name": "Drug X Diabetes Study",
                "trial_title": "Phase III Study of Drug X in Type 2 Diabetes",
                "conditions": ["Type 2 Diabetes", "Hyperglycemia"],
                "sponsors": [
                    "Pharma Corporation",
                    "Research Institute"
                ],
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


async def create_ie_source(form: CreateIESourceForm, db: DBSession):
    """
    Create or update an IESource (Inclusion/Exclusion criteria source).
    Uses trial_id and version_id as natural key.
    """
    try:
        # -------------------------
        # Handle IESource
        # -------------------------
       
        logger.info(f"Creating new IESource version for trial: {form.trial_id}")
        
        # Get max version_id for this trial
        max_version_query = select(func.max(IESource.version_id)).where(
            IESource.trial_id == form.trial_id
        )
        max_version_result = await db.execute(max_version_query)
        max_version_id = max_version_result.scalar()
        
        new_version_id = (max_version_id or 0) + 1
        
        # Create new IESource
        ie_source = IESource(
            trial_id=form.trial_id,
            version_id=new_version_id,
            version_name=form.version_name,
            criteria=form.eligibility_criteria,
            split_yn=False,
            query_mapped_yn=False,
            query_registered_yn=False,
            query_dnf_yn=False,
            criteria_final_yn=False,
            interim_yn=False,
            tags=form.tags,
            notes=form.notes,
            created_by=form.user_id,
            updated_by=form.user_id,
        )
        db.add(ie_source)
        
        # Update IESource fields
        ie_source.criteria = form.eligibility_criteria
        ie_source.version_name = form.version_name
        ie_source.tags = form.tags
        ie_source.notes = form.notes
        
        # Update basic criteria
        for criterion in form.basic_criteria:
            if criterion.criteria_type == 'minimum_age':
                ie_source.minimum_age = criterion.criteria_text
            elif criterion.criteria_type == 'maximum_age':
                ie_source.maximum_age = criterion.criteria_text
            elif criterion.criteria_type == 'gender':
                ie_source.gender = criterion.criteria_text.upper()
        
        # Flush to get the IE source ID before creating trial_info
        await db.flush()
        
        # Create IESourceTrialInfo
        trial_info = IESourceTrialInfo(
            ie_source_id=ie_source.id,
            trial_display_name=form.trial_display_name,
            trial_title=form.trial_title,
            conditions=form.conditions,
            trial_info=None,  # Can be populated later if needed
            sponsors=form.sponsors or [],
            created_by=form.user_id,
            updated_by=form.user_id,
        )
        db.add(trial_info)
        
        # Commit changes
        await db.commit()
        await db.refresh(ie_source)
        await db.refresh(trial_info)
        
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
            "trial_info": {
                "trial_title": trial_info.trial_title,
                "trial_display_name": trial_info.trial_display_name,
                "conditions": trial_info.conditions,
                "sponsors": trial_info.sponsors,
            },
            "operation": "created",
            "version_id": ie_source.version_id
        }
        
        message = f"IESource created successfully for trial {form.trial_id} version {ie_source.version_id}"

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


async def handler(form: CreateIESourceForm, db: DBSession):
    """
    Create or update an IESource (Inclusion/Exclusion criteria source).
    
    If version_id is provided, updates the existing version.
    If version_id is None, creates a new version with auto-incremented version_id.
    
    Uses trial_id (NCT ID) and version_id as the natural key.
    """
    return await create_ie_source(form, db)


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test creating a new IESource version
    request_create = CreateIESourceForm(
        user_id=47,
        trial_id="NCT00001159",
        version_id=None,  # None means create new version
        version_name="Protocol v1.2",
        trial_display_name="Drug X Diabetes Study",
        trial_title="Phase III Study of Drug X in Type 2 Diabetes",
        conditions=["Type 2 Diabetes", "Hyperglycemia"],
        sponsors=["Pharma Corporation", "Research Institute"],
        eligibility_criteria="Inclusion Criteria:\n- Age 18-65\n- Diagnosed with Type 2 Diabetes\n\nExclusion Criteria:\n- Pregnant or nursing",
        basic_criteria=[
            BasicCriterion(criteria_id=1, criteria_type="minimum_age", criteria_text="18"),
            BasicCriterion(criteria_id=2, criteria_type="maximum_age", criteria_text="65"),
            BasicCriterion(criteria_id=3, criteria_type="gender", criteria_text="All")
        ],
        tags=["diabetes", "phase-3"],
        notes="New IE source for Q1 2025"
    )
    
    result = test_handler(handler, request_create, stage='dev')
    print("Create result:", result)
