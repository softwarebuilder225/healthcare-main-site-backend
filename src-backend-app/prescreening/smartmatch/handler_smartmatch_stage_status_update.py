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
from common.sqlalchemy_models.smart_match.smart_match import SmartMatch, SmartMatchStatus
from common.utils.prescreen.default_workflows import get_default_workflows


logger = logging.getLogger(__name__)


class UpdateSmartMatchStageForm(BaseModel):
    """Request parameters for updating smart match stage"""
    trial_id:       int = Field(..., description="PreScreening ID")
    volunteer_id:   int = Field(..., description="Volunteer ID")
    version_id:     int = Field(..., description="Version ID")
    job_id:         int = Field(..., description="Job ID")

    stage_id:       Optional[str] = Field(None, description="Stage ID to assign (e.g., 'smart_match', 'in_contact', 'prescreening')")
    stage_status:   Optional[str] = Field(None, description="Stage Status ID to assign (e.g., 'smart_match_in_progress')")
    reset_stage:    Optional[bool] = Field(False, description="If true, resets the stage (clears current stage and deletes status records)")

    user_id:        Optional[int] = Field(None, description="User ID making the request")
    org_id:         Optional[int] = Field(None, description="Organization ID")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 47,
                "org_id": 1,
                "trial_id": 1,
                "volunteer_id": 1,
                "version_id": 1,
                "job_id": 1,
                "stage_id": "smart_match",
                "stage_status": "smart_match_in_progress",
                "reset_stage": False
            }
        }
    }


