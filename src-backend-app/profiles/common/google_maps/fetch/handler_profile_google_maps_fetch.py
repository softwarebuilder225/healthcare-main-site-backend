"""
Handler for Getting Location data from Google Maps.
"""

import os
import json
import logging
import requests
import enum
from datetime import datetime
from tqdm import tqdm
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload

from common.db.dependencies import DBSession
from common.utils.util_general import get_ssm_parameter_value
from common.utils.config_settings import get_settings
from common.models.api_models import StandardResponse, ResponseStatus

from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation
from common.sqlalchemy_models.user.org import Organization
from common.sqlalchemy_models.sites.site_data import SiteDataGoogleMaps
from common.sqlalchemy_models.sites.site_data import (
    SiteDataGoogleMaps,
    SiteDataAnswerRegistry
)
from common.sqlalchemy_models.sites.enums import QuestionDataType

from common.utils.google_maps.google_maps_qa_mapping import GOOGLE_MAPS_QA_MAPPING
from common.utils.google_maps.rapid_api import RapidAPIDetailsFetcher

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


class ProfileType(enum.Enum):
    SITE = "site"
    ORG = "org" 

class GetLocationDataGoogleMapsForm(BaseModel):
    """Request model for extraction of location data from Google Maps"""

    profile_id                      : Optional[str] = Field(None, description="Profile ID associated with the site")
    place_url                       : Optional[str] = Field(None, description="Google Maps Place URL")
    type                            : ProfileType = Field(ProfileType.SITE, description="Type of profile")
    
    # System fields - will be set by the route handler
    user_id                         : Optional[int] = Field(None, description="User ID making the request - Added by system")
    active_org_id                   : Optional[int] = Field(None, description="Active organization ID - Added by system")

    # Optional configuration fields
    limit                           : Optional[int] = Field(1, description="Limit the number of results")
    lat                             : Optional[float] = Field(None, description="Latitude")
    lng                             : Optional[float] = Field(None, description="Longitude")
    zoom                            : Optional[int] = Field(13, description="Zoom level")
    language                        : Optional[str] = Field("en", description="Language")
    region                          : Optional[str] = Field("us", description="Region")
    extract_emails_and_contacts     : Optional[bool] = Field(True, description="Extract emails and contacts")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "profile_id": '123',
                "place_url": "https://maps.app.goo.gl/EWgpZyqgezt5j4yF6",
                "type": "site",
                "limit": 1,
                "lat": 39.7796321,
                "lng": -86.1830323,
                "zoom": 13,
                "language": "en",
                "region": "us",
                "extract_emails_and_contacts": True
            }
        }
    }

# response model
class PhotoSample(BaseModel):
    """Model for individual photo in photos_sample"""
    photo_id                : Optional[str] = None
    photo_url               : Optional[str] = None
    photo_url_large         : Optional[str] = None
    video_thumbnail_url     : Optional[str] = None
    latitude                : Optional[float] = None
    longitude               : Optional[float] = None
    type                    : Optional[str] = None
    photo_datetime_utc      : Optional[str] = None
    photo_timestamp         : Optional[int] = None

    # Allow additional fields not explicitly defined
    class Config:
        extra = "allow"


class AboutDetails(BaseModel):
    """Model for about.details nested structure"""
    Accessibility           : Optional[Dict[str, bool]] = Field(None, description="Accessibility features")
    Amenities               : Optional[Dict[str, bool]] = Field(None, description="Available amenities")
    Parking                 : Optional[Dict[str, bool]] = Field(None, description="Parking options")
    Children                : Optional[Dict[str, bool]] = Field(None, description="Children services")
    Service_Options         : Optional[Dict[str, bool]] = Field(None, description="Service options")


class About(BaseModel):
    """Model for about section"""
    summary                 : Optional[str] = Field(None, description="Business summary description")
    details                 : Optional[AboutDetails] = Field(None, description="Detailed business attributes")


