import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import Depends
from sqlalchemy import select, join, func, desc, and_, or_, outerjoin
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

# Import the necessary models
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation, KitsaSiteContact

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class SiteSimplifiedDetailRequest(BaseModel):
    """Request model for retrieving a site detail"""
    profile_id: str = Field(..., description="The Profile ID of the site to retrieve")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "profile_id": "84009-meridian-lincoln-nebraska-707545",
            }
        }
    }


class SiteLocationResponse(BaseModel):
    """Response model for a site location"""
    name: str
    address: Optional[str] = None
    address2: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    zip: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    country: Optional[str] = None
    is_primary: Optional[bool] = None


class SiteDetailResponse(BaseModel):
    """Response model for the site detail endpoint"""
    # Site Details
    site_id: int
    profile_id: str
    is_verified: bool = False
    is_active: bool = True
    is_ehr_connected: bool = False
    profile_completion: float = 0.0
    website_url: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    
    # Related Information
    locations: List[SiteLocationResponse] = []


async def handler(request: SiteSimplifiedDetailRequest, db: DBSession):
    try:
        # Single query with joins to get site, contact, and location data
        query = (
            select(
                KitsaSite.id,
                KitsaSite.profile_id,
                KitsaSite.is_verified,
                KitsaSite.is_active,
                KitsaSite.is_ehr_connected,
                KitsaSite.profile_completion,
                KitsaSiteContact.website_url,
                KitsaSiteContact.phone,
                KitsaSiteContact.email,
                KitsaSiteNameLocation.name.label('location_name'),
                KitsaSiteNameLocation.address,
                KitsaSiteNameLocation.address2,
                KitsaSiteNameLocation.city,
                KitsaSiteNameLocation.state,
                KitsaSiteNameLocation.zip,
                KitsaSiteNameLocation.country,
                KitsaSiteNameLocation.latitude,
                KitsaSiteNameLocation.longitude,
                KitsaSiteNameLocation.is_primary
            )
            .outerjoin(KitsaSiteContact, KitsaSite.id == KitsaSiteContact.site_id)
            .outerjoin(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
            .where(KitsaSite.profile_id == request.profile_id)
            .order_by(KitsaSiteNameLocation.is_primary.desc().nullslast())
        )
        
        result = await db.execute(query)
        rows = result.fetchall()
        
        if not rows:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site with profile_id {request.profile_id} not found",
                data=None
            )
        
        # Get the first row for site and contact data (all rows will have the same site data)
        first_row = rows[0]
        
        # Initialize the response with basic site details
        response = SiteDetailResponse(
            site_id=first_row.id,
            profile_id=first_row.profile_id,
            is_verified=first_row.is_verified or False,
            is_active=first_row.is_active if first_row.is_active is not None else True,
            is_ehr_connected=first_row.is_ehr_connected or False,
            profile_completion=first_row.profile_completion or 0.0,
            website_url=first_row.website_url,
            phone=first_row.phone,
            email=first_row.email,
            locations=[],
        )
        
        # Process all location data from the joined results
        for row in rows:
            # Only add location if it exists (outerjoin might return sites without locations)
            if row.location_name:
                response.locations.append(SiteLocationResponse(
                    name=row.location_name,
                    address=row.address,
                    address2=row.address2,
                    city=row.city,
                    state=row.state,
                    zip=row.zip,
                    country=row.country,
                    latitude=float(row.latitude) if row.latitude else None,
                    longitude=float(row.longitude) if row.longitude else None,
                    is_primary=row.is_primary
                ))

        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site details retrieved successfully",
            data=response.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error retrieving site detail: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving site detail: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = SiteSimplifiedDetailRequest(
        profile_id="12-12-inc-tulsa-oklahoma-182682",
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)