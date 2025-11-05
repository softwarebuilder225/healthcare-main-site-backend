# handler_volunteer_trial_details_update.py

import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field
from typing import Optional, List

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.smart_match.pre_screening import MyPreScreening
from common.sqlalchemy_models.smart_match.smart_match import SmartMatchTrialVolunteerDetails
from common.sqlalchemy_models.ehr.patschema import MyVolunteers


logger = logging.getLogger(__name__)


class UpdateVolunteerTrialDetailsForm(BaseModel):
    """Request parameters for updating volunteer trial details"""
    volunteer_id:   Optional[int] = Field(None, description="Volunteer ID")
    trial_id:       Optional[int] = Field(None, description="NCT ID of the trial")

    version_id:     int                 = Field(..., description="Version ID of the trial")
    notes:          Optional[str]       = Field(None, description="Notes about the volunteer for this trial")
    tags:           Optional[List[str]] = Field(None, description="Tags for categorizing the volunteer-trial relationship")

    user_id:        Optional[int]       = Field(None, description="User ID making the request")
    org_id:         Optional[int]       = Field(None, description="Organization ID")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 47,
                "org_id": 881,
                "volunteer_id": 1,
                "trial_id": 123,
                "version_id": 1,
                "notes": "Sample notes, this patient is a sample patient",
                "tags": ["sample tag", "no medicine", "no treatment"]
            }
        }
    }


async def update_volunteer_trial_details(form: UpdateVolunteerTrialDetailsForm, db: DBSession):
    """
    Update volunteer trial details (notes and tags).
    Creates a new record if one doesn't exist.
    """
    # Check if at least one field is being updated
    if form.notes is None and form.tags is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one field (notes or tags) must be provided for update"
        )
    
    # Verify volunteer exists
    volunteer_query = select(MyVolunteers).where(
        MyVolunteers.org_id == form.org_id,
        MyVolunteers.id == form.volunteer_id
    )
    volunteer_result = await db.execute(volunteer_query)
    volunteer: MyVolunteers = volunteer_result.scalar_one_or_none()

    if volunteer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Volunteer ID does not exist: {form.volunteer_id}"
        )

    details_query = select(SmartMatchTrialVolunteerDetails).where(
        SmartMatchTrialVolunteerDetails.org_id == form.org_id,
        SmartMatchTrialVolunteerDetails.trial_id == form.trial_id,
        SmartMatchTrialVolunteerDetails.version_id == form.version_id,
        SmartMatchTrialVolunteerDetails.volunteer_id == form.volunteer_id
    )
    
    result = await db.execute(details_query)
    details: SmartMatchTrialVolunteerDetails = result.scalar_one_or_none()
    
    # Create new record if it doesn't exist
    if details is None:
        details = SmartMatchTrialVolunteerDetails(
            org_id=form.org_id,
            trial_id=form.trial_id,
            version_id=form.version_id,
            volunteer_id=form.volunteer_id
        )
        db.add(details)
        is_new = True
    else:
        is_new = False
    
    # Track which fields are being updated
    updated_fields = []
    
    # Update notes if provided (including empty string to clear notes)
    if form.notes is not None:
        details.notes = form.notes
        updated_fields.append("notes")
    
    # Update tags if provided (including empty array to clear tags)
    if form.tags is not None:
        details.tags = form.tags
        updated_fields.append("tags")
    
    # Commit changes
    try:
        await db.commit()
        await db.refresh(details)
    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"Error committing volunteer trial details update: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update volunteer trial details"
        )
    
    # Build response
    response_data = {
        "id": details.id,
        "org_id": details.org_id,
        "volunteer_id": details.volunteer_id,
        "trial_id": details.trial_id,
        "prescreening_id": form.trial_id,
        "version_id": details.version_id,
        "notes": details.notes,
        "tags": details.tags,
        "is_new_record": is_new,
        "updated_fields": updated_fields
    }
    
    action = "created" if is_new else "updated"
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message=f"Volunteer trial details {action} successfully. Updated fields: {', '.join(updated_fields)}",
        data=response_data
    )


async def handler(form: UpdateVolunteerTrialDetailsForm, db: DBSession):
    """
    Update volunteer trial details (notes and tags).
    Creates a new record if one doesn't exist.
    At least one field must be provided for the update.
    """
    try:
        return await update_volunteer_trial_details(form, db)
            
    except SQLAlchemyError as dbe:
        logger.error(f"Database error updating volunteer trial details: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating volunteer trial details"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating volunteer trial details: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred updating volunteer trial details"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = UpdateVolunteerTrialDetailsForm(
        user_id=47,
        org_id=1,
        volunteer_id=76426,
        trial_id=1,
        version_id=1,
        notes="Updated Sample notes, this patient is a sample patient",
        # tags=["sample tag", "sample tag 2", "no medicine", "no treatment"]
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