class EmailsAndContacts(BaseModel):
    """Model for extracted emails and social media contacts"""
    emails                  : Optional[List[str]] = Field(None, description="Email addresses")
    phone_numbers           : Optional[List[str]] = Field(None, description="Phone numbers")
    facebook                : Optional[str] = Field(None, description="Facebook page URL")
    instagram               : Optional[str] = Field(None, description="Instagram profile URL")
    yelp                    : Optional[str] = Field(None, description="Yelp business page URL")
    tiktok                  : Optional[str] = Field(None, description="TikTok profile URL")
    snapchat                : Optional[str] = Field(None, description="Snapchat profile URL")
    twitter                 : Optional[str] = Field(None, description="Twitter profile URL")
    linkedin                : Optional[str] = Field(None, description="LinkedIn company page URL")
    github                  : Optional[str] = Field(None, description="GitHub profile URL")
    youtube                 : Optional[str] = Field(None, description="YouTube channel URL")
    pinterest               : Optional[str] = Field(None, description="Pinterest profile URL")

    # Allow additional fields not explicitly defined
    class Config:
        extra = "allow"


class GoogleMapsBusinessData(BaseModel):
    """Model for individual business data from Google Maps"""
    
    # Identifiers
    business_id             : Optional[str] = Field(None, description="Google business ID")
    google_id               : Optional[str] = Field(None, description="Google ID")
    place_id                : Optional[str] = Field(None, description="Google Places API identifier")
    google_mid              : Optional[str] = Field(None, description="Google Knowledge Graph machine ID")
    cid                     : Optional[str] = Field(None, description="Google business category ID")

    # Basic Info
    name                    : Optional[str] = Field(None, description="Business name")
    phone_number            : Optional[str] = Field(None, description="Primary phone number")
    website                 : Optional[str] = Field(None, description="Business website URL")
    tld                     : Optional[str] = Field(None, description="Top-level domain of website")
    verified                : Optional[bool] = Field(None, description="Google verified business status")
    business_status         : Optional[str] = Field(None, description="Current business operational status")
    opening_status          : Optional[str] = Field(None, description="Current opening status")
    
    # Location
    latitude                : Optional[float] = Field(None, description="Geographic latitude coordinate")
    longitude               : Optional[float] = Field(None, description="Geographic longitude coordinate")
    full_address            : Optional[str] = Field(None, description="Complete formatted address")
    address                 : Optional[str] = Field(None, description="Street address")
    street_address          : Optional[str] = Field(None, description="Street number and name")
    city                    : Optional[str] = Field(None, description="City name")
    state                   : Optional[str] = Field(None, description="State or province")
    zipcode                 : Optional[str] = Field(None, description="ZIP or postal code")
    country                 : Optional[str] = Field(None, description="Country code")
    district                : Optional[str] = Field(None, description="District or neighborhood")
    timezone                : Optional[str] = Field(None, description="Time zone identifier")
    global_plus_code        : Optional[str] = Field(None, description="Global Plus Code")
    compound_plus_code      : Optional[str] = Field(None, description="Compound Plus Code")
    
    # Categories
    type                     : Optional[str] = Field(None, description="Primary business category")
    subtypes                 : Optional[List[str]] = Field(None, description="Additional business categories")
    subtype_gcids            : Optional[List[str]] = Field(None, description="Google category identifiers")
    price_level              : Optional[str] = Field(None, description="Price range indicator")

    # Media
    photo_count              : Optional[int] = Field(None, description="Number of photos available")
    photos_sample            : Optional[List[PhotoSample]] = Field(None, description="Sample photos")

    # Links
    place_link              : Optional[str] = Field(None, description="Google Maps place link")
    reviews_link            : Optional[str] = Field(None, description="Reviews link")
    booking_link            : Optional[str] = Field(None, description="Online booking URL")
    reservations_link       : Optional[str] = Field(None, description="Reservations URL")
    menu_link               : Optional[str] = Field(None, description="Menu link")
    order_link              : Optional[str] = Field(None, description="Online ordering URL")
    posts_link              : Optional[str] = Field(None, description="Posts link")

    # Owner Info
    owner_id                : Optional[str] = Field(None, description="Business owner ID")
    owner_name              : Optional[str] = Field(None, description="Business owner name")
    owner_link              : Optional[str] = Field(None, description="Owner profile link")

    # Additional Details
    about                   : Optional[About] = Field(None, description="Business information and attributes")
    emails_and_contacts     : Optional[EmailsAndContacts] = Field(None, description="Contact info and social media")
    posts_sample            : Optional[List[Any]] = Field(None, description="Sample posts")


