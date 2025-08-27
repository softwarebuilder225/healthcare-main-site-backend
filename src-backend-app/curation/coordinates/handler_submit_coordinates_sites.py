import logging
from pydantic import BaseModel, Field
from typing import List, Optional
from sqlalchemy import select, and_
from decimal import Decimal

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite
from common.sqlalchemy_models.sites.curation import (
    SiteCurationCoordinates, CurationVerificationStatus
)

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


class SubmitCoordinatesSitesForm(BaseModel):
    """Request model for submitting sites for coordinates update"""
    site_coordinates: List[SiteCoordinatesItem] = Field(..., description="List of sites to update coordinates with their new coordinate data")
    reason: str = Field(..., description="Reason for coordinates update")
    user_id: Optional[int] = Field(None, description="ID of the user submitting the coordinates update")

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
                "reason": "Coordinates correction from geocoding service",
                "user_id": 123
            }
        }
    }


async def handler(form: SubmitCoordinatesSitesForm, db: DBSession):
    """Submit sites for coordinates update review"""
    try:
        successful_submissions = []
        failed_submissions = []
        
        for site_coordinates in form.site_coordinates:
            try:
                site_id = site_coordinates.site_id
                
                # Step 1: Find the site and get its kitsa_id
                site_query = select(KitsaSite).where(KitsaSite.id == site_id)
                site_result = await db.execute(site_query)
                site = site_result.scalar_one_or_none()
                
                if not site:
                    failed_submissions.append({
                        "site_id": site_id,
                        "coordinates": site_coordinates.model_dump(exclude={"site_id"}),
                        "error": f"Site with ID {site_id} not found"
                    })
                    continue
                
                kitsa_id = site.kitsa_id
                
                # Step 2: Check if there are any existing pending records for this kitsa_id
                pending_query = select(SiteCurationCoordinates).where(
                    and_(
                        SiteCurationCoordinates.kitsa_id == kitsa_id,
                        SiteCurationCoordinates.status == CurationVerificationStatus.PENDING
                    )
                )
                pending_result = await db.execute(pending_query)
                existing_pending = pending_result.scalar_one_or_none()
                
                if existing_pending:
                    failed_submissions.append({
                        "site_id": site_id,
                        "kitsa_id": kitsa_id,
                        "coordinates": site_coordinates.model_dump(exclude={"site_id"}),
                        "error": f"Site {kitsa_id} already has pending coordinates curation changes"
                    })
                    continue
                
                # Step 3: Add new SiteCurationCoordinates record with PENDING status
                new_coordinates_record = SiteCurationCoordinates(
                    kitsa_id=kitsa_id,
                    latitude=Decimal(str(site_coordinates.latitude)),
                    longitude=Decimal(str(site_coordinates.longitude)),
                    coordinate_source=site_coordinates.coordinate_source,
                    is_current=False,
                    change_reason=form.reason,
                    status=CurationVerificationStatus.PENDING
                )
                db.add(new_coordinates_record)
                
                successful_submissions.append({
                    "site_id": site_id,
                    "kitsa_id": kitsa_id,
                    "profile_id": site.profile_id,
                    "coordinates": {
                        "latitude": site_coordinates.latitude,
                        "longitude": site_coordinates.longitude,
                        "coordinate_source": site_coordinates.coordinate_source
                    }
                })
                
                logger.info(f"Successfully submitted site {site_id} (kitsa_id: {kitsa_id}) for coordinates update by user {form.user_id}")
                
            except Exception as e:
                failed_submissions.append({
                    "site_id": site_coordinates.site_id,
                    "coordinates": site_coordinates.model_dump(exclude={"site_id"}),
                    "error": f"Error processing site {site_coordinates.site_id}: {str(e)}"
                })
                logger.error(f"Error submitting site {site_coordinates.site_id} for coordinates update: {str(e)}")
        
        # Commit all successful changes
        if successful_submissions:
            await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS if successful_submissions else ResponseStatus.ERROR,
            message=f"Submitted {len(successful_submissions)} sites for coordinates update, {len(failed_submissions)} failed",
            data={
                "successful_submissions": successful_submissions,
                "failed_submissions": failed_submissions,
                "total_requested": len(form.site_coordinates),
                "total_successful": len(successful_submissions),
                "total_failed": len(failed_submissions)
            }
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error submitting sites for coordinates update: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error submitting sites for coordinates update: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = SubmitCoordinatesSitesForm(
        site_coordinates=[
            {
                "site_id": 18,
                "latitude": 40.7128,
                "longitude": -74.0060,
                "coordinate_source": "manual"
            }
        ],
        reason="Test coordinates submission",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)