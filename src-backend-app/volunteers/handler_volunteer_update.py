import uuid
import logging
from typing import Optional, List
from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.utils.utils_user_details import _get_user_details
from common.sqlalchemy_models.ehr.patschema import MyVolunteers
from common.models.api_models import StandardResponse, ResponseStatus


logger = logging.getLogger(__name__)


class UpdateVolunteerForm(BaseModel):
    """Request parameters for updating volunteer"""
    user_id     : Optional[int] = Field(None, description="User ID making the request")
    org_id      : Optional[int] = Field(None, description="Organization ID")
    volunteer_id: Optional[int] = Field(None, description="Volunteer ID to update")

    notes       : Optional[str]         = Field(None, description="Notes to update (optional)")
    tags        : Optional[List[str]]   = Field(None, description="Tags to update (optional)")

    observation         : Optional[str]         = Field(False, description="observation tag")
    list_observation    : Optional[bool]        = Field(False, description="Flag to return observations or not.")
    archive_observation : Optional[str]         = Field(None, description="UUID of the observation to archive")

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "volunteer_id": 123,
                "notes": "Patient requires follow-up appointment",
                "tags": ["high-priority", "requires-followup"]
            }
        }
    }


async def update_volunteer(form: UpdateVolunteerForm, db: DBSession):
    """
    Update volunteer's notes and/or tags
    """
    # Find the volunteer
    volunteer_query = select(MyVolunteers).where(
        and_(
            MyVolunteers.org_id == form.org_id,
            MyVolunteers.id == form.volunteer_id
        )
    )
    result = await db.execute(volunteer_query)
    volunteer = result.scalar_one_or_none()
    
    if not volunteer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Volunteer not found"
        )
    
    # Track what was updated
    updated_fields = []
    
    # Update notes if provided
    if form.notes is not None:
        volunteer.notes = form.notes
        updated_fields.append('notes')
    
    # Update tags if provided
    if form.tags is not None:
        volunteer.tags = form.tags
        updated_fields.append('tags')

    if form.observation:
        now = datetime.now(tz=timezone.utc)
        user_details = await _get_user_details(db, [form.user_id])
        new_observation = {
            'id'            : str(uuid.uuid4()),
            'text'          : form.observation,
            'display_date'  : now.strftime("%d %b %Y %H:%M:%S"),
            'timestamp'     : now.timestamp(),
            'user_name'     : user_details.get(form.user_id, {}).get('name'),
            'display'       : True
        }
        volunteer.observations = (volunteer.observations or []) + [new_observation]

    if form.archive_observation:
        existing_my_volunteer_observations = volunteer.observations or []
        updated_observations = []
        for observation in existing_my_volunteer_observations:
            if observation['id'] == form.archive_observation:
                archived_observation = observation.copy()
                archived_observation['display'] = False
                updated_observations.append(archived_observation)
            else:
                updated_observations.append(observation)
        volunteer.observations = updated_observations

    # Commit the changes
    await db.commit()
    await db.refresh(volunteer)
    
    # Return updated volunteer data
    return {
        'id': volunteer.id,
        'org_id': volunteer.org_id,
        'source_id': volunteer.source_id,
        'notes': volunteer.notes,
        'tags': volunteer.tags,
        'updated_fields': updated_fields,
        'observations': volunteer.observations,
    }


async def handler(form: UpdateVolunteerForm, db: DBSession):
    """
    Update volunteer notes and/or tags.
    Returns the updated volunteer information.
    """
    try:
        updated_volunteer = await update_volunteer(form, db)
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Volunteer updated successfully. Updated fields: {', '.join(updated_volunteer['updated_fields'])}",
            data=updated_volunteer
        )
            
    except HTTPException:
        raise
    except SQLAlchemyError as dbe:
        logger.error(f"Database error updating volunteer: {str(dbe)}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating volunteer"
        )
    except Exception as e:
        logger.error(f"Unexpected error updating volunteer: {str(e)}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred updating volunteer"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = UpdateVolunteerForm(
        user_id=1,
        org_id=1,
        volunteer_id=123,
        notes="Patient requires follow-up",
        tags=["high-priority", "screening-complete"]
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
