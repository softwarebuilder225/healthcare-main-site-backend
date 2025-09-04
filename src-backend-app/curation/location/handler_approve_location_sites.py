import logging
from pydantic import BaseModel, Field
from typing import List, Optional
from sqlalchemy import select, update, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation
from common.sqlalchemy_models.sites.curation import (
    SiteCurationLocation, SiteCurationCoordinates, CurationVerificationStatus, SiteCurationMaster, CurationStatus
)

logger = logging.getLogger(__name__)


class ApproveLocationSitesForm(BaseModel):
    """Request model for approving site location updates"""
    kitsa_ids: List[str] = Field(..., description="List of Kitsa IDs to approve for location update")
    user_id: Optional[int] = Field(None, description="ID of the user approving the location updates")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_ids": ["KS-12345678", "KS-87654321", "KS-11111111"],
                "user_id": 123
            }
        }
    }


async def handler(form: ApproveLocationSitesForm, db: DBSession):
    """Approve pending site location and coordinates updates"""
    try:
        successful_approvals = []
        failed_approvals = []
        
        for kitsa_id in form.kitsa_ids:
            try:
                # Step 1: Find the pending location record
                pending_location_query = select(SiteCurationLocation).where(
                    and_(
                        SiteCurationLocation.kitsa_id == kitsa_id,
                        SiteCurationLocation.status == CurationVerificationStatus.PENDING
                    )
                )
                pending_location_result = await db.execute(pending_location_query)
                pending_location_record = pending_location_result.scalar_one_or_none()
                
                # Step 1.5: Find the pending coordinates record (if any)
                pending_coordinates_query = select(SiteCurationCoordinates).where(
                    and_(
                        SiteCurationCoordinates.kitsa_id == kitsa_id,
                        SiteCurationCoordinates.status == CurationVerificationStatus.PENDING
                    )
                )
                pending_coordinates_result = await db.execute(pending_coordinates_query)
                pending_coordinates_record = pending_coordinates_result.scalar_one_or_none()
                
                if not pending_location_record:
                    failed_approvals.append({
                        "kitsa_id": kitsa_id,
                        "error": f"No pending location update found for {kitsa_id}"
                    })
                    continue
                
                # Step 2: Find the associated site
                site_query = select(KitsaSite).where(KitsaSite.kitsa_id == kitsa_id)
                site_result = await db.execute(site_query)
                site = site_result.scalar_one_or_none()
                
                if not site:
                    failed_approvals.append({
                        "kitsa_id": kitsa_id,
                        "error": f"Site with Kitsa ID {kitsa_id} not found"
                    })
                    continue
                
                # Step 3: Set existing SiteCurationLocation records to is_current = False
                update_location_stmt = (
                    update(SiteCurationLocation)
                    .where(
                        and_(
                            SiteCurationLocation.kitsa_id == kitsa_id,
                            SiteCurationLocation.is_current == True
                        )
                    )
                    .values(is_current=False)
                )
                await db.execute(update_location_stmt)
                
                # Step 4: Update the pending location record to be current and approved
                update_pending_location_stmt = (
                    update(SiteCurationLocation)
                    .where(SiteCurationLocation.id == pending_location_record.id)
                    .values(
                        is_current=True,
                        status=CurationVerificationStatus.APPROVED
                    )
                )
                await db.execute(update_pending_location_stmt)
                
                # Step 4.5: If there's a pending coordinates record, approve it too
                coordinates_data = None
                if pending_coordinates_record:
                    # Set existing SiteCurationCoordinates records to is_current = False
                    update_coordinates_stmt = (
                        update(SiteCurationCoordinates)
                        .where(
                            and_(
                                SiteCurationCoordinates.kitsa_id == kitsa_id,
                                SiteCurationCoordinates.is_current == True
                            )
                        )
                        .values(is_current=False)
                    )
                    await db.execute(update_coordinates_stmt)
                    
                    # Update the pending coordinates record to be current and approved
                    update_pending_coordinates_stmt = (
                        update(SiteCurationCoordinates)
                        .where(SiteCurationCoordinates.id == pending_coordinates_record.id)
                        .values(
                            is_current=True,
                            status=CurationVerificationStatus.APPROVED
                        )
                    )
                    await db.execute(update_pending_coordinates_stmt)
                    
                    coordinates_data = {
                        "latitude": float(pending_coordinates_record.latitude),
                        "longitude": float(pending_coordinates_record.longitude),
                        "coordinate_source": pending_coordinates_record.coordinate_source
                    }
                
                # Step 5: Update the site location in KitsaSiteNameLocation
                # Update all fields from the pending record (including None values)
                update_values = {
                    "address": pending_location_record.address,
                    "address2": pending_location_record.address2,
                    "city": pending_location_record.city,
                    "state": pending_location_record.state,
                    "zip": pending_location_record.zip,
                    "country": pending_location_record.country
                }
                
                # Add coordinates if they were updated
                if pending_coordinates_record:
                    update_values["latitude"] = pending_coordinates_record.latitude
                    update_values["longitude"] = pending_coordinates_record.longitude
                
                update_site_location_stmt = (
                    update(KitsaSiteNameLocation)
                    .where(KitsaSiteNameLocation.site_id == site.id)
                    .values(**update_values)
                )
                await db.execute(update_site_location_stmt)

                # Step 6: Update SiteCurationMaster action_type to UPDATED
                update_master_stmt = (
                    update(SiteCurationMaster)
                    .where(SiteCurationMaster.kitsa_id == kitsa_id)
                    .values(action_type=CurationStatus.UPDATED)
                )
                await db.execute(update_master_stmt)
                
                approval_data = {
                    "kitsa_id": kitsa_id,
                    "site_id": site.id,
                    "profile_id": site.profile_id,
                    "updated_location": {
                        "address": pending_location_record.address,
                        "address2": pending_location_record.address2,
                        "city": pending_location_record.city,
                        "state": pending_location_record.state,
                        "zip": pending_location_record.zip,
                        "country": pending_location_record.country
                    }
                }
                
                if coordinates_data:
                    approval_data["updated_coordinates"] = coordinates_data
                
                successful_approvals.append(approval_data)
                
                logger.info(f"Successfully approved location and coordinates update for site {site.id} (kitsa_id: {kitsa_id}) by user {form.user_id}")
                
            except Exception as e:
                failed_approvals.append({
                    "kitsa_id": kitsa_id,
                    "error": f"Error processing {kitsa_id}: {str(e)}"
                })
                logger.error(f"Error approving location update for {kitsa_id}: {str(e)}")
        
        # Commit all successful changes
        if successful_approvals:
            await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS if successful_approvals else ResponseStatus.ERROR,
            message=f"Approved {len(successful_approvals)} site location and coordinates updates, {len(failed_approvals)} failed",
            data={
                "successful_approvals": successful_approvals,
                "failed_approvals": failed_approvals,
                "total_requested": len(form.kitsa_ids),
                "total_successful": len(successful_approvals),
                "total_failed": len(failed_approvals)
            }
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error approving site location and coordinates updates: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error approving site location and coordinates updates: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = ApproveLocationSitesForm(
        kitsa_ids=["KS-33429429"],
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)