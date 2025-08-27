import logging
from pydantic import BaseModel, Field
from typing import List, Optional
from sqlalchemy import select, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite
from common.sqlalchemy_models.sites.curation import (
    SiteCurationLocation, CurationVerificationStatus
)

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

    model_config = {
        "json_schema_extra": {
            "example": {
                "site_id": 1001,
                "address": "123 Medical Center Drive",
                "address2": "Suite 100",
                "city": "New York",
                "state": "NY",
                "zip": "10001",
                "country": "USA"
            }
        }
    }


class SubmitLocationSitesForm(BaseModel):
    """Request model for submitting sites for location update"""
    site_locations: List[SiteLocationItem] = Field(..., description="List of sites to update location with their new location data")
    reason: str = Field(..., description="Reason for location update")
    user_id: Optional[int] = Field(None, description="ID of the user submitting the location update")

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
                        "country": "USA"
                    },
                    {
                        "site_id": 1002,
                        "address": "456 Hospital Ave",
                        "city": "Boston",
                        "state": "MA",
                        "zip": "02101",
                        "country": "USA"
                    }
                ],
                "reason": "Address corrections from official records",
                "user_id": 123
            }
        }
    }


async def handler(form: SubmitLocationSitesForm, db: DBSession):
    """Submit sites for location update review"""
    try:
        successful_submissions = []
        failed_submissions = []
        
        for site_location in form.site_locations:
            try:
                site_id = site_location.site_id
                
                # Step 1: Find the site and get its kitsa_id
                site_query = select(KitsaSite).where(KitsaSite.id == site_id)
                site_result = await db.execute(site_query)
                site = site_result.scalar_one_or_none()
                
                if not site:
                    failed_submissions.append({
                        "site_id": site_id,
                        "location_data": site_location.model_dump(exclude={"site_id"}),
                        "error": f"Site with ID {site_id} not found"
                    })
                    continue
                
                kitsa_id = site.kitsa_id
                
                # Step 2: Check if there are any existing pending records for this kitsa_id
                pending_query = select(SiteCurationLocation).where(
                    and_(
                        SiteCurationLocation.kitsa_id == kitsa_id,
                        SiteCurationLocation.status == CurationVerificationStatus.PENDING
                    )
                )
                pending_result = await db.execute(pending_query)
                existing_pending = pending_result.scalar_one_or_none()
                
                if existing_pending:
                    failed_submissions.append({
                        "site_id": site_id,
                        "kitsa_id": kitsa_id,
                        "location_data": site_location.model_dump(exclude={"site_id"}),
                        "error": f"Site {kitsa_id} already has pending location curation changes"
                    })
                    continue
                
                # Step 3: Add new SiteCurationLocation record with PENDING status
                new_location_record = SiteCurationLocation(
                    kitsa_id=kitsa_id,
                    address=site_location.address,
                    address2=site_location.address2,
                    city=site_location.city,
                    state=site_location.state,
                    zip=site_location.zip,
                    country=site_location.country,
                    is_current=False,
                    change_reason=form.reason,
                    status=CurationVerificationStatus.PENDING
                )
                db.add(new_location_record)
                
                successful_submissions.append({
                    "site_id": site_id,
                    "kitsa_id": kitsa_id,
                    "profile_id": site.profile_id,
                    "location_data": {
                        "address": site_location.address,
                        "address2": site_location.address2,
                        "city": site_location.city,
                        "state": site_location.state,
                        "zip": site_location.zip,
                        "country": site_location.country
                    }
                })
                
                logger.info(f"Successfully submitted site {site_id} (kitsa_id: {kitsa_id}) for location update by user {form.user_id}")
                
            except Exception as e:
                failed_submissions.append({
                    "site_id": site_location.site_id,
                    "location_data": site_location.model_dump(exclude={"site_id"}),
                    "error": f"Error processing site {site_location.site_id}: {str(e)}"
                })
                logger.error(f"Error submitting site {site_location.site_id} for location update: {str(e)}")
        
        # Commit all successful changes
        if successful_submissions:
            await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS if successful_submissions else ResponseStatus.ERROR,
            message=f"Submitted {len(successful_submissions)} sites for location update, {len(failed_submissions)} failed",
            data={
                "successful_submissions": successful_submissions,
                "failed_submissions": failed_submissions,
                "total_requested": len(form.site_locations),
                "total_successful": len(successful_submissions),
                "total_failed": len(failed_submissions)
            }
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error submitting sites for location update: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error submitting sites for location update: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = SubmitLocationSitesForm(
        site_locations=[
            {
                "site_id": 18,
                "address": "123 Test Street",
                "city": "Test City",
                "state": "CA",
                "zip": "90210",
                "country": "USA"
            }
        ],
        reason="Test location submission",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)