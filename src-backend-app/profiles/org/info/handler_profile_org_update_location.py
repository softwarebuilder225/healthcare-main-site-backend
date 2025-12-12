import logging
from pydantic import BaseModel, Field
from typing import Optional
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import update
from decimal import Decimal

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin

# Set up logging
logger = logging.getLogger(__name__)

# Define update request model
class UpdateOrgLocationForm(BaseModel):
    """Organization location update request model"""
    address1    : Optional[str] = Field(None, max_length=255, description="Address line 1")
    address2    : Optional[str] = Field(None, max_length=255, description="Address line 2")
    city        : Optional[str] = Field(None, max_length=100, description="City")
    state       : Optional[str] = Field(None, max_length=100, description="State/Province")
    postal_code : Optional[str] = Field(None, max_length=20, description="Postal/ZIP code")
    country     : Optional[str] = Field(None, max_length=100, description="Country")
    latitude    : Optional[float] = Field(None, ge=-90, le=90, description="Latitude (-90 to 90)")
    longitude   : Optional[float] = Field(None, ge=-180, le=180, description="Longitude (-180 to 180)")
    
    # System fields - will be set by the route handler
    user_id         : Optional[int] = Field(None, description="User ID making the request - Added by system")
    profile_id      : Optional[str] = Field(None, description="Profile ID - Added by system")
    active_org_id   : Optional[int] = Field(None, description="Active organization ID - Added by system")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "address1": "123 Medical Center Drive",
                "address2": "Suite 100",
                "city": "New York",
                "state": "NY",
                "postal_code": "10001",
                "country": "USA",
                "latitude": 40.7128,
                "longitude": -74.0060
            }
        }
    }


async def handler(location_data: UpdateOrgLocationForm, db: DBSession):
    """
    Update location information for an organization.
    Organization admins/superadmins can update their own organization.
    Kitsa admins/superadmins can update any organization.
    """
    try:
        user_id = location_data.user_id
        active_org_id = location_data.active_org_id
        profile_id = location_data.profile_id

        # 1. Check if the org exists
        org_query = select(Organization).where(Organization.profile_id == profile_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Profile with ID {profile_id} not found",
                data=None
            )

        # 2. Check if user is a Kitsa admin/superadmin (they can update any organization)
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(user_id, db)
        
        if not is_kitsa_admin_superadmin:
            # Check if the user's active org matches the target organization
            if active_org_id != org.id:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Organization does not have access to Organization profile with ID {profile_id}",
                    data=None
                )

            # Check user permissions - must be admin/superadmin of the organization
            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
            
            if not has_permission:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="You don't have permission to update organization location information. Organization admin or superadmin role required.",
                    data=None
                )

        # 3. Prepare update data - only include fields that are provided
        update_data = {}
        
        if location_data.address1 is not None:
            update_data['address1'] = location_data.address1
        if location_data.address2 is not None:
            update_data['address2'] = location_data.address2
        if location_data.city is not None:
            update_data['city'] = location_data.city
        if location_data.state is not None:
            update_data['state'] = location_data.state
        if location_data.postal_code is not None:
            update_data['postal_code'] = location_data.postal_code
        if location_data.country is not None:
            update_data['country'] = location_data.country
        if location_data.latitude is not None:
            update_data['latitude'] = Decimal(str(location_data.latitude))
        if location_data.longitude is not None:
            update_data['longitude'] = Decimal(str(location_data.longitude))

        # If there's nothing to update, return early
        if not update_data:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No location data provided to update",
                data={"org_id": org.id}
            )

        # 4. Update organization location fields
        update_stmt = update(Organization).where(Organization.id == org.id).values(**update_data)
        await db.execute(update_stmt)
        await db.commit()

        # 5. Fetch the updated organization to return in response
        updated_org_query = select(Organization).where(Organization.id == org.id)
        updated_org_result = await db.execute(updated_org_query)
        updated_org = updated_org_result.scalars().first()

        # 6. Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization location information updated successfully",
            data={
                "org_id": org.id,
                "location": {
                    "address1": updated_org.address1,
                    "address2": updated_org.address2,
                    "city": updated_org.city,
                    "state": updated_org.state,
                    "postal_code": updated_org.postal_code,
                    "country": updated_org.country,
                    "latitude": float(updated_org.latitude) if updated_org.latitude else None,
                    "longitude": float(updated_org.longitude) if updated_org.longitude else None
                }
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating organization location: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while updating organization location information",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error updating organization location: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred while updating organization location information",
            data=None
        )



if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = UpdateOrgLocationForm(
        user_id=43,
        profile_id="example-org",
        active_org_id=1,
        address1="456 Updated Medical Drive",
        address2="Building B",
        city="Los Angeles",
        state="CA",
        postal_code="90210",
        country="United States",
        latitude=34.0522,
        longitude=-118.2437
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)