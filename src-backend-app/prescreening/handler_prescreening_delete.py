# handler_prescreening_delete.py

import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import delete
from pydantic import BaseModel, Field
from typing import List

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.smart_match.pre_screening import MyPreScreening, PreScreeningStatus


logger = logging.getLogger(__name__)


class DeletePreScreeningForm(BaseModel):
    """Request parameters for deleting/archiving prescreenings"""
    user_id: int = Field(..., description="User ID making the request")
    org_id: int = Field(..., description="Organization ID")
    trial_id_list: List[str] = Field(..., min_length=1, description="List of trial IDs to delete/archive")
    permanently_delete: bool = Field(False, description="If True, permanently delete; if False, archive (set status to 'archived')")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "trial_id_list": ["NCT05571059", "NCT06354660"],
                "permanently_delete": False
            }
        }
    }


async def delete_prescreenings(form: DeletePreScreeningForm, db: DBSession):
    """
    Delete or archive multiple prescreenings.
    """
    processed = []
    not_found = []
    errors = []
    
    for trial_id in form.trial_id_list:
        try:
            # Get existing prescreening
            query = select(MyPreScreening).where(
                MyPreScreening.org_id == form.org_id,
                MyPreScreening.trial_id == trial_id
            )
            
            result = await db.execute(query)
            prescreening = result.scalar_one_or_none()
            
            if prescreening is None:
                logger.warning(f"Prescreening not found for trial_id: {trial_id}")
                not_found.append(trial_id)
                continue
            
            if form.permanently_delete:
                # Permanently delete the prescreening
                # CASCADE delete will handle all related records
                await db.delete(prescreening)
                logger.info(f"Permanently deleting prescreening for trial_id: {trial_id}")
                processed.append({
                    "trial_id": trial_id,
                    "action": "deleted",
                    "pre_screening_uq_id": prescreening.pre_screening_uq_id
                })
            else:
                # Archive the prescreening (soft delete)
                prescreening.status = PreScreeningStatus.ARCHIVED
                logger.info(f"Archiving prescreening for trial_id: {trial_id}")
                processed.append({
                    "trial_id": trial_id,
                    "action": "archived",
                    "pre_screening_uq_id": prescreening.pre_screening_uq_id
                })
        
        except Exception as e:
            logger.error(f"Error processing trial_id {trial_id}: {str(e)}")
            errors.append({
                "trial_id": trial_id,
                "error": str(e)
            })
    
    # Commit all changes
    try:
        await db.commit()
    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"Error committing prescreening deletions: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process prescreening deletions"
        )
    
    # Build response message
    action_text = "permanently deleted" if form.permanently_delete else "archived"
    
    if not processed and not not_found and not errors:
        message = "No prescreenings were processed"
    elif errors:
        message = f"Processed {len(processed)} prescreenings with {len(errors)} errors"
    elif not_found:
        message = f"Successfully {action_text} {len(processed)} prescreening(s). {len(not_found)} not found."
    else:
        message = f"Successfully {action_text} {len(processed)} prescreening(s)"
    
    response_data = {
        "processed": processed,
        "not_found": not_found,
        "errors": errors,
        "summary": {
            "total_requested": len(form.trial_id_list),
            "successfully_processed": len(processed),
            "not_found": len(not_found),
            "errors": len(errors),
            "action": "permanent_deletion" if form.permanently_delete else "archived"
        }
    }
    
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message=message,
        data=response_data
    )


async def handler(form: DeletePreScreeningForm, db: DBSession):
    """
    Delete or archive multiple prescreenings.
    If permanently_delete is False, prescreenings are archived (status set to 'archived').
    If permanently_delete is True, prescreenings and all related data are permanently deleted.
    """
    try:
        return await delete_prescreenings(form, db)
            
    except SQLAlchemyError as dbe:
        logger.error(f"Database error deleting prescreenings: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while deleting prescreenings"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error deleting prescreenings: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred deleting prescreenings"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = DeletePreScreeningForm(
        user_id=1,
        org_id=1,
        trial_id_list=["NCT05571059"],
        permanently_delete=True
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
