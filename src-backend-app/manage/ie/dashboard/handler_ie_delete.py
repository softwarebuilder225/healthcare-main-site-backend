import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import func
from pydantic import BaseModel, Field
from typing import Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.smart_match.ie import (
    IESource,
    KitsaIESplit,
    IEQueryMapping,
    QueryRegistry
)
from common.sqlalchemy_models.smart_match.pre_screening import MyPreScreening


logger = logging.getLogger(__name__)


class DeleteIESourceForm(BaseModel):
    """Request parameters for deleting an IESource"""
    user_id: int = Field(..., description="User ID making the request")
    trial_id: str = Field(..., description="Trial identifier (NCT ID, e.g., NCT00001159)")
    version_id: int = Field(..., description="Version ID to delete")
    force: bool = Field(False, description="Force deletion even if prescreenings reference this IESource (will cascade delete)")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "trial_id": "NCT00001159",
                "version_id": 1,
                "force": False
            }
        }
    }


async def delete_ie_source(form: DeleteIESourceForm, db: DBSession):
    """
    Delete an IESource (Inclusion/Exclusion criteria source) by trial_id and version_id.
    
    **IMPORTANT CASCADE BEHAVIOR:**
    If MyPreScreening records reference this IESource (via trial_id_ie_source FK),
    deleting the IESource will CASCADE DELETE all those prescreenings and their related data:
    - MyPreScreening records
    - PreScreeningTrialInfo
    - SmartMatch records
    - SmartMatchDetails
    - All other related prescreening data
    
    Use force=False (default) to prevent accidental cascade deletion.
    Use force=True to explicitly allow cascade deletion.
    """
    
    try:
        # Find the IESource
        ie_query = select(IESource).where(
            IESource.trial_id == form.trial_id,
            IESource.version_id == form.version_id
        )
        ie_result = await db.execute(ie_query)
        ie_source = ie_result.scalar_one_or_none()
        
        if ie_source is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"IESource not found for trial {form.trial_id} version {form.version_id}"
            )
        
        ie_source_id = ie_source.id
        
        # Check if any MyPreScreening records reference this IESource
        prescreening_count_query = select(func.count()).select_from(MyPreScreening).where(
            MyPreScreening.trial_id_ie_source == ie_source_id
        )
        prescreening_count_result = await db.execute(prescreening_count_query)
        prescreening_count = prescreening_count_result.scalar()
        
        if prescreening_count > 0 and not form.force:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Cannot delete IESource: {prescreening_count} prescreening(s) reference this IESource. "
                    f"Deleting will cascade delete all prescreenings and their related data (smart match, etc.). "
                    f"Set force=true to explicitly allow cascade deletion."
                )
            )
        
        # If we get here, either no prescreenings exist OR force=True
        
        # Delete IESource (will cascade to MyPreScreening if FK exists)
        # Note: In the new schema, MyPreScreening has ondelete="CASCADE" for trial_id_ie_source
        # So deleting IESource will automatically cascade delete all dependent records
        await db.delete(ie_source)
        await db.commit()
        
        response_data = {
            "deleted_ie_source": {
                "trial_id": form.trial_id,
                "version_id": form.version_id,
                "id": ie_source_id
            },
            "cascade_info": {
                "prescreenings_deleted": prescreening_count if form.force else 0,
                "cascade_occurred": prescreening_count > 0
            }
        }
        
        message = f"Successfully deleted IESource for trial {form.trial_id} version {form.version_id}"
        if prescreening_count > 0:
            message += f" (cascade deleted {prescreening_count} prescreening(s))"
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=message,
            data=response_data
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting IESource: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error occurred: {str(dbe)}"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error deleting IESource: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred: {str(e)}"
        )


async def handler(form: DeleteIESourceForm, db: DBSession):
    """
    Delete an IESource by trial_id and version_id.
    
    **CASCADE WARNING:**
    If prescreenings reference this IESource, they will be cascade deleted along with
    all their related data (smart match results, etc.). Use force=True to explicitly allow this.
    
    **Safe Mode (force=False, default):**
    - Checks if prescreenings exist
    - Prevents deletion if references found
    - Returns 409 Conflict error
    
    **Force Mode (force=True):**
    - Allows deletion even if prescreenings exist
    - Cascade deletes all dependent records
    - Use with caution!
    """
    return await delete_ie_source(form, db)


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test safe deletion (will fail if prescreenings exist)
    request_safe = DeleteIESourceForm(
        user_id=47,
        trial_id="NCT00001159",
        version_id=1,
        force=False  # Safe mode
    )
    
    result = test_handler(handler, request_safe, stage='dev')
    print("Safe delete result:", result)
    
    # Test force deletion (will cascade delete prescreenings)
    request_force = DeleteIESourceForm(
        user_id=47,
        trial_id="NCT00001159",
        version_id=1,
        force=True  # Force mode - dangerous!
    )
    
    # Uncomment to test force deletion
    # result_force = test_handler(handler, request_force, stage='dev')
    # print("Force delete result:", result_force)