class GoogleMapsAPIParameters(BaseModel):
    """Model for API request parameters"""
    business_id                 : Optional[str] = None
    query                       : Optional[str] = None
    language                    : Optional[str] = None
    region                      : Optional[str] = None
    coordinates                 : Optional[str] = None
    lat                         : Optional[float] = None
    lng                         : Optional[float] = None
    zoom                        : Optional[int] = None
    limit                       : Optional[int] = None
    extract_emails_and_contacts : Optional[bool] = None
    extract_share_link          : Optional[bool] = None

    model_config = {
        "extra": "allow"
    }


class GoogleMapsAPIResponse(BaseModel):
    """Model for complete Google Maps API response"""
    status                      : str = Field(..., description="API response status")
    request_id                  : Optional[str] = Field(None, description="Unique request identifier")
    parameters                  : Optional[GoogleMapsAPIParameters] = Field(None, description="Request parameters used")
    data                        : List[GoogleMapsBusinessData] = Field(default_factory=list, description="Business data results")

    model_config = {
        "extra": "allow"
    }


def get_null_field_count(model) -> int:
        """Count the number of fields with None values"""
        return sum(1 for field_name, field_value in model.model_dump().items() if field_value is None)


def get_all_fields(data: dict, prefix: str = ""):
    """Flatten nested dict to dot notation"""
    result = {}
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            result.update(get_all_fields(value, path))
        else:
            result[path] = value
    return result

def get_nested_value(data: dict, field_path: str):
    """Get value from nested dict using dot notation"""
    keys = field_path.split('.')
    value = data
    try:
        for key in keys:
            value = value[key]
        return value
    except (KeyError, TypeError):
        return None


def process_google_maps_data(
    google_data: List[Dict]
) -> List[Dict]:
    """Process Google Maps data to create Google Maps table records only"""
    try: 
        # Load data
        logger.info(f"Loading google maps schema from mapping")
        schema      = GOOGLE_MAPS_QA_MAPPING

        # Get mapping info
        categories   = schema.get('category_mappings', {})
        excluded     = set(schema.get('excluded_fields', []))
        descriptions = schema.get('field_descriptions', {})
        
        google_maps_records = []

        field_value_type_mapping = {
            'str'   : QuestionDataType.STRING,
            'int'  : QuestionDataType.INTEGER,
            'float'    : QuestionDataType.FLOAT,
            'bool'  : QuestionDataType.BOOLEAN,
            'date'     : QuestionDataType.DATE,
            'datetime' : QuestionDataType.DATETIME,
            'time'     : QuestionDataType.TIME,
            'list'    : QuestionDataType.ARRAY,
            'dict'     : QuestionDataType.JSON
        }
        
        if google_data.get('status') != 'OK' or 'data' not in google_data:
            return []

        for business in google_data['data']:
            place_id            = business.get('place_id', '')
            google_id           = business.get('google_id', '')
            all_business_fields = get_all_fields(business)
            mapped_fields       = set()
            
            # Process mapped fields
            for category_key, category_info in categories.items():
                category    = category_info.get('category')
                subcategory = category_info.get('subcategory')
                
                for field in category_info.get('fields', []):
                    if field in excluded:
                        continue
                    
                    value = get_nested_value(business, field)
                    if value is not None:
                        mapped_fields.add(field)
                        
                        # Create Google Maps record
                        google_record = {
                            'place_id'       : place_id,
                            'field_name'     : field,
                            'field_label'    : descriptions.get(field, field.replace('_', ' ').title()),
                            'field_data_type': field_value_type_mapping.get(type(value).__name__, QuestionDataType.STRING),
                            'field_value'    : value,
                            'category'       : category,
                            'subcategory'    : subcategory,
                            'source_record_id': google_id,
                            'source_updated_at': datetime.now().isoformat()
                        }
                        google_maps_records.append(google_record)
            
            # Handle unmapped data
            unmapped_data = {k: v for k, v in all_business_fields.items() 
                            if k not in mapped_fields and k not in excluded and v is not None}
            
            if unmapped_data:
                google_record = {
                    'place_id'         : place_id,
                    'field_name'       : 'unmapped_data',
                    'field_label'      : 'Unmapped Google Maps Data',
                    'field_data_type'  : QuestionDataType.JSON,
                    'field_value'      : unmapped_data,
                    'category'         : 'Unmapped',
                    'subcategory'      : None,
                    'source_record_id' : google_id,
                    'source_updated_at': datetime.now().isoformat()
                }
                google_maps_records.append(google_record)
        
        logger.info(f"Processed {len(google_maps_records)} Google Maps records")
        
        return google_maps_records
    except Exception as e:
        logger.error(f"Error processing Google Maps data: {e}")
        raise


