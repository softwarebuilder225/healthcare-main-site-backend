import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import Depends
from sqlalchemy import select, join, func, desc, and_, or_
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

# Import the necessary models
from common.sqlalchemy_models.sites.site import (
    KitsaSite, KitsaSiteNameLocation, SiteCapability, SiteStaffMember, KitsaCtGovSiteMapping,
    SiteMedia, SiteTherapeuticArea, TherapeuticArea, SiteOperationalInfo
)
from common.sqlalchemy_models.sites.metrics import SiteStatistics
from common.sqlalchemy_models.ctgov_clone import (
    Studies, Facilities, FacilityContacts, FacilityInvestigators,
    Conditions, Sponsors, CentralContacts
)
from common.sqlalchemy_models.sites.helpers import SiteConditions, SiteSponsors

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
    country: Optional[str] = None
    hours_of_operation: Optional[Dict[str, str]] = None
    is_primary: Optional[bool] = None


class SiteDetailResponse(BaseModel):
    """Response model for the site detail endpoint"""
    # Site Details
    site_id: int
    profile_id: str
    website_url: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    
    # Related Information
    locations: List[SiteLocationResponse] = []


async def handler(request: SiteSimplifiedDetailRequest, db: DBSession):
    try:
        # Query the site by profile_id
        query = select(KitsaSite).where(KitsaSite.profile_id == request.profile_id)
        result = await db.execute(query)
        site = result.scalars().first()
        
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site with profile_id {request.profile_id} not found",
                data=None
            )
        
        # Initialize the response with basic site details
        response = SiteDetailResponse(
            site_id=site.id,
            profile_id=site.profile_id,
            website_url=site.website_url,
            phone=site.phone,
            email=site.email,
            locations=[],
        )
        
        # 2. Site Locations
        location_query = select(KitsaSiteNameLocation).where(KitsaSiteNameLocation.site_id == site.id)
        location_result = await db.execute(location_query)
        locations = location_result.scalars().all()
        
        for location in locations:
            response.locations.append(SiteLocationResponse(
                name=location.name,
                address=location.address,
                address2=location.address2,
                city=location.city,
                state=location.state,
                zip=location.zip,
                country=location.country,
                hours_of_operation=location.hours_of_operation,
                is_primary=location.is_primary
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