async def update_smartmatch_stage(form: UpdateSmartMatchStageForm, db: DBSession):
    """
    Update smart match stage for a volunteer.
    Can either assign a new stage or reset the stage.
    Creates or updates SmartMatchStatus records as needed.
    """
    # Get workflow definitions
    smart_match_workflow, *_ = get_default_workflows('1')
    
    # Validate stage_id and stage_status if not resetting
    if not form.reset_stage:
        if not form.stage_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="stage_id is required when reset_stage is False"
            )
            
        # Check if stage_id exists in workflow
        if form.stage_id not in smart_match_workflow:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid Stage ID: {form.stage_id}"
            )
        
        # Validate stage_status if provided
        if form.stage_status:
            stage_statuses = smart_match_workflow[form.stage_id].get("stage_status", {})
            if form.stage_status not in [item["stage_status_id"] for item in stage_statuses]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid Stage Status ID: {form.stage_status} for stage: {form.stage_id}"
                )

    # Get smart match record
    smart_match_query = select(SmartMatch).where(
        SmartMatch.org_id == form.org_id,
        SmartMatch.volunteer_id == form.volunteer_id,
        SmartMatch.trial_id == form.trial_id,
        SmartMatch.version_id == form.version_id,
        SmartMatch.job_id == form.job_id
    )
    
    result = await db.execute(smart_match_query)
    smart_match: SmartMatch = result.scalar_one_or_none()
    
    if smart_match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Smart match record not found for volunteer {form.volunteer_id}"
        )
    
    # Track action taken
    action_taken = None
    
    # Update Smart Match Table
    if form.reset_stage:
        # Reset stage: clear current stage and stage status
        smart_match.current_stage_id = None
        smart_match.current_stage_status_id = None
        action_taken = "stage_reset"
        
        # Delete all smart match status records for this volunteer
        delete_stmt = delete(SmartMatchStatus).where(
            SmartMatchStatus.org_id == form.org_id,
            SmartMatchStatus.volunteer_id == form.volunteer_id,
            SmartMatchStatus.trial_id == form.trial_id,
            SmartMatchStatus.version_id == form.version_id,
            SmartMatchStatus.job_id == form.job_id
        )
        await db.execute(delete_stmt)
        
    else:
        # Get workflow info for the stage
        stage_info = smart_match_workflow[form.stage_id]
        stage_statuses = stage_info.get("stage_status", [])
        
        # Determine which stage_status to use
        target_stage_status = form.stage_status
        if not target_stage_status:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"invalid stage_status: {form.stage_id}"
            )

        # Check if we're already in this stage and status
        if smart_match.current_stage_id == form.stage_id and smart_match.current_stage_status_id == target_stage_status:
            action_taken = "no_change"
            logger.info(f"Smart Match Stage not updated - already at stage: {form.stage_id}, status: {target_stage_status}")
        else:
            # Update SmartMatch record
            previous_stage_id = smart_match.current_stage_id
            previous_stage_status_id = smart_match.current_stage_status_id
            
            smart_match.current_stage_id = form.stage_id
            smart_match.current_stage_status_id = target_stage_status
            
            if previous_stage_id == form.stage_id:
                action_taken = "status_changed"
            else:
                action_taken = "stage_assigned"
            
            # Create or update SmartMatchStatus record
            if target_stage_status:
                status_info, *_ = [status for status in stage_statuses if status["stage_status_id"] == target_stage_status]
                
                # Check if status record exists
                status_query = select(SmartMatchStatus).where(
                    SmartMatchStatus.org_id == form.org_id,
                    SmartMatchStatus.volunteer_id == form.volunteer_id,
                    SmartMatchStatus.trial_id == form.trial_id,
                    SmartMatchStatus.version_id == form.version_id,
                    SmartMatchStatus.job_id == form.job_id,
                    SmartMatchStatus.stage_id == form.stage_id,
                    SmartMatchStatus.stage_status_id == target_stage_status
                )
                
                status_result = await db.execute(status_query)
                status_record = status_result.scalar_one_or_none()
                
                if status_record is None:
                    # Create new status record
                    status_record = SmartMatchStatus(
                        org_id=form.org_id,
                        volunteer_id=form.volunteer_id,
                        trial_id=form.trial_id,
                        version_id=form.version_id,
                        job_id=form.job_id,
                        stage_id=form.stage_id,
                        stage_status_id=target_stage_status,
                        stage_order=stage_info.get("stage_order"),
                        stage_title=stage_info.get("stage_title"),
                        stage_status_order=status_info.get("stage_status_order"),
                        stage_status_title=status_info.get("stage_status_title"),
                        stage_status_type=status_info.get("stage_status_type"),
                        init_stage_status=status_info.get("init_stage") == "Y",
                        exit_stage_status=status_info.get("exit_stage") == "Y",
                        current_stage=True
                    )
                    db.add(status_record)
                else:
                    # Update existing status record
                    status_record.current_stage = True
                
                # Set all other status records for this volunteer to current_stage=False
                update_other_statuses = select(SmartMatchStatus).where(
                    SmartMatchStatus.org_id == form.org_id,
                    SmartMatchStatus.volunteer_id == form.volunteer_id,
                    SmartMatchStatus.trial_id == form.trial_id,
                    SmartMatchStatus.version_id == form.version_id,
                    SmartMatchStatus.job_id == form.job_id,
                    SmartMatchStatus.id != (status_record.id if status_record.id else 0)
                )
                
                other_statuses_result = await db.execute(update_other_statuses)
                other_statuses = other_statuses_result.scalars().all()
                
                for other_status in other_statuses:
                    other_status.current_stage = False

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
        "trial_id": smart_match.trial_id,
        "version_id": smart_match.version_id,
        "job_id": smart_match.job_id,
        "current_stage_id": smart_match.current_stage_id,
        "current_stage_status_id": smart_match.current_stage_status_id,
        "action_taken": action_taken
    }
    
    # Create appropriate message based on action
    if action_taken == "stage_reset":
        message = "Stage reset successfully. All status records deleted."
    elif action_taken == "no_change":
        message = f"Stage already assigned to '{form.stage_id}' with status '{smart_match.current_stage_status_id}'. No changes made."
    elif action_taken == "status_changed":
        message = f"Stage status updated successfully to '{smart_match.current_stage_status_id}'."
    else:  # stage_assigned
        message = f"Stage updated successfully to '{form.stage_id}' with status '{smart_match.current_stage_status_id}'."
    
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message=message,
        data=response_data
    )


async def handler(form: UpdateSmartMatchStageForm, db: DBSession):
    """
    Update smart match stage for a volunteer.
    
    Can either:
    1. Assign a new stage (sets current_stage_id and current_stage_status_id, creates/updates SmartMatchStatus record)
    2. Reset the stage (clears current_stage_id and current_stage_status_id, deletes all status records)
    
    When assigning a stage:
    - If stage_status is provided, uses that status
    - If stage_status is not provided, uses the init_stage status from workflow
    - Creates SmartMatchStatus record with proper workflow information if it doesn't exist
    - Updates existing SmartMatchStatus record and sets current_stage=True
    - Sets all other status records for this volunteer to current_stage=False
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
        version_id=1,
        job_id=1,
        stage_id="smart_match",
        stage_status="smart_match_failure",
        reset_stage=False
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