async def insert_google_maps_data(session, google_data):
    """Insert Google Maps data into the database"""
    try:
        if not google_data:
            logger.warning("No Google Maps data to insert")
            return {"success": True, "processed": 0, "deleted": 0}
        
        # Collect all unique place_ids from the incoming data
        place_ids = list(set(record['place_id'] for record in google_data if record.get('place_id')))
        
        if not place_ids:
            logger.warning("No valid place_ids found in the data")
            return {"success": True, "processed": 0, "deleted": 0}
        
        deleted_count = 0
        # Delete existing records for these place_ids
        if place_ids:
            logger.info(f"Checking for existing records with place_ids: {place_ids}")
            
            # Delete all existing records with these place_ids
            delete_stmt = delete(SiteDataGoogleMaps).where(
                SiteDataGoogleMaps.place_id.in_(place_ids)
            )
            result = await session.execute(delete_stmt)
            deleted_count = result.rowcount
            
            logger.info(f"Deleted {deleted_count} existing records with place_ids: {place_ids}")
            
        # prepare records for insertion
        records = []
        for data_record in google_data:
            records.append({
                'place_id'         : data_record['place_id'],
                'field_name'       : data_record['field_name'],
                'field_label'      : data_record['field_label'],
                'field_value'      : data_record['field_value'],
                'field_data_type'  : data_record['field_data_type'],
                'category'         : data_record.get('category'),
                'subcategory'      : data_record.get('subcategory'),
                'source_record_id' : data_record.get('source_record_id'),
                'source_updated_at': datetime.fromisoformat(data_record['source_updated_at']) 
                    if data_record.get('source_updated_at') else None
            })
        
        # Insert new records
        processed_count = 0
        if records:
            stmt = insert(SiteDataGoogleMaps).values(records)
            upsert_stmt = stmt.on_conflict_do_update(
                index_elements=['place_id', 'field_name'],
                set_={
                    col: getattr(stmt.excluded, col)
                    for col in ['field_label', 'field_value', 
                                'category', 'subcategory', 'source_record_id', 'source_updated_at']
                }
            )

            await session.execute(upsert_stmt)
            processed_count = len(records)
            await session.commit()

        logger.info(f"Google Maps data inserted: {processed_count} new records (deleted {deleted_count} old records)")
        return {"success": True, "processed": processed_count, "deleted": deleted_count}
        
    except Exception as e:
        logger.error(f"Error inserting Google Maps data: {e}")
        await session.rollback()
        raise    


