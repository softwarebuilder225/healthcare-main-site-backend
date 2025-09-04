import logging
from pydantic import BaseModel, Field
from typing import List, Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.utils_site_curation import update_site_locations_without_approval

logger = logging.getLogger(__name__)


class SiteLocationItem(BaseModel):
    """Individual site location update item"""
    site_id: int = Field(..., description="Site ID to update location")
    address: Optional[str] = Field(None, description="Street address")
    address2: Optional[str] = Field(None, description="Address line 2")
    city: Optional[str] = Field(None, description="City")
    state: Optional[str] = Field(None, description="State/Province")
    zip: Optional[str] = Field(None, description="ZIP/Postal code")
    country: Optional[str] = Field(None, description="Country")
    latitude: Optional[float] = Field(None, ge=-90, le=90, description="Latitude (-90 to 90)")
    longitude: Optional[float] = Field(None, ge=-180, le=180, description="Longitude (-180 to 180)")
    coordinate_source: Optional[str] = Field("manual", description="Source of coordinates (manual, geocoded, ctgov)")

    model_config = {
        "json_schema_extra": {
            "example": {
                "site_id": 1001,
                "address": "123 Medical Center Drive",
                "address2": "Suite 100",
                "city": "New York",
                "state": "NY",
                "zip": "10001",
                "country": "USA",
                "latitude": 40.7128,
                "longitude": -74.0060,
                "coordinate_source": "geocoded"
            }
        }
    }


class NoApproveLocationSitesForm(BaseModel):
    """Request model for updating site locations and coordinates without approval"""
    site_locations: List[SiteLocationItem] = Field(..., description="List of sites to update location and optionally coordinates with their new data")
    reason: str = Field(..., description="Reason for location update")
    user_id: Optional[int] = Field(None, description="ID of the user performing the location update")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "site_locations": [
                    {
                        "site_id": 1001,
                        "address": "123 Medical Center Drive",
                        "address2": "Suite 100",
                        "city": "New York",
                        "state": "NY",
                        "zip": "10001",
                        "country": "USA",
                        "latitude": 40.7128,
                        "longitude": -74.0060,
                        "coordinate_source": "geocoded"
                    },
                    {
                        "site_id": 1002,
                        "address": "456 Hospital Ave",
                        "city": "Boston",
                        "state": "MA",
                        "zip": "02101",
                        "country": "USA",
                        "latitude": 42.3601,
                        "longitude": -71.0589,
                        "coordinate_source": "geocoded"
                    }
                ],
                "reason": "Admin location update - address corrections",
                "user_id": 123
            }
        }
    }


async def handler(form: NoApproveLocationSitesForm, db: DBSession):
    """Update site locations and coordinates immediately without approval workflow"""
    try:
        # Convert SiteLocationItem objects to dictionaries for the utility function
        site_locations_dict = [
            {
                "site_id": item.site_id,
                "address": item.address,
                "address2": item.address2,
                "city": item.city,
                "state": item.state,
                "zip": item.zip,
                "country": item.country,
                "latitude": item.latitude,
                "longitude": item.longitude,
                "coordinate_source": item.coordinate_source
            }
            for item in form.site_locations
        ]
        
        # Call the enhanced utility function with coordinate support
        result = await update_site_locations_without_approval(
            db=db,
            site_locations=site_locations_dict,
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
                message=result.get("error", "Failed to update site locations and coordinates"),
                data={
                    "failed_updates": result.get("failed_updates", []),
                    "total_requested": result.get("total_requested", len(form.site_locations)),
                    "total_failed": result.get("total_failed", len(form.site_locations))
                }
            )
            
    except Exception as e:
        await db.rollback()
        logger.error(f"Error in no-approval site location and coordinates update handler: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error updating site locations and coordinates: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = NoApproveLocationSitesForm(
        site_locations=[
            {
                "site_id": 25,
                "address": "123 Updated Medical Drive",
                "city": "Updated City",
                "state": "CA",
                "zip": "90210",
                "country": "United States",
                "latitude": 34.0522,
                "longitude": -118.2437,
                "coordinate_source": "geocoded"
            }
        ],
        reason="Test immediate location and coordinates update",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print("Location and coordinates update result:")
    print(result)