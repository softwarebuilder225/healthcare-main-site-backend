import logging
from pydantic import BaseModel, Field
from typing import Optional, List, Literal
from sqlalchemy import select, and_, update, func
from enum import Enum

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMaster,
    SiteCurationName, 
    SiteCurationLocation, 
    SiteCurationCoordinates, 
    SiteCurationVisibility,
    SiteCurationMerge,
    CurationVerificationStatus
)

logger = logging.getLogger(__name__)

class OperationType(str, Enum):
    """Enum for curation operation types"""
    DELETE = "delete"
    RENAME = "rename"
    LOCATION = "location"
    COORDINATES = "coordinates"
    MERGE = "merge"

class RejectionItem(BaseModel):
    """Individual rejection item without reason"""
    kitsa_id: str = Field(..., description="Kitsa ID of the site")
    operation_type: OperationType = Field(..., description="Type of curation operation to reject")

class RejectCurationForm(BaseModel):
    """Request model for rejecting one or more curation operations"""
    
    rejections: List[RejectionItem] = Field(..., description="List of curations to reject")
    rejection_reason: Optional[str] = Field(None, description="Global reason for all rejections")
    user_id: Optional[int] = Field(None, description="ID of user performing the rejection")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "rejections": [
                    {
                        "kitsa_id": "KS-99CBF696",
                        "operation_type": "coordinates"
                    },
                    {
                        "kitsa_id": "KS-BBE207C0",
                        "operation_type": "rename"
                    }
                ],
                "rejection_reason": "Data quality issues identified during review"
            }
        }
    }

class RejectionResult(BaseModel):
    """Result model for individual rejection operations"""
    kitsa_id: str
    operation_type: str
    success: bool
    message: str
    records_updated: int = 0

async def handler(form: RejectCurationForm, db: DBSession):
    """Reject one or more curation operations by marking them as REJECTED"""
    
    try:
        results = []
        total_updated = 0
        
        # Map operation types to their corresponding tables
        table_mapping = {
            OperationType.DELETE: SiteCurationVisibility,
            OperationType.RENAME: SiteCurationName,
            OperationType.LOCATION: SiteCurationLocation,
            OperationType.COORDINATES: SiteCurationCoordinates,
            OperationType.MERGE: SiteCurationMerge
        }
        
        # Process each rejection
        for rejection in form.rejections:
            try:
                curation_table = table_mapping[rejection.operation_type]
                
                # Build the update query
                update_query = (
                    update(curation_table)
                    .where(
                        and_(
                            curation_table.kitsa_id == rejection.kitsa_id,
                            curation_table.status == CurationVerificationStatus.PENDING
                        )
                    )
                    .values(
                        status=CurationVerificationStatus.REJECTED,
                        change_reason=form.rejection_reason,
                        updated_at=func.now()
                    )
                )
                
                # Execute the update
                result = await db.execute(update_query)
                records_updated = result.rowcount
                total_updated += records_updated
                
                if records_updated == 0:
                    results.append(RejectionResult(
                        kitsa_id=rejection.kitsa_id,
                        operation_type=rejection.operation_type.value,
                        success=False,
                        message=f"No pending {rejection.operation_type} curation found",
                        records_updated=0
                    ))
                else:
                    results.append(RejectionResult(
                        kitsa_id=rejection.kitsa_id,
                        operation_type=rejection.operation_type.value,
                        success=True,
                        message=f"Successfully rejected {rejection.operation_type} curation",
                        records_updated=records_updated
                    ))
                    
            except Exception as e:
                results.append(RejectionResult(
                    kitsa_id=rejection.kitsa_id,
                    operation_type=rejection.operation_type.value,
                    success=False,
                    message=f"Error: {str(e)}",
                    records_updated=0
                ))
        
        # Commit all changes
        await db.commit()
        
        # Calculate summary
        successful_rejections = [r for r in results if r.success]
        failed_rejections = [r for r in results if not r.success]
        
        logger.info(f"Rejection completed: {len(successful_rejections)} successful, {len(failed_rejections)} failed, {total_updated} total records updated")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Rejection completed: {len(successful_rejections)} successful, {len(failed_rejections)} failed",
            data={
                "total_processed": len(form.rejections),
                "successful_rejections": len(successful_rejections),
                "failed_rejections": len(failed_rejections),
                "total_records_updated": total_updated,
                "results": [r.model_dump() for r in results],
                "rejection_reason": form.rejection_reason
            }
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error in rejection: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error in rejection: {str(e)}",
            data=None
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test rejection with multiple items
    request_data = {
        "rejections": [
            {
                "kitsa_id": "KS-5AAF4E4D",
                "operation_type": "merge"
            },
            {
                "kitsa_id": "KS-840DD717",
                "operation_type": "merge"
            }
        ],
        "rejection_reason": "Data quality issues identified during review"
    }
    
    # Convert dict to Pydantic model
    form_data = RejectCurationForm(**request_data)
    
    result = test_handler(handler, form_data, stage='dev')
    print(result)
