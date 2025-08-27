import logging
from pydantic import BaseModel, Field
from typing import List, Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.utils_site_curation import update_site_coordinates_without_approval

logger = logging.getLogger(__name__)


class SiteCoordinatesItem(BaseModel):
    """Individual site coordinates update item"""
    site_id: int = Field(..., description="Site ID to update coordinates")
    latitude: float = Field(..., ge=-90, le=90, description="Latitude (-90 to 90)")
    longitude: float = Field(..., ge=-180, le=180, description="Longitude (-180 to 180)")
    coordinate_source: Optional[str] = Field("manual", description="Source of coordinates (manual, geocoded, ctgov)")

    model_config = {
        "json_schema_extra": {
            "example": {
                "site_id": 1001,
                "latitude": 40.7128,
                "longitude": -74.0060,
                "coordinate_source": "geocoded"
            }
        }
    }


class NoApproveCoordinatesSitesForm(BaseModel):
    """Request model for updating site coordinates without approval"""
    site_coordinates: List[SiteCoordinatesItem] = Field(..., description="List of sites to update coordinates with their new coordinate data")
    reason: str = Field(..., description="Reason for coordinates update")
    user_id: Optional[int] = Field(None, description="ID of the user performing the coordinates update")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "site_coordinates": [
                    {
                        "site_id": 1001,
                        "latitude": 40.7128,
                        "longitude": -74.0060,
                        "coordinate_source": "geocoded"
                    },
                    {
                        "site_id": 1002,
                        "latitude": 42.3601,
                        "longitude": -71.0589,
                        "coordinate_source": "manual"
                    }
                ],
                "reason": "Admin coordinates update - geocoding corrections",
                "user_id": 123
            }
        }
    }


async def handler(form: NoApproveCoordinatesSitesForm, db: DBSession):
    """Update site coordinates immediately without approval workflow"""
    try:
        # Convert SiteCoordinatesItem objects to dictionaries for the utility function
        site_coordinates_dict = [
            {
                "site_id": item.site_id,
                "latitude": item.latitude,
                "longitude": item.longitude,
                "coordinate_source": item.coordinate_source
            }
            for item in form.site_coordinates
        ]
        
        # Call the utility function
        result = await update_site_coordinates_without_approval(
            db=db,
            site_coordinates=site_coordinates_dict,
            reason=form.reason,
            updated_by=form.user_id
        )
        
        if result["success"]:
            await db.commit()
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=result["message"],
                data={
                    "successful_updates": result["successful_updates"],
                    "failed_updates": result["failed_updates"],
                    "total_requested": result["total_requested"],
                    "total_successful": result["total_successful"],
                    "total_failed": result["total_failed"]
                }
            )
        else:
            await db.rollback()
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=result.get("error", "Failed to update site coordinates"),
                data={
                    "failed_updates": result.get("failed_updates", []),
                    "total_requested": result.get("total_requested", len(form.site_coordinates)),
                    "total_failed": result.get("total_failed", len(form.site_coordinates))
                }
            )
            
    except Exception as e:
        await db.rollback()
        logger.error(f"Error in no-approval site coordinates update handler: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error updating site coordinates: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = NoApproveCoordinatesSitesForm(
        site_coordinates=[
            {
                "site_id": 18,
                "latitude": 34.0522,
                "longitude": -118.2437,
                "coordinate_source": "geocoded"
            }
        ],
        reason="Test immediate coordinates update",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print("Coordinates update result:")
    print(result)