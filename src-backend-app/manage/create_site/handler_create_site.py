import logging
import uuid
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timezone
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMaster, CurationStatus
)
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation


# Set up logging
logger = logging.getLogger(__name__)


def generate_profile_id(site_name: str, city: str = None, state: str = None) -> str:
    """Generate a SEO-friendly profile ID from site name, city, and state"""
    # Clean and format the strings - only keep ASCII alphanumeric characters and spaces
    clean_name = ''.join(char.lower() for char in site_name if char.isascii() and (char.isalnum() or char.isspace()))
    clean_city = ''.join(char.lower() for char in (city or '') if char.isascii() and (char.isalnum() or char.isspace()))
    clean_state = ''.join(char.lower() for char in (state or '') if char.isascii() and (char.isalnum() or char.isspace()))
    
    # Replace spaces with hyphens and create profile ID
    profile_parts = []
    if clean_name.strip():
        profile_parts.append('-'.join(clean_name.strip().split()))
    if clean_city.strip():
        profile_parts.append('-'.join(clean_city.strip().split()))
    elif clean_state.strip():  # Use state if city is missing
        profile_parts.append('-'.join(clean_state.strip().split()))
    
    profile_id = '-'.join(profile_parts)
    
    # Add timestamp suffix to ensure uniqueness
    unique_part = uuid.uuid4().hex[:6]
    return f"{profile_id}-{unique_part}"


class CreateSiteForm(BaseModel):
    """Form for creating a new site"""
    
    # User ID (set by the API)
    user_id: Optional[int] = Field(None, description="User ID (set by the API)")
    
    # Site Information
    site_name: str = Field(..., min_length=2, max_length=255, description="Name of the site/facility")
    site_address: str = Field(..., min_length=1, max_length=255, description="Primary address of the site")
    site_address2: Optional[str] = Field(None, max_length=255, description="Secondary address line")
    site_city: str = Field(..., min_length=2, max_length=255, description="City")
    site_state: str = Field(..., min_length=2, max_length=255, description="State/Province")
    site_zip_code: str = Field(..., min_length=3, max_length=255, description="ZIP/Postal code")
    site_country: str = Field(..., min_length=2, max_length=255, description="Country")
    
    # Optional coordinates
    site_latitude: float = Field(None, ge=-90, le=90, description="Latitude coordinate")
    site_longitude: float = Field(None, ge=-180, le=180, description="Longitude coordinate")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "site_name": "Memorial Healthcare Research Center",
                "site_address": "123 Medical Drive",
                "site_address2": "Suite 200",
                "site_city": "Boston",
                "site_state": "Massachusetts",
                "site_zip_code": "02101",
                "site_country": "United States",
                "site_latitude": 42.3601,
                "site_longitude": -71.0589,
            }
        }
    }


async def handler(form: CreateSiteForm, db: DBSession) -> StandardResponse:
    """
    Create a new site in the system.
    
    Args:
        form: The create site form data
        db: Database session
        user_id: ID of the user creating site
        
    Returns:
        StandardResponse with the create site details
    """
    try:
        # 1. Check if the site request already has record in KitsaSiteNameLocation
        existing_location_stmt = select(KitsaSiteNameLocation).where(
            KitsaSiteNameLocation.name == form.site_name,
            KitsaSiteNameLocation.city == form.site_city,
            KitsaSiteNameLocation.state == form.site_state,
            KitsaSiteNameLocation.zip == form.site_zip_code,
            KitsaSiteNameLocation.country == form.site_country,
            KitsaSiteNameLocation.address == form.site_address,
            KitsaSiteNameLocation.address2 == form.site_address2,
            KitsaSiteNameLocation.latitude == form.site_latitude,
            KitsaSiteNameLocation.longitude == form.site_longitude
        )
        existing_location_result = await db.execute(existing_location_stmt)
        existing_location = existing_location_result.scalar_one_or_none()
        if existing_location:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"A site with the same name and location already exists. site_id={existing_location.site_id}",
                data=None
            )

        # 2. Create entries in sites.sites
        profile_id = generate_profile_id(form.site_name, form.site_city, form.site_state)

        kitsa_site = KitsaSite(
            kitsa_id=KitsaSite.generate_kitsa_id(),
            profile_id=profile_id,
            created_by=form.user_id,
            updated_by=form.user_id
        )
        db.add(kitsa_site)
        await db.flush()

        # 3. Create Site Curation Master entry
        logger.debug("Creating site curation master entry")
        
        site_curation_master = SiteCurationMaster(
            kitsa_id=kitsa_site.kitsa_id,
            ctgov_name=form.site_name,
            ctgov_city=form.site_city,
            ctgov_state=form.site_state,
            ctgov_zip=form.site_zip_code,
            ctgov_country=form.site_country,
            ctgov_latitude=form.site_latitude,
            ctgov_longitude=form.site_longitude,
            action_type=CurationStatus.CREATED,
            profile_id=profile_id
        )
        db.add(site_curation_master)
        await db.flush()

        # 4. Create Kitsa Site Name Location entry
        site_location = KitsaSiteNameLocation(
            site_id=kitsa_site.id,
            name=form.site_name,
            city=form.site_city,
            state=form.site_state,
            zip=form.site_zip_code,
            country=form.site_country,
            latitude=form.site_latitude,
            longitude=form.site_longitude,
            address=form.site_address,
            address2=form.site_address2,
        )
        db.add(site_location)
        await db.flush()

        # Commit all changes
        await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site created successfully",
            data={
                "kitsa_id": kitsa_site.kitsa_id,
                "profile_id": profile_id,
                "site_id": kitsa_site.id,
                "site_name": form.site_name,
                "created_at": str(datetime.now(timezone.utc)),
                "created_by": form.user_id,
            }
        )
        
    except HTTPException:
        await db.rollback()
        raise
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error creating site: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while creating site"
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error creating site: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while creating site"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = CreateSiteForm(
        site_name="Memorial Healthcare Research Centers",
        site_address="123 Medical Drive",
        site_address2="Suite 200",
        site_city="Boston",
        site_state="Massachusetts",
        site_zip_code="02101",
        site_country="United States",
        site_latitude=42.3601,
        site_longitude=-71.0589,
        user_id=1
    )
    
    result = test_handler(handler, form, stage='dev')
    print(result)