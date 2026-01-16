# handler_prescreening_update.py

import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.smart_match.pre_screening import MyPreScreening, PreScreeningTrialInfo, PreScreeningStatus


logger = logging.getLogger(__name__)


class UpdatePreScreeningForm(BaseModel):
    """Request parameters for updating prescreening"""
    prescreening_id:   int = Field(..., description="unique ID(PK)")

    user_id:    Optional[int] = Field(None, description="User ID making the request")
    org_id:     Optional[int] = Field(None, description="Organization ID")    
    status:     Optional[str] = Field(None, description="Prescreening status (draft, in_progress, in_review, approved, finalized, archived)")
    notes:      Optional[str] = Field(None, description="Notes about the prescreening")
    tags:       Optional[List[str]] = Field(None, description="Tags for categorizing/filtering prescreenings")

    conditions:     Optional[List[str]] = Field(None, description="conditions")
    sponsors:       Optional[List[str]] = Field(None, description="sponsors")
    trial_title:    Optional[str] = Field(None, description="Trial title from PreScreeningTrialInfo")
    trial_display:  Optional[str] = Field(None, description="Trial information (age range, gender, etc.) from PreScreeningTrialInfo")

    is_admin:   Optional[bool] = Field(False, description="Flag to indicate whether if the request is for admin or not.")
    
    @field_validator('status')
    @classmethod
    def validate_status(cls, v):
        if v is not None:
            valid_statuses = [e.value for e in PreScreeningStatus]
            if v not in valid_statuses:
                raise ValueError(f"Invalid status. Valid values are: {', '.join(valid_statuses)}")
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "prescreening_id": 1,
                "status": "in_progress",
                "notes": "Updated notes for this prescreening",
                "tags": ["high-priority", "diabetes"],
                "trial_title": "Study of Drug X in Patients with Disease Y",
                "trial_display": "Age 18-65, All genders, Healthy volunteers accepted"
            }
        }
    }


async def update_prescreening(form: UpdatePreScreeningForm, db: DBSession):
    """
    Update prescreening status, notes, tags, trial_title, and/or trial_display.
    """
    # Check if at least one field is being updated
    if form.status is None and form.notes is None and form.tags is None and form.trial_title is None and form.trial_display is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one field (status, notes, tags, trial_title, or trial_display) must be provided for update"
        )
    
    # Get existing prescreening
    if form.is_admin:
        query = select(MyPreScreening).where(
            MyPreScreening.id == form.prescreening_id
        )
    else:
        query = select(MyPreScreening).where(
            MyPreScreening.org_id == form.org_id,
            MyPreScreening.id == form.prescreening_id,
            MyPreScreening.status != PreScreeningStatus.ARCHIVED.value
        )

    result = await db.execute(query)
    prescreening = result.scalar_one_or_none()
    
    if prescreening is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prescreening not found: {form.prescreening_id}"
        )
    
    # Track which fields are being updated
    updated_fields = []
    
    # Update status if provided
    if form.status is not None:
        prescreening.status = form.status
        updated_fields.append("status")
    
    # Update notes if provided (including empty string to clear notes)
    if form.notes is not None:
        prescreening.notes = form.notes
        updated_fields.append("notes")
    
    # Update tags if provided (including empty array to clear tags)
    if form.tags is not None:
        prescreening.tags = form.tags
        updated_fields.append("tags")
    
    # Update trial_title and/or trial_display if provided
    if form.trial_title is not None or form.trial_display is not None:
        # Query for the related PreScreeningTrialInfo record
        trial_info_query = select(PreScreeningTrialInfo).where(
            PreScreeningTrialInfo.trial_id == prescreening.id
        )
        trial_info_result = await db.execute(trial_info_query)
        trial_info_record = trial_info_result.scalar_one_or_none()
        
        if trial_info_record is None:
            # Create a new PreScreeningTrialInfo record if it doesn't exist
            trial_info_record = PreScreeningTrialInfo(trial_id=prescreening.id)
            db.add(trial_info_record)
        
        # Update trial_title if provided
        if form.trial_title is not None:
            trial_info_record.trial_title = form.trial_title
            updated_fields.append("trial_title")
        
        # Update trial_display if provided. Enable the following once the column is created
        # if form.trial_display is not None:
        #     trial_info_record.trial_display = form.trial_display
        #     updated_fields.append("trial_display")

        if form.conditions:
            trial_info_record.conditions = form.conditions
            updated_fields.append("conditions")

        if form.sponsors:
            trial_info_record.sponsors = form.sponsors
            updated_fields.append("sponsors")
    
    # Commit changes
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
        "trial_identifier": prescreening.trial_identifier,
        "protocol_version_name": prescreening.protocol_version_name,
        "status": prescreening.status.value if prescreening.status else None,
        "notes": prescreening.notes,
        "tags": prescreening.tags,
        "updated_fields": updated_fields
    }
    
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message=f"Prescreening updated successfully. Updated fields: {', '.join(updated_fields)}",
        data=response_data
    )


async def handler(form: UpdatePreScreeningForm, db: DBSession):
    """
    Update prescreening status, notes, tags, trial_title, and/or trial_display.
    At least one field must be provided for the update.
    """
    try:
        return await update_prescreening(form, db)
            
    except SQLAlchemyError as dbe:
        logger.error(f"Database error updating prescreening: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating prescreening"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating prescreening: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred updating prescreening"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = UpdatePreScreeningForm(
        user_id=47,
        org_id=881,
        prescreening_id=123,
        status="in_progress",
        notes="Test Note",
        tags=["Demo Tag"]
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
