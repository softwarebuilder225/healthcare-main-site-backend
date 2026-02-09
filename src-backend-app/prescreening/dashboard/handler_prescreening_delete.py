# handler_prescreening_delete.py

import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import delete
from pydantic import BaseModel, Field
from typing import List, Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.my_trials.prescreening.pre_screening import MyPreScreening, PreScreeningStatus


logger = logging.getLogger(__name__)


class DeletePreScreeningForm(BaseModel):
    """Request parameters for deleting/archiving prescreenings"""
    prescreening_id_list:   List[int]       = Field(..., min_length=1, description="List of trial IDs to delete/archive")
    permanently_delete:     Optional[bool]  = Field(False, description="If True, permanently delete; if False, archive (set status to 'archived')")

    user_id:    Optional[int] = Field(None, description="User ID making the request")
    org_id:     Optional[int] = Field(None, description="Organization ID")
    is_admin:   Optional[bool] = Field(False, description="Flag to indicate whether if the request is for admin or not.")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "trial_id_list": [1, 2],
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

    if form.permanently_delete and not form.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admin users can permanently delete prescreenings"
        )

    for prescreening_id in form.prescreening_id_list:
        try:
            # Get existing prescreening
            if form.is_admin:
                query = select(MyPreScreening).where(
                    MyPreScreening.id == prescreening_id
                )
            else:
                query = select(MyPreScreening).where(
                    MyPreScreening.org_id == form.org_id,
                    MyPreScreening.id == prescreening_id,
                    MyPreScreening.status != PreScreeningStatus.ARCHIVED.value,
                )

            result = await db.execute(query)
            prescreening = result.scalar_one_or_none()
            
            if prescreening is None:
                logger.warning(f"Prescreening not found: id={prescreening_id}")
                not_found.append(prescreening_id)
                continue
            
            if form.permanently_delete:
                # Permanently delete the prescreening
                # CASCADE delete will handle all related records
                await db.delete(prescreening)
                logger.info(f"Permanently deleting prescreening for id: {prescreening_id}")
                processed.append({
                    "prescreening_id": prescreening_id,
                    "action": "deleted",
                    "pre_screening_uq_id": prescreening.pre_screening_uq_id
                })
            else:
                # Archive the prescreening (soft delete)
                prescreening.status = PreScreeningStatus.ARCHIVED
                logger.info(f"Archiving prescreening for id: {prescreening_id}")
                processed.append({
                    "prescreening_id": prescreening_id,
                    "action": "archived",
                    "pre_screening_uq_id": prescreening.pre_screening_uq_id
                })
        
        except Exception as e:
            logger.error(f"Error processing id={prescreening_id}: {str(e)}")
            errors.append({
                "prescreening_id": prescreening_id,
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
            "total_requested": len(form.prescreening_id_list),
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
        prescreening_id_list=[1, 2, 3],
        permanently_delete=True
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