async def handler(form: GetLocationDataGoogleMapsForm, db: DBSession) -> StandardResponse:
    """
    Main handler for extracting location data from Google Maps.
    Returns:
        StandardResponse: Structured response with validated Google Maps data
    """
    try:
        profile_id = form.profile_id
        type = form.type
        place_url = form.place_url

        if not profile_id and not place_url and not type:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Either profile_id or place_url or type must be provided to extract Google Maps data.",
                data=None
            )
        
        # Get settings for dynamic parameter paths
        settings = get_settings()
        
        # Initialize RapidAPI fetcher with dynamic SSM parameter paths
        search_url                  = get_ssm_parameter_value(f"/{settings.PROJECT_NAME}/{settings.STAGE}/rapid_google_maps_api/search_url")
        business_detail_url         = get_ssm_parameter_value(f"/{settings.PROJECT_NAME}/{settings.STAGE}/rapid_google_maps_api/business_detail_url")
        # business_photos_url         = get_ssm_parameter_value(f"/{settings.PROJECT_NAME}/{settings.STAGE}/rapid_google_maps_api/business_photos_url")
        business_photos_url        = "https://local-business-data.p.rapidapi.com/business-photos"
        api_key                     = get_ssm_parameter_value(f"/{settings.PROJECT_NAME}/{settings.STAGE}/rapid_google_maps_api/api_key")
        host                        = get_ssm_parameter_value(f"/{settings.PROJECT_NAME}/{settings.STAGE}/rapid_google_maps_api/host")

        rapid_api = RapidAPIDetailsFetcher(search_url, business_detail_url, business_photos_url, api_key, host)

        # Initialize the query parameters    
        querystring = {
            "limit": form.limit,
            "language": form.language,
            "region": form.region,
            "extract_emails_and_contacts": 'true' if form.extract_emails_and_contacts else 'false'
        }
        use_business_id = False
        
        if place_url:
            # Determine the type of the Google Maps URL
            url_type = rapid_api.get_maps_url_type(place_url)
    
            if url_type == "short": # resolve shortened URL
                resolved_url = rapid_api.resolve_shortened_url(place_url)

            elif url_type == "expanded": # already expanded URL
                resolved_url = place_url

            else:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="Provided place_url is not a valid Google Maps URL.",
                    data=None
                )

            # First extract business IDs from the resolved URL
            business_ids = rapid_api.extract_business_id_from_url(resolved_url)

            if not business_ids:
                logger.info("No business IDs found in the provided place_url.")

                # Fallback to extracting place name and coordinates
                place_name = rapid_api.extract_place_name_from_url(resolved_url)
                coordinates = rapid_api.extract_coordinates(resolved_url)

                if not place_name or not coordinates:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message="Could not extract place name or coordinates from the provided place_url.",
                        data=None
                    )
                lat, lng = coordinates
                querystring.update({
                    "query": place_name,
                    "lat": lat,
                    "lng": lng,
                })

            else:
                use_business_id = True
                # Use business ID to get details
                querystring.update({
                    "business_id": business_ids
                })

        elif profile_id:

            if type == ProfileType.SITE:
                # Check type of profile and fetch site details accordingly
                # Fetch site details for the given profile_id

                site_query = select(KitsaSite).where(KitsaSite.profile_id == profile_id)
                site_result = await db.execute(site_query)
                site = site_result.scalars().first()
                
                if not site:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Site with profile ID {profile_id} not found",
                        data=None
                    )

                # 2. Get site name, city, state.
                site_query = select(KitsaSiteNameLocation.name,
                                    KitsaSiteNameLocation.city,
                                    KitsaSiteNameLocation.state,
                                    KitsaSiteNameLocation.latitude,
                                    KitsaSiteNameLocation.longitude
                                ).where(KitsaSiteNameLocation.site_id == site.id)

                site_result = await db.execute(site_query)
                site_data = site_result.first()

                if not site_data:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message="Site name, city, state not found",
                        data=None
                    )

                site_name, city, state, latitude, longitude = site_data

                querystring.update({
                    "query": f"{site_name}, {city}, {state}",
                    "lat": latitude,
                    "lng": longitude,
                    "zoom": form.zoom
                })

            elif type == ProfileType.ORG:
                org_query = select(Organization).where(Organization.profile_id == profile_id)
                org_result = await db.execute(org_query)
                org = org_result.scalars().first()

                if not org:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Organization with profile ID {profile_id} not found",
                        data=None
                    )

                org_name = org.name
                city = org.city
                state = org.state
                latitude = org.latitude
                longitude = org.longitude

                querystring.update({
                    "query": f"{org_name}, {city}, {state}",
                    "lat": latitude,
                    "lng": longitude,
                    "zoom": form.zoom
                })
            
            else:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Invalid profile type: {type}. Must be 'site' or 'org'.",
                    data=None
                )    
        
        else:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Either site_id or place_url must be provided to extract Google Maps data.",
                data=None
            )

        if querystring.get('business_ids'):
            # Check if only one business id, then no need to select best
            if len(querystring['business_ids']) == 1:
                querystring['business_id'] = querystring['business_ids'][0]

            # Multiple business IDs found, select the best one based on data completeness
            else:
                # We will track the best business ID and Data based on null field count
            
                best_data = None
                best_response = None
                best_business_id = None
                min_null_count = float('inf')

                logger.info(f"Found {len(querystring['business_ids'])} business IDs, selecting best match...")

                for business_id in querystring['business_ids']:
                    querystring['business_id'] = business_id

                    # Fetch data for this business_id
                    response = rapid_api.get_location_business_data(
                        query_string=querystring,
                        use_business_id=True,
                        get_photos=True
                    )
                    # Validate response
                    if not response or not response.get('success'):
                        logger.warning(f"Business ID {business_id} - API call failed")
                        continue
                    
                    api_data = response.get('data', {})

                    if not api_data:
                        logger.warning(f"Business ID {business_id} - No business data returned")
                        continue

                    try:

                        data = GoogleMapsBusinessData(**api_data[0])
                        null_count = get_null_field_count(data)

                        logger.info(f"Business ID {business_id} - Null field count: {null_count}")

                        #Lower the null count, better the data
                        if null_count < min_null_count:
                            min_null_count = null_count
                            best_business_id = business_id
                            best_data = data # Store the best data found, No need to validate as it is already validated
                            best_response = response # Store the full API response to reuse

                    except Exception as e:
                        logger.warning(f"Business ID {business_id} - Validation error: {e}")
                        continue        

                 # Use the best business_id found, or fall back to first one
                if best_business_id and best_data and best_response:
                    try: 
                        querystring['business_id'] = best_business_id
                        logger.info(f"Selected business ID: {best_business_id} (null count: {min_null_count})")

                        # Reuse the already-fetched data for the best business_id (no redundant API call)
                        google_maps_data = best_response
                        
                        if not google_maps_data or google_maps_data.get('success') is False:
                            raise Exception("Failed to use data for best business ID")
                        
                        raw_business_data = google_maps_data.get('data', {})
                        processed_google_maps_data = process_google_maps_data(raw_business_data)

                        # Insert google maps data into database
                        insert_result = await insert_google_maps_data(db, processed_google_maps_data)

                        # Validate the response
                        try:
                            validated_response = GoogleMapsAPIResponse(**raw_business_data)
                        except Exception as validation_error:
                            logger.warning(f"Response validation warning: {validation_error}")
                            validated_response = None

                        return StandardResponse(
                            status=ResponseStatus.SUCCESS,
                            message="Location data from Google Maps retrieved successfully",
                            data={
                                "google_maps_data": validated_response.model_dump() if validated_response else raw_business_data,
                                "field_descriptions": GOOGLE_MAPS_QA_MAPPING.get('field_descriptions', {}),
                                "records_processed": insert_result.get('processed'),
                                "records_deleted": insert_result.get('deleted')
                            }
                        )
                    except Exception as e:
                        logger.error(f"Error updating site data google maps: {e}", exc_info=True)
                        return StandardResponse(
                            status=ResponseStatus.ERROR,
                            message=f"Error updating site data google maps: {str(e)}",
                            data=None
                        )
                else:
                    logger.error("No valid business data found for any business ID")
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message="No valid business data found for any business ID in the URL",
                        data=None
                    )

        # Get details using RapidAPI Google Maps fetcher
        retry_count = 3
        best_response = None
        best_validated_response = None
        min_missing_count = float('inf')
        
        for attempt in range(retry_count):
            
            google_maps_data = rapid_api.get_location_business_data(
                query_string=querystring,
                use_business_id=use_business_id,
                get_photos=True
            )

            if not google_maps_data:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="No data retrieved from Google Maps",
                    data=None
                )
            
            if google_maps_data.get('success') is False:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Error from Google Maps API: {google_maps_data.get('error')}",
                    data=None
                )
            
            # Validate and parse the API response using Pydantic
            try:
                validated_response = GoogleMapsAPIResponse(**google_maps_data.get('data', {}))
            except Exception as validation_error:
                logger.warning(f"Response validation warning: {validation_error}")
                # If validation fails, use the raw data but log the error
                validated_response = None

            # Check for empty critical fields to decide on retry
            mandatory_fields = [
                'place_id', 'name', 'latitude', 'longitude', 'full_address', 
                'city', 'state', 'zipcode', 'country',
                'phone_number', 'type', 'photos_sample',
                'place_link', 'reviews_link','emails_and_contacts'
            ]
            
            if validated_response and validated_response.data:
                business_data = validated_response.data[0]
                missing_fields = [field for field in mandatory_fields if getattr(business_data, field, None) is None]
                missing_count = len(missing_fields)
                
                # Track the best response (with minimum missing fields)
                if missing_count < min_missing_count:
                    min_missing_count = missing_count
                    best_response = google_maps_data
                    best_validated_response = validated_response
                
                if missing_fields:
                    if attempt < retry_count - 1:
                        continue  # Retry the API call
                    else:
                        logger.warning(f"Using best response with {min_missing_count} missing fields: {[f for f in mandatory_fields if getattr(business_data, f, None) is None]}")
                else:
                    logger.info(f"All mandatory fields present")
                    break  # All mandatory fields present, exit retry loop
            else:
                if attempt < retry_count - 1:
                    continue  # Retry the API call
        
        # Use the best response found across all attempts
        if best_response:
            google_maps_data = best_response
            validated_response = best_validated_response

        # Process google maps data for database insertion
        raw_business_data = google_maps_data.get('data', {})
        processed_google_maps_data = process_google_maps_data(raw_business_data)

        # Insert google maps data into database
        insert_result = await insert_google_maps_data(db, processed_google_maps_data)

        # Return structured response with validated data
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Location data from Google Maps retrieved successfully",
            data={
                "google_maps_data": validated_response.model_dump() if validated_response else google_maps_data.get('data'),
                "field_descriptions": GOOGLE_MAPS_QA_MAPPING.get('field_descriptions', {}),
                "records_processed": insert_result.get('processed'),
                "records_deleted": insert_result.get('deleted')
            }
        )

    except Exception as e:
        logger.error(f"Error updating site data google maps: {e}", exc_info=True)
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error updating site data google maps: {str(e)}",
            data=None
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test with all question types from the schema
    request = GetLocationDataGoogleMapsForm(
        user_id=33,
        profile_id='a8535b0b-465b-4f52-b926-af7eacbf1d01',
        type='org',
        place_url="https://maps.app.goo.gl/QyUfJoPSUbupXbYx7"
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
