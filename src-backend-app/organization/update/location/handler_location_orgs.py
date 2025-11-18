import logging
from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional, Union
from sqlalchemy import select, update, and_, or_, delete, func, text
import traceback
from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.utils_site_curation import update_site_locations_without_approval
from common.sqlalchemy_models.user.org import  Organization

logger = logging.getLogger(__name__)


class OrgLocationItem(BaseModel):
    """Individual organization location update item"""
    org_id: int = Field(..., description="Organization ID to update location")
    address: Optional[str] = Field(None, description="Street address")
    address2: Optional[str] = Field(None, description="Address line 2")
    city: Optional[str] = Field(None, description="City")
    state: Optional[str] = Field(None, description="State/Province")
    zip: Optional[str] = Field(None, description="ZIP/Postal code")
    country: Optional[str] = Field(None, description="Country")
    latitude: Optional[float] = Field(None, ge=-90, le=90, description="Latitude (-90 to 90)")
    longitude: Optional[float] = Field(None, ge=-180, le=180, description="Longitude (-180 to 180)")

    model_config = {
        "json_schema_extra": {
            "example": {
                "org_id": 2,
                "address": "123 Medical Center Drive",
                "address2": "Suite 100",
                "city": "New York",
                "state": "NY",
                "zip": "10001",
                "country": "USA",
                "latitude": 40.7128,
                "longitude": -74.0060,
            }
        }
    }


class NoApproveLocationOrgsForm(BaseModel):
    """Request model for updating organization locations and coordinates without approval"""
    org_locations: List[OrgLocationItem] = Field(..., description="List of organizations to update location and optionally coordinates with their new data")
    reason: str = Field(..., description="Reason for location update")
    user_id: Optional[int] = Field(None, description="ID of the user performing the location update")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "org_locations": [
                    {
                        "org_id": 2,
                        "address": "123 Medical Center Drive",
                        "address2": "Suite 100",
                        "city": "New York",
                        "state": "NY",
                        "zip": "10001",
                        "country": "USA",
                        "latitude": 40.7128,
                        "longitude": -74.0060,
                    },
                    {
                        "org_id": 3,
                        "address": "456 Hospital Ave",
                        "city": "Boston",
                        "state": "MA",
                        "zip": "02101",
                        "country": "USA",
                        "latitude": 42.3601,
                        "longitude": -71.0589,
                    }
                ],
                "reason": "Admin location update - address corrections",
                "user_id": 123
            }
        }
    }

async def update_org_locations_without_approval(
    db,
    org_locations: List[Dict[str, Union[int, str, None]]], 
    reason: str = "Location updated", 
    updated_by: int = None
) -> Dict[str, Any]:
    """
    Update location and coordinates for multiple organizations immediately without approval workflow.
    
    Args:
        db: Database session
        org_locations: List of dictionaries with org_id and location data (address, city, state, zip, country, latitude, longitude)
        reason: Reason for location update
        updated_by: User ID performing the update
        
    Returns:
        dict: Result dictionary with success status, successful_updates, failed_updates, and totals
    """
    try:
        successful_updates = []
        failed_updates = []
        
        for org_location_item in org_locations:
            try:
                org_id = org_location_item.get("org_id")
                
                if not org_id:
                    failed_updates.append({
                        "org_id": org_id,
                        "location_data": org_location_item,
                        "error": "Missing org_id"
                    })
                    continue
                
                # Find the organization
                org_query = select(Organization).where(Organization.id == org_id)
                org_result = await db.execute(org_query)
                org = org_result.scalar_one_or_none()
                
                if not org:
                    failed_updates.append({
                        "org_id": org_id,
                        "location_data": org_location_item,
                        "error": f"Organization with ID {org_id} not found"
                    })
                    continue
                profile_id = org.profile_id

                # Extract location fields (including None values)
                address = org_location_item.get("address")
                address2 = org_location_item.get("address2")
                city = org_location_item.get("city")
                state = org_location_item.get("state")
                zip = org_location_item.get("zip")
                country = org_location_item.get("country")
                
                # Extract coordinate fields if updating coordinates
                latitude = org_location_item.get("latitude")
                longitude = org_location_item.get("longitude")
                # Build the update statement
                update_values = {
                    "address1": address,
                    "address2": address2,
                    "city": city,
                    "state": state,
                    "postal_code": zip,
                    "country": country,
                    "latitude": latitude,
                    "longitude": longitude
                }
                update_stmt = (
                    update(Organization)
                    .where(Organization.id == org_id)
                    .values(**update_values)
                )
                await db.execute(update_stmt)
                successful_updates.append({
                    "org_id": org_id,
                    "location_data": org_location_item
                })
            except Exception as inner_e:
                failed_updates.append({
                    "org_id": org_location_item.get("org_id"),
                    "location_data": org_location_item,
                    "error": str(inner_e)
                })
        
        return {
            "success": len(successful_updates) > 0,
            "successful_updates": successful_updates,
            "failed_updates": failed_updates,
            "total_requested": len(org_locations),
            "total_successful": len(successful_updates),
            "total_failed": len(failed_updates)
        }
        
    except Exception as e:
        logger.error(f"Error updating organization locations: {str(e)}")
        return {
            "success": False,
            "error": f"Database error: {str(e)}"
        }

async def handler(form: NoApproveLocationOrgsForm, db: DBSession):
    """Update organization locations and coordinates immediately without approval workflow"""
    try:
        # Convert OrgLocationItem objects to dictionaries for the utility function
        org_locations_dict = [
            {
                "org_id": item.org_id,
                "address": item.address,
                "address2": item.address2,
                "city": item.city,
                "state": item.state,
                "zip": item.zip,
                "country": item.country,
                "latitude": item.latitude,
                "longitude": item.longitude,
            }
            for item in form.org_locations
        ]
        
        # Call the enhanced utility function with coordinate support
        result = await update_org_locations_without_approval(
            db=db,
            org_locations=org_locations_dict,
            reason=form.reason,
            updated_by=form.user_id
        )
        
        if result["success"]:
            await db.commit()
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Organization locations and coordinates updated successfully",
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
                message=result.get("error", "Failed to update organization locations and coordinates"),
                data={
                    "failed_updates": result.get("failed_updates", []),
                    "total_requested": result.get("total_requested", len(form.org_locations)),
                    "total_failed": result.get("total_failed", len(form.org_locations))
                }
            )
            
    except Exception as e:
        await db.rollback()
        logger.error(f"Organization location update failed: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error updating organization locations and coordinates: {str(e)}",
            data=None
        )



if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = NoApproveLocationOrgsForm(
        org_locations=[
            {
                "org_id": 917,
                "address": "456 Updated Medical Drive",
                "city": "temp City",
                "state": "CA",
                "zip": "90210",
                "country": "United States",
                "latitude": 34.0522,
                "longitude": -118.2437,
            }
        ],
        reason="Test immediate location and coordinates update",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print("Location and coordinates update result:")
    print(result)