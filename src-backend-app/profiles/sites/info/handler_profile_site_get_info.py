import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import Depends
from sqlalchemy import select, join, func, desc, and_, or_
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

# Import the necessary models
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation, KitsaCtGovSiteMapping, SiteMedia, KitsaSiteContact, OrganizationSiteAssociation
from common.sqlalchemy_models.sites.metrics import SiteStatistics
from common.sqlalchemy_models.user.org import Organization

from common.sqlalchemy_models.sites.helpers import SiteConditions, SiteSponsors

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class SiteDetailRequest(BaseModel):
    """Request model for retrieving a site detail"""
    profile_id: str = Field(..., description="The Profile ID of the site to retrieve")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "profile_id": "84009-meridian-lincoln-nebraska-707545"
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
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class SiteMediaResponse(BaseModel):
    """Response model for site media"""
    media_type: str
    title: Optional[str] = None
    description: Optional[str] = None
    url: str


class SiteContactResponse(BaseModel):
    """Response model for a site contact"""
    contact_type: Optional[str] = None
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    phone_extension: Optional[str] = None


class AssociatedOrgResponse(BaseModel):
    """Response model for an organization associated with a site"""
    org_id: int
    profile_id: str
    name: str
    org_type: Optional[str] = None
    logo_url: Optional[str] = None
    profile_photo_thumbnail_url: Optional[str] = None


class SiteDetailResponse(BaseModel):
    """Response model for the site detail endpoint"""
    # Site Details
    site_id: int
    profile_id: str
    kitsa_id: str
    is_verified: bool = False
    is_active: bool = True
    is_ehr_connected: bool = False
    profile_completion: float = 0.0
    website_url: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    primary_contact_info: Optional[Dict[str, Any]] = None
    secondary_contact_info: Optional[Dict[str, Any]] = None
    
    # QR Code
    qr_code_url: Optional[str] = None
    
    # Related Information
    locations: List[SiteLocationResponse] = []
    media: List[SiteMediaResponse] = []
    affiliated_groups: List[str] = []
    associated_organizations: List[AssociatedOrgResponse] = []
    all_conditions: Optional[List[Dict[str, Any]]] = None
    all_sponsors: Optional[List[Dict[str, Any]]] = None
    
    # Operational Info
    
    # Statistics
    statistics: Optional[Dict[str, Any]] = None
    


async def handler(request: SiteDetailRequest, db: DBSession):
    try:
        # Single query to get site with contact information and statistics
        main_query = (
            select(
                KitsaSite,
                KitsaSiteContact,
                SiteStatistics
            )
            .outerjoin(KitsaSiteContact, KitsaSite.id == KitsaSiteContact.site_id)
            .outerjoin(SiteStatistics, KitsaSite.id == SiteStatistics.site_id)
            .where(KitsaSite.profile_id == request.profile_id)
        )
        
        main_result = await db.execute(main_query)
        main_data = main_result.first()
        
        if not main_data or not main_data[0]:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site with profile_id {request.profile_id} not found",
                data=None
            )
        
        site, contact, statistics = main_data
        
        # Initialize the response with basic site details
        response = SiteDetailResponse(
            site_id=site.id,
            profile_id=site.profile_id,
            kitsa_id=site.kitsa_id,
            is_verified=site.is_verified,
            is_active=site.is_active,
            is_ehr_connected=site.is_ehr_connected,
            profile_completion=site.profile_completion,
            website_url=contact.website_url if contact else None,
            phone=contact.phone if contact else None,
            email=contact.email if contact else None,
            primary_contact_info=contact.primary_contact_info if contact else None,
            secondary_contact_info=contact.secondary_contact_info if contact else None,
            affiliated_groups=site.affiliated_groups or [],
            locations=[],
            media=[],
            all_conditions=[],
            all_sponsors=[],
        )
        
        # Add statistics if available
        if statistics:
            response.statistics = {
                "active_trials_count": statistics.active_trials_count,
                "recruiting_trials_count": statistics.recruiting_trials_count,
                "completed_trials_count": statistics.completed_trials_count,
                "total_trials_count": statistics.total_trials_count,
                "unique_sponsors_count": statistics.unique_sponsors_count,
                "unique_conditions_count": statistics.unique_conditions_count,
                "total_patients": statistics.total_patients,
                "total_enrolled_patients": statistics.total_enrolled_patients,
                "total_screened_patients": statistics.total_screened_patients,
                "avg_enrollment_rate": float(statistics.avg_enrollment_rate) if statistics.avg_enrollment_rate else None,
                "avg_screening_failure_rate": float(statistics.avg_screening_failure_rate) if statistics.avg_screening_failure_rate else None,
                "avg_retention_rate": float(statistics.avg_retention_rate) if statistics.avg_retention_rate else None
            }
        
        # Get locations, media, conditions, and sponsors in separate queries
        # (We could potentially join these as well if the data relationships allow)
        
        # Get locations
        location_query = select(KitsaSiteNameLocation).where(KitsaSiteNameLocation.site_id == site.id)
        location_result = await db.execute(location_query)
        locations = location_result.scalars().all()
        
        # Get media
        media_query = select(SiteMedia).where(SiteMedia.site_id == site.id)
        media_result = await db.execute(media_query)
        media_items = media_result.scalars().all()
        
        # Get conditions and sponsors
        conditions_query = select(SiteConditions.condition_name, SiteConditions.trial_count).where(SiteConditions.site_id == site.id)
        conditions_result = await db.execute(conditions_query)
        all_conditions = conditions_result.all()
        
        sponsors_query = select(SiteSponsors.sponsor_name, SiteSponsors.trial_count).where(SiteSponsors.site_id == site.id)
        sponsors_result = await db.execute(sponsors_query)
        all_sponsors = sponsors_result.all()

        # Get associated organizations (public only)
        orgs_query = (
            select(Organization)
            .join(OrganizationSiteAssociation, OrganizationSiteAssociation.org_id == Organization.id)
            .where(
                OrganizationSiteAssociation.site_id == site.id,
                OrganizationSiteAssociation.is_public == True
            )
        )
        orgs_result = await db.execute(orgs_query)
        associated_orgs = orgs_result.scalars().all()
        
        # Process locations
        for location in locations:
            response.locations.append(SiteLocationResponse(
                name=location.name,
                address=location.address,
                address2=location.address2,
                city=location.city,
                state=location.state,
                zip=location.zip,
                country=location.country,
                latitude=location.latitude,
                longitude=location.longitude
            ))
        
        # Process media
        for media in media_items:
            response.media.append(SiteMediaResponse(
                media_type=str(media.media_type),
                title=media.title,
                description=media.description,
                url=media.url
            ))
        
        # Process conditions and sponsors
        response.all_conditions = [{"condition_name": condition_name, "trial_count": trial_count} for condition_name, trial_count in all_conditions]
        response.all_sponsors = [{"sponser_name": sponser_name, "trial_count": trial_count} for sponser_name, trial_count in all_sponsors]

        # Process associated organizations
        response.associated_organizations = [
            AssociatedOrgResponse(
                org_id=org.id,
                profile_id=org.profile_id,
                name=org.name,
                org_type=str(org.org_type) if org.org_type else None,
                logo_url=org.logo_url,
                profile_photo_thumbnail_url=org.profile_photo_thumbnail_url
            )
            for org in associated_orgs
        ]
        
        # Get or generate QR code
        if site.qr_code_url:
            response.qr_code_url = site.qr_code_url
        else:
            # Generate new QR code
            from common.media.qrcode import generate_qr_code
            qr_code_url = await generate_qr_code(
                profile_type="site",
                profile_id=site.kitsa_id
            )
            response.qr_code_url = qr_code_url
            
            # Update site with new QR code URL
            site.qr_code_url = qr_code_url
            await db.commit()
        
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
    
    request = SiteDetailRequest(
        profile_id="atatrk-niversty-medicine-schoo-erzurum-4e478ff3"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)