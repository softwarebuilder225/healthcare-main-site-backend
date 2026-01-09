"""
Handler for syncing Google Maps data to site tables.
This script retrieves data from SiteDataGoogleMaps for a given place_id
and populates KitsaSiteContact, KitsaSiteNameLocation, and SiteMedia tables.

Uses common/utils/google_maps/google_maps_qa_mapping.py for field mappings.
"""

import enum
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, delete, update
from sqlalchemy.dialects.postgresql import insert
from decimal import Decimal
import requests
from PIL import Image
from io import BytesIO
from fastapi import HTTPException, status

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import (
    KitsaSite, 
    KitsaSiteNameLocation, 
    KitsaSiteContact,
    SiteMedia
)
from common.sqlalchemy_models.user.org import (
    Organization,
    OrganizationContact,
    OrganizationMedia,
)
from common.sqlalchemy_models.sites.enums import MediaType
from common.sqlalchemy_models.sites.site_data import SiteDataGoogleMaps, SiteDataAnswerRegistry, SiteDataQuestionRegistry

from common.sqlalchemy_models.user.org_data import (
    OrgDataAnswerRegistry, 
    OrgDataQuestionRegistry
)
from common.utils.utils_photos import (
    validate_image_file, process_image, upload_photo_to_s3, 
    delete_s3_objects, list_profile_objects, generate_random_key,
    get_site_profile_prefix, get_org_profile_prefix
)
from common.utils.google_maps.sync_table_mapping import (
    CONTACT_MAPPING,
    SITE_LOCATION_MAPPING,
    ORG_LOCATION_MAPPING,
    MEDIA_MAPPING,
    DATA_ANSWER_REGISTRY_MAPPING,
    NUMERIC_FIELDS,
    DEFAULT_VALUES,
    SKIP_IF_EMPTY,
    get_mapped_value,
    get_nested_value,
    get_mapped_value_list
)

from common.utils.config_settings import get_settings
from profiles.common.google_maps.sync.iso_code_to_country_name_mapping import ISO_TO_COUNTRY_NAME

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Get application settings
settings = get_settings()
class ProfileType(enum.Enum):
    SITE = "site"
    ORG = "org" 

class SyncGoogleMapsDataForm(BaseModel):
    """Request model for syncing Google Maps data to site tables"""
    
    place_id                        : str = Field(..., description="Google Maps place_id")
    profile_id                      : str = Field(..., description="Profile ID of the site to sync data to")
    type                            : ProfileType = Field(ProfileType.SITE, description="Type of profile")
    
    # List of photo IDs to sync (if empty, sync first 10 photos)
    photo_ids                       : List[str] = Field([], description="List of photo IDs to sync from Google Maps data")

    # System fields
    user_id                         : Optional[int] = Field(None, description="User ID making the request")
    active_org_id                   : Optional[int] = Field(None, description="Active organization ID")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "place_id": "ChIJN1t_tDeuEmsRUsoyG83frY4",
                "type" : "site",
                "site_id": 46941,
                "photo_ids": ["123", "456", "789"]
            }
        }
    }


def parse_google_maps_data(records: List[SiteDataGoogleMaps]) -> Dict[str, Any]:
    """
    Parse Google Maps records and organize them by field names
    Returns a dictionary with field_name as keys and field_value as values
    """
    data_dict = {}
    
    for record in records:
        field_name = record.field_name
        field_value = record.field_value
        
        # Store the value - handle both simple and complex types
        data_dict[field_name] = field_value
    
    return data_dict


def convert_to_decimal(value: Any, field_name: str) -> Optional[Decimal]:
    """Convert value to Decimal, return None if invalid"""
    if value is None:
        return None
    try:
        result = Decimal(str(value))
        logger.debug(f"Converted {field_name}={value} to Decimal: {result}")
        return result
    except (ValueError, TypeError, Exception) as e:
        logger.warning(f"Could not convert {field_name}={value} to Decimal: {e}")
        return None


def convert_timestamp_to_datetime(timestamp: Any) -> Optional[datetime]:
    """Convert Unix timestamp to datetime"""
    if timestamp is None:
        return None
    try:
        if isinstance(timestamp, int):
            return datetime.fromtimestamp(timestamp)
        elif isinstance(timestamp, str) and timestamp.isdigit():
            return datetime.fromtimestamp(int(timestamp))
        else:
            # Try parsing as ISO string
            return datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
    except Exception as e:
        logger.warning(f"Could not convert timestamp {timestamp} to datetime: {e}")
        return None
    
def validate_answer_value(question, answer_value: Any) -> Dict[str, Any]:
    """
    Basic validation and formatting of answer value.
    Returns properly formatted value for storage in value_override.
    """
    if answer_value is None or answer_value == "" or answer_value == {}:
        return None
    
    # For multiselect_with_other format (JSON with standard/custom)
    if question.form_field_type and question.form_field_type.value == "multiselect_with_other":
        if isinstance(answer_value, dict):
            # Validate that only 'standard' and 'custom' keys are present
            allowed_keys = {"standard", "custom"}
            provided_keys = set(answer_value.keys())
            invalid_keys = provided_keys - allowed_keys
            
            if invalid_keys:
                logger.warning(f"Invalid keys {invalid_keys} in multiselect_with_other for {question.id}. Only 'standard' and 'custom' are allowed.")
                return None
            
            # Ensure standard and custom are lists if present
            if "standard" in answer_value and not isinstance(answer_value["standard"], list):
                logger.warning(f"'standard' must be a list for {question.id}")
                return None
            
            if "custom" in answer_value and not isinstance(answer_value["custom"], list):
                logger.warning(f"'custom' must be a list for {question.id}")
                return None
            
            # Validate standard values against allowed options
            if "standard" in answer_value and question.allowed_values and "options" in question.allowed_values:
                options = question.allowed_values["options"]
                if options and isinstance(options[0], dict):
                    valid_values = [opt["value"] for opt in options]
                else:
                    valid_values = options
                
                invalid_standard_values = [v for v in answer_value["standard"] if v not in valid_values]
                if invalid_standard_values:
                    logger.warning(f"Invalid standard values {invalid_standard_values} for {question.id}. Allowed values: {valid_values}")
                    return None
            
            return {"value": answer_value}
        
        elif isinstance(answer_value, list):
            # Convert list to multiselect_with_other format
            logger.info(f"Converting list to multiselect_with_other format for {question.id}")
            converted_value = {
                "standard": answer_value,
            }
            
            # Validate standard values against allowed options
            if question.allowed_values and "options" in question.allowed_values:
                options = question.allowed_values["options"]
                if options and isinstance(options[0], dict):
                    valid_values = [opt["value"] for opt in options]
                else:
                    valid_values = options
                
                invalid_standard_values = [v for v in answer_value if v not in valid_values]
                if invalid_standard_values:
                    logger.warning(f"Invalid standard values {invalid_standard_values} for {question.id}. Allowed values: {valid_values}")
                    return None
            
            return {"value": converted_value}
        else:
            logger.warning(f"multiselect_with_other expects dict with 'standard' and 'custom' keys for {question.id}, got {type(answer_value)}")
            return None
    
    # For array types (regular multiselect) - must be a list
    if question.answer_data_type and question.answer_data_type.value == "array":
        if not isinstance(answer_value, list):
            logger.warning(f"Array type expected for {question.id}, got {type(answer_value)}")
            return None
        
        # Validate against allowed values for regular multiselect
        if question.allowed_values and "options" in question.allowed_values:
            options = question.allowed_values["options"]
            
            # Extract valid values based on option format
            if options and isinstance(options[0], dict):
                valid_values = [opt["value"] for opt in options]
            else:
                valid_values = options
            
            # Check if all values are valid
            invalid_values = [v for v in answer_value if v not in valid_values]
            if invalid_values:
                logger.warning(f"Invalid values {invalid_values} for {question.id}. Allowed values: {valid_values}")
                return None
        
        return {"value": answer_value}
    
    # For boolean type
    if question.answer_data_type and question.answer_data_type.value == "boolean":
        if isinstance(answer_value, bool):
            return {"value": answer_value}
        # Convert string to boolean
        if isinstance(answer_value, str):
            return {"value": answer_value.lower() in ["true", "yes", "1"]}
        # Reject other types
        logger.warning(f"Boolean type expected for {question.id}, got {type(answer_value)}")
        return None
    
    # For integer/number types
    if question.answer_data_type and question.answer_data_type.value in ["integer", "float"]:
        # Check if it's already the correct numeric type
        if question.answer_data_type.value == "integer":
            if isinstance(answer_value, bool):
                # Reject boolean as integer
                logger.warning(f"Integer type expected for {question.id}, got boolean")
                return None
            if isinstance(answer_value, int):
                return {"value": answer_value}
        else:  # float
            if isinstance(answer_value, (int, float)) and not isinstance(answer_value, bool):
                return {"value": float(answer_value)}
        
        # Try to convert from string
        try:
            if question.answer_data_type.value == "integer":
                return {"value": int(answer_value)}
            else:
                return {"value": float(answer_value)}
        except (ValueError, TypeError):
            logger.warning(f"Invalid number format for {question.id}: {answer_value}")
            return None
    
    # For string/text types
    if question.answer_data_type and question.answer_data_type.value == "string":
        if not isinstance(answer_value, str):
            logger.warning(f"String type expected for {question.id}, got {type(answer_value)}")
            # Try to convert to string
            try:
                answer_value = str(answer_value)
            except:
                return None
        # For Google Maps source, wrap in standard format
        return {"value": {"standard": answer_value}}
    
    # Default: wrap value (for json and other types)
    return {"value": answer_value}


def _map_contact_data(data: Dict[str, Any], id_key: str, id_value: int) -> Dict[str, Any]:
    """Helper function to map contact data from Google Maps"""
    contact_data = {id_key: id_value}
    
    # Map website_url
    website = get_mapped_value(data, CONTACT_MAPPING['website_url'])
    if website:
        contact_data['website_url'] = str(website)
    
    # Map phone number
    phone = get_mapped_value(data, CONTACT_MAPPING['phone'])
    if phone:
        contact_data['phone'] = str(phone)
    
    # Map email
    email = get_mapped_value(data, CONTACT_MAPPING['email'])
    if email:
        # If email is a list, take the first one
        if isinstance(email, list) and len(email) > 0:
            contact_data['email'] = str(email[0])
        elif isinstance(email, str):
            contact_data['email'] = email
    
    # Map primary_contact_info (JSONB)
    if CONTACT_MAPPING['primary_contact_info']:
        primary_info = get_mapped_value(data, CONTACT_MAPPING['primary_contact_info'])
        if primary_info:
            contact_data['primary_contact_info'] = primary_info
    
    # Map secondary_contact_info (JSONB)
    if CONTACT_MAPPING['secondary_contact_info']:
        secondary_info = get_mapped_value(data, CONTACT_MAPPING['secondary_contact_info'])
        if secondary_info:
            contact_data['secondary_contact_info'] = secondary_info
    
    return contact_data


async def sync_contact_info(session, id: int, data: Dict[str, Any], is_org: bool) -> Dict[str, Any]:
    """
    Sync contact information to KitsaSiteContact or OrganizationContact table using mapping configuration
    """
    try:
        # Determine table type and constraint
        if is_org:
            id_key = 'org_id'
            table_class = OrganizationContact
            constraint = 'uq_users_organization_contact'
            entity_type = 'org_id'
        else:
            id_key = 'site_id'
            table_class = KitsaSiteContact
            constraint = 'uq_sites_site_contact'
            entity_type = 'site_id'
        
        # Map contact data using helper function
        contact_data = _map_contact_data(data, id_key, id)
        
        # Upsert contact data
        if len(contact_data) > 1:  # More than just the id field
            stmt = insert(table_class).values(**contact_data)
            stmt = stmt.on_conflict_do_update(
                constraint=constraint,
                set_={
                    'website_url': stmt.excluded.website_url,
                    'phone': stmt.excluded.phone,
                    'email': stmt.excluded.email,
                    'primary_contact_info': stmt.excluded.primary_contact_info,
                    'secondary_contact_info': stmt.excluded.secondary_contact_info
                }
            )
            await session.execute(stmt)
            await session.commit()
            
            logger.info(f"Contact info synced for {entity_type}: {id} - {len(contact_data)-1} fields")
            return {
                "success": True, 
                "message": f"Contact info synced: {len(contact_data)-1} fields", 
                "fields": list(contact_data.keys())
            }
        else:
            logger.info(f"No contact info found to sync for {entity_type}: {id}")
            return {"success": True, "message": "No contact info to sync"}
            
    except Exception as e:
        logger.error(f"Error syncing contact info: {e}")
        await session.rollback()
        raise




def _map_location_fields(data: Dict[str, Any], field_mappings: Dict[str, List[str]]) -> Dict[str, Any]:
    """Helper function to map location fields from Google Maps"""
    location_data = {}
    
    for db_field, mapping_list in field_mappings.items():
        value = get_mapped_value(data, mapping_list)
        if value:
            # Skip if in SKIP_IF_EMPTY and value is empty
            if db_field in SKIP_IF_EMPTY and (value == '' or value is None):
                continue
            location_data[db_field] = str(value)
    country_name = ISO_TO_COUNTRY_NAME.get(location_data.get('country'))
    if country_name:
        location_data['country'] = country_name
    else:
        raise KeyError("Country ISO code not found in mapping.")
    return location_data


async def sync_location_info(session, id: int, place_id: str, data: Dict[str, Any], is_org: bool) -> Dict[str, Any]:
    """
    Sync location information to KitsaSiteNameLocation or Organization table using mapping configuration
    """
    try:
        if is_org:
            # Organization: location fields are in the Organization table itself
            field_mappings = {
                'address1': ORG_LOCATION_MAPPING['address1'],
                'address2': ORG_LOCATION_MAPPING['address2'],
                'city': ORG_LOCATION_MAPPING['city'],
                'state': ORG_LOCATION_MAPPING['state'],
                'postal_code': ORG_LOCATION_MAPPING['postal_code'],
                'country': ORG_LOCATION_MAPPING['country']
            }
            
            location_data = _map_location_fields(data, field_mappings)
            
            # Map coordinates
            latitude = get_mapped_value(data, ORG_LOCATION_MAPPING['latitude'])
            if latitude is not None:
                location_data['latitude'] = convert_to_decimal(latitude, 'latitude')
            
            longitude = get_mapped_value(data, ORG_LOCATION_MAPPING['longitude'])
            if longitude is not None:
                location_data['longitude'] = convert_to_decimal(longitude, 'longitude')
            
            # Update organization table
            if location_data:  # Only update if we have data to update
                stmt = update(Organization).where(
                    Organization.id == id
                ).values(**location_data)
                
                await session.execute(stmt)
                await session.commit()

                logger.info(f"Location info synced for org_id: {id} - {len(location_data)} fields")
                return {
                    "success": True, 
                    "message": f"Location info synced: {len(location_data)} fields", 
                    "fields": list(location_data.keys())
                }
            else: 
                logger.info(f"No location info found to sync for org_id: {id}")
                return {"success": True, "message": "No location info to sync"}
        
        else:
            # Site: location fields are in KitsaSiteNameLocation table
            location_data = {
                'site_id': id,
                'google_place_id': place_id
            }
            
            # Map name (required field)
            name = get_mapped_value(data, SITE_LOCATION_MAPPING['name'])
            if name:
                location_data['name'] = str(name)
            else:
                # Name is required - check existing or use site_id
                existing_location = await session.execute(
                    select(KitsaSiteNameLocation.name).where(
                        KitsaSiteNameLocation.site_id == id
                    )
                )
                existing = existing_location.scalar()
                location_data['name'] = existing if existing else f"Location {id}"
            
            # Map other fields
            field_mappings = {
                'alternate_name': SITE_LOCATION_MAPPING['alternate_name'],
                'address': SITE_LOCATION_MAPPING['address'],
                'address2': SITE_LOCATION_MAPPING['address2'],
                'city': SITE_LOCATION_MAPPING['city'],
                'state': SITE_LOCATION_MAPPING['state'],
                'zip': SITE_LOCATION_MAPPING['zip'],
                'country': SITE_LOCATION_MAPPING['country']
            }
            
            location_data.update(_map_location_fields(data, field_mappings))
            
            # Map coordinates
            latitude = get_mapped_value(data, SITE_LOCATION_MAPPING['latitude'])
            if latitude is not None:
                location_data['latitude'] = convert_to_decimal(latitude, 'latitude')
            
            longitude = get_mapped_value(data, SITE_LOCATION_MAPPING['longitude'])
            if longitude is not None:
                location_data['longitude'] = convert_to_decimal(longitude, 'longitude')
            
            # Check if location exists for this site_id
            # Note: Cannot use ON CONFLICT with deferrable constraints, so we do manual upsert
            existing_location_query = select(KitsaSiteNameLocation).where(
                KitsaSiteNameLocation.site_id == id
            )
            existing_location_result = await session.execute(existing_location_query)
            existing_location = existing_location_result.scalars().first()
            
            if existing_location:
                # Update existing location
                update_stmt = update(KitsaSiteNameLocation).where(
                    KitsaSiteNameLocation.site_id == id
                ).values(**{k: v for k, v in location_data.items() if k != 'site_id'})
                await session.execute(update_stmt)
            else:
                # Insert new location
                new_location = KitsaSiteNameLocation(**location_data)
                session.add(new_location)
            
            await session.commit()
            
            logger.info(f"Location info synced for site_id: {id} - {len(location_data)} fields")
            return {
                "success": True, 
                "message": f"Location info synced: {len(location_data)} fields", 
                "fields": list(location_data.keys())
            }
            
    except Exception as e:
        logger.error(f"Error syncing location info: {e}")
        await session.rollback()
        raise



def _get_photos_from_data(data: Dict[str, Any], photo_ids: List[str]) -> List[Dict[str, Any]]:
    """Helper function to extract and filter photos from Google Maps data"""
    photos = []
    for array_field in MEDIA_MAPPING['photo_arrays']:
        photo_data = data.get(array_field)
        if photo_data:
            if isinstance(photo_data, list):
                photos.extend(photo_data)
                logger.info(f"Found photos array in field '{array_field}' with {len(photos)} photos")
                break
            elif isinstance(photo_data, dict):
                # Single photo object, convert to list
                photos.append(photo_data)
                logger.info(f"Found single photo object in field '{array_field}'")
                break
    
    if not photos:
        return []
    
    # Filter photos if photo_ids provided
    if photo_ids:
        filtered_photos = []
        for photo in photos:
            photo_id = get_mapped_value(photo, MEDIA_MAPPING['file_metadata'].get('photo_id', []))
            if photo_id and str(photo_id) in map(str, photo_ids):
                filtered_photos.append(photo)
        photos = filtered_photos
        logger.info(f"Filtered photos to {len(photos)} based on provided photo_ids")
    else:
        # Limit to first 10 photos if no photo_ids provided
        photos = photos[:10]
        logger.info(f"No photo_ids provided, limiting to first {len(photos)} photos")
    
    return photos


def _map_media_metadata(photo: Dict[str, Any], idx: int, id_key: str, id_value: int) -> Dict[str, Any]:
    """Helper function to map media metadata from photo object"""
    media_data = {
        id_key: id_value,
        'media_order': idx + 1,
        'is_primary': (idx == 0),  # First photo is primary
        'is_active': DEFAULT_VALUES.get('is_active', True),
        'source': DEFAULT_VALUES.get('source', 'Google Maps')
    }
    
    # Map media_type
    media_type_value = get_mapped_value(photo, MEDIA_MAPPING.get('media_type', []))
    if media_type_value:
        # Convert type string to MediaType enum
        type_str = str(media_type_value).upper()
        if type_str == 'PHOTO' or type_str == 'STREET_VIEW':
            media_data['media_type'] = MediaType.PHOTO
        elif type_str == 'VIDEO':
            media_data['media_type'] = MediaType.VIDEO
        else:
            media_data['media_type'] = MediaType.PHOTO
    else:
        media_data['media_type'] = MediaType.PHOTO

    # Map optional fields
    title = get_mapped_value(photo, MEDIA_MAPPING.get('title', []))
    if title and 'title' not in SKIP_IF_EMPTY:
        media_data['title'] = str(title)
    
    description = get_mapped_value(photo, MEDIA_MAPPING.get('description', []))
    if description and 'description' not in SKIP_IF_EMPTY:
        media_data['description'] = str(description)
    
    source = get_mapped_value(photo, MEDIA_MAPPING.get('source', []))
    if source:
        media_data['source'] = str(source)
    
    source_url = get_mapped_value(photo, MEDIA_MAPPING.get('source_url', []))
    if source_url:
        media_data['source_url'] = str(source_url)
    
    # Map latitude/longitude to media table if available
    latitude_value = get_mapped_value(photo, MEDIA_MAPPING.get('latitude', []))
    if latitude_value is not None:
        media_data['latitude'] = convert_to_decimal(latitude_value, 'latitude')
    
    longitude_value = get_mapped_value(photo, MEDIA_MAPPING.get('longitude', []))
    if longitude_value is not None:
        media_data['longitude'] = convert_to_decimal(longitude_value, 'longitude')
    
    # Map source_timestamp
    timestamp_value = get_mapped_value(photo, MEDIA_MAPPING.get('source_timestamp', []))
    if timestamp_value:
        media_data['source_timestamp'] = convert_timestamp_to_datetime(timestamp_value)
    
    return media_data


async def _delete_existing_photos(session, id: int, media_table, id_key: str, entity_type: str):
    """Helper function to delete existing photos from S3 and database"""
    logger.info(f"Processing deletion of existing photos for {entity_type}: {id}")
    
    # Build query dynamically based on id_key
    photos_to_delete_query = select(media_table).where(
        getattr(media_table, id_key) == id,
        media_table.media_type == MediaType.PHOTO
    )
    photos_to_delete_result = await session.execute(photos_to_delete_query)
    photos_to_delete = photos_to_delete_result.scalars().all()

    s3_objects_to_delete = []
    if photos_to_delete:
        for photo in photos_to_delete:
            if photo.url:
                s3_objects_to_delete.append(photo.url)
            if photo.thumbnail_url:
                s3_objects_to_delete.append(photo.thumbnail_url)
            if photo.medium_url:
                s3_objects_to_delete.append(photo.medium_url)

    if s3_objects_to_delete:
        logger.info(f"Deleting {len(s3_objects_to_delete)} photos from S3")
        delete_s3_objects(s3_objects_to_delete)
        logger.info("S3 documents deleted successfully")

    # Delete from database
    delete_stmt = delete(media_table).where(
        getattr(media_table, id_key) == id,
        media_table.media_type == MediaType.PHOTO
    )
    await session.execute(delete_stmt)
    logger.info(f"Deleted {len(photos_to_delete)} {entity_type} media records from database")


def _process_and_upload_image(file_data: bytes, path_id: str, idx: int, upload_key: str, is_org: bool) -> Dict[str, str]:
    """Helper function to process and upload image variants to S3
    
    Args:
        file_data: Image file data as bytes
        path_id: Identifier for S3 path - for sites: kitsa_id string, for orgs: numeric org_id as string
        idx: Photo index
        upload_key: Random key for upload
        is_org: Whether this is for an organization
    """
    uploaded_urls = {}
    
    # Get base prefix using helper functions
    if is_org:
        base_prefix = get_org_profile_prefix(int(path_id))  # Returns "public/org_profile/{org_id}/"
    else:
        base_prefix = get_site_profile_prefix(path_id)  # Returns "public/site_profile/{kitsa_id}/"
    
    # Define image variants to process
    image_variants = [
        ("original", settings.PROFILE_ORIGINAL_MAX_SIZE, 100),
        ("thumbnail", settings.PROFILE_THUMBNAIL_SIZES["small"], 100),
        ("medium", settings.PROFILE_THUMBNAIL_SIZES["medium"], 100)
    ]

    for variant_name, size, quality in image_variants:
        # Process image
        processed_data = process_image(file_data, size, quality=quality)
        
        # Generate CloudFront path using base prefix
        cloudfront_path = f"{base_prefix}{idx+1}/{upload_key}/photo_{variant_name}.webp"
        
        # For S3 upload, we need to add the "public/" prefix if not already there
        # The helper functions return paths with "public/" prefix, so we can use directly
        s3_key = f"{base_prefix}{idx+1}/{upload_key}/photo_{variant_name}.webp"
        
        logger.debug(f"CloudFront path: {cloudfront_path}")
        logger.debug(f"S3 key for upload: {s3_key}")
        
        # Upload to S3
        if not upload_photo_to_s3(processed_data, s3_key):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to upload {variant_name} image for photo {idx+1}"
            )
        
        # Store CloudFront path (not full URL)
        uploaded_urls[variant_name] = cloudfront_path
        logger.info(f"Uploaded {variant_name} image for photo {idx+1} with key: {cloudfront_path}")
    
    return uploaded_urls




async def sync_media_info(session, site_id: int, path_id: str, photo_ids: List[str], data: Dict[str, Any], is_org: bool) -> Dict[str, Any]:
    """
    Sync media (photos) information to SiteMedia or OrganizationMedia table using mapping configuration.
    
    Handles photos array structure where each photo object contains fields
    defined in MEDIA_MAPPING.
    
    Args:
        session: Database session
        site_id: Site ID or Org ID (integer)
        path_id: Identifier for S3 path - for sites: kitsa_id string, for orgs: numeric org_id as string
        photo_ids: List of photo IDs to sync
        data: Parsed Google Maps data dictionary
        is_org: Whether this is for an organization (True) or site (False)
    """
    try:
        # Determine table types and keys based on entity type
        if is_org:
            id_key = 'org_id'
            media_table = OrganizationMedia
            entity_type = 'org'
            profile_type = "org_profile"
        else:
            id_key = 'site_id'
            media_table = SiteMedia
            entity_type = 'site'
            profile_type = "site_profile"
        
        # Get and filter photos using helper function
        photos = _get_photos_from_data(data, photo_ids)
        
        if not photos:
            logger.info(f"No photos found to sync for {entity_type}_id: {site_id}")
            return {"success": True, "message": "No media to sync"}
        
        # Delete existing photos using helper function
        await _delete_existing_photos(session, site_id, media_table, id_key, entity_type)
        
        # Process each photo and insert new records
        uploaded_photos = []
        
        for idx, photo in enumerate(photos):
            if not isinstance(photo, dict):
                logger.warning(f"Skipping photo at index {idx} - not a dict object")
                continue
            
            # Map media metadata using helper function
            media_data = _map_media_metadata(photo, idx, id_key, site_id)
            
            # Get URL from photo
            url = get_mapped_value(photo, MEDIA_MAPPING.get('url', []))
            if not url:
                logger.warning(f"Skipping photo at index {idx} - no URL found")
                continue
            
            try:
                # Download the image from URL
                response = requests.get(url)
                response.raise_for_status()
                file_data = response.content
                
                # Validate file size
                if len(file_data) > settings.PROFILE_MAX_FILE_SIZE:
                    logger.warning(f"Skipping photo at index {idx} - file too large ({len(file_data)} bytes)")
                    continue
                
                # Validate it's a valid image
                try:
                    image = Image.open(BytesIO(file_data))
                    image.verify()
                    # Re-open since verify() closes the file
                    image = Image.open(BytesIO(file_data))
                except Exception as e:
                    logger.warning(f"Skipping photo at index {idx} - invalid image: {e}")
                    continue
                
                # Generate unique filename base
                upload_key = generate_random_key()
                
                # Process and upload images using helper function
                try:
                    uploaded_urls = _process_and_upload_image(file_data, path_id, idx, upload_key, is_org)
                except HTTPException as upload_error:
                    # Clean up any previously uploaded files for this batch (NOT existing photos)
                    logger.error(f"Upload failed for photo {idx+1}, cleaning up {len(uploaded_photos)} previously uploaded photos")
                    
                    for prev_photo in uploaded_photos:
                        prev_photo_id = prev_photo["photo_id"]
                        prev_upload_key = prev_photo["upload_key"]
                        
                        # Build cleanup prefix using helper functions
                        if is_org:
                            # For orgs: public/org_profile/{org_id}/{photo_id}/{upload_key}/
                            base_prefix = get_org_profile_prefix(int(path_id))  # Returns "public/org_profile/{org_id}/"
                            cleanup_prefix = f"{base_prefix}{prev_photo_id}/{prev_upload_key}/"
                        else:
                            # For sites: public/site_profile/{kitsa_id}/{photo_id}/{upload_key}/
                            base_prefix = get_site_profile_prefix(path_id)  # Returns "public/site_profile/{kitsa_id}/"
                            cleanup_prefix = f"{base_prefix}{prev_photo_id}/{prev_upload_key}/"
                        
                        prev_objects = list_profile_objects(cleanup_prefix)
                        if prev_objects:
                            logger.info(f"Cleaning up {len(prev_objects)} newly uploaded objects for failed batch")
                            delete_s3_objects(prev_objects)
                    
                    # Re-raise the exception to stop processing
                    raise upload_error
                
                # Create media record (dynamically choose the right table)
                media_record = media_table(
                    **{id_key: site_id},  # Dynamically set site_id or org_id
                    media_type=media_data.get('media_type', MediaType.PHOTO),
                    media_order=idx+1,
                    title=media_data.get('title', ''),
                    description=media_data.get('description', ''),
                    url=uploaded_urls["original"],
                    thumbnail_url=uploaded_urls["thumbnail"],
                    medium_url=uploaded_urls["medium"],
                    source=media_data.get('source', 'Google Maps'),
                    source_url=media_data.get('source_url', ''),
                    latitude=media_data.get('latitude'),
                    longitude=media_data.get('longitude'),
                    source_timestamp=media_data.get('source_timestamp'),
                    is_primary=media_data.get('is_primary', False),
                    is_active=media_data.get('is_active', True),
                    file_metadata={}
                )
                
                session.add(media_record)
                
                # Store info for response
                uploaded_photos.append({
                    "photo_id": idx + 1,
                    "title": media_data.get('title', ''),
                    "description": media_data.get('description', ''),
                    "is_primary": media_data.get('is_primary', False),
                    "urls": {
                        "original": settings.s3_key_to_datastore_url(uploaded_urls["original"]),
                        "thumbnail": settings.s3_key_to_datastore_url(uploaded_urls["thumbnail"]),
                        "medium": settings.s3_key_to_datastore_url(uploaded_urls["medium"])
                    },
                    "upload_key": upload_key
                })
            
            except Exception as e:
                logger.error(f"Error processing photo at index {idx}: {e}")
                # Continue with next photo instead of failing entire batch
                continue
        
        await session.commit()
        logger.info(f"Successfully uploaded {len(uploaded_photos)} photos for {entity_type} {site_id}")

        return {
            "success": True, 
            "message": f"Synced {len(uploaded_photos)} media records", 
            "count": len(uploaded_photos)
        }
            
    except Exception as e:
        logger.error(f"Error syncing media info: {e}")
        await session.rollback()
        raise




def _extract_registry_answers(data: Dict[str, Any]) -> Dict[str, Any]:
    """Helper function to extract registry answers from Google Maps data"""
    registry_answers_data = {}
    
    for question_id, search_fields in DATA_ANSWER_REGISTRY_MAPPING.items():
        if isinstance(search_fields, str):
            answer_value = get_mapped_value(data, [search_fields])
        elif isinstance(search_fields, list):
            answer_value = get_mapped_value_list(data, search_fields)
        else:
            answer_value = None
            logger.warning(f"No mapping found for question_id: {question_id}")
            continue

        if answer_value is not None:
            # Store as plain value - validate_answer_value will wrap it properly
            registry_answers_data[question_id] = answer_value
    
    return registry_answers_data


async def sync_registry_answers(session, id: int, place_id: str, data: Dict[str, Any], is_org: bool) -> Dict[str, Any]:
    """
    Sync registry question answers to SiteDataAnswerRegistry or OrgDataAnswerRegistry table using mapping configuration
    """
    try:
        # Determine table types and keys based on entity type
        if is_org:
            id_key = 'org_id'
            answer_table = OrgDataAnswerRegistry
            question_table = OrgDataQuestionRegistry
            value_field = 'value_google'  # Orgs use value_google for Google Maps data
            entity_type = 'org'
        else:
            id_key = 'site_id'
            answer_table = SiteDataAnswerRegistry
            question_table = SiteDataQuestionRegistry
            value_field = 'value_google'  # Sites use value_google
            entity_type = 'site'
        
        logger.info(f"Syncing registry answers for {entity_type}_id: {id}")
        
        # Extract registry answers using helper function
        registry_answers_data = _extract_registry_answers(data)
        
        print(f"Registry answers data to sync: {registry_answers_data}")

        if not registry_answers_data:
            logger.info(f"No registry answers found to sync for {entity_type}_id: {id}")
            return {"success": True, "message": "No registry answers to sync"}
        
        # Get question details for validation
        question_names = list(registry_answers_data.keys())
        
        # Get full question details for validation
        questions_query = select(question_table).where(
            and_(
                question_table.id.in_(question_names),
                question_table.is_active == True
            )
        )
        questions_result = await session.execute(questions_query)
        questions = {q.id: q for q in questions_result.scalars().all()}
        
        # Check for invalid question names
        invalid_question_names = set(question_names) - set(questions.keys())
        if invalid_question_names:
            return {"success": False, "message": f"Invalid question names: {list(invalid_question_names)}"}

        # Reset the existing answers to empty before updating (same for both sites and orgs)
        reset_values = {value_field: {}}
            
        reset_stmt = update(answer_table).where(
            getattr(answer_table, id_key) == id
        ).values(**reset_values)

        await session.execute(reset_stmt)

        # Process and validate each answer
        updated_answers = []
        validation_warnings = []
        
        for question_name, answer_value in registry_answers_data.items():
            question = questions[question_name]
            
            # Validate and format the answer
            formatted_value = validate_answer_value(question, answer_value)
            
            if formatted_value is None:
                validation_warnings.append(f"Skipped invalid value for {question_name}")
                continue
            
            # Prepare upsert values (same for both sites and orgs)
            upsert_values = {
                id_key: id,
                'question_id': question.id,
                value_field: formatted_value,
                'source_id_google': place_id,
                'is_active': True
            }
            
            # Use PostgreSQL UPSERT
            upsert_stmt = insert(answer_table).values(**upsert_values)
            
            # Prepare conflict update values (same for both sites and orgs)
            conflict_values = {
                value_field: formatted_value,
                'source_id_google': place_id
            }
            
            # On conflict, update the value fields
            upsert_stmt = upsert_stmt.on_conflict_do_update(
                index_elements=[id_key, 'question_id'],
                set_=conflict_values
            )
            
            await session.execute(upsert_stmt)
            updated_answers.append({
                "question_name": question_name,
                "question_id": question.id
            })

        await session.commit()

        logger.info(f"Updated {len(updated_answers)} registry answers for {entity_type}_id: {id}")
        return {
            "success": True,
            "message": f"Updated {len(updated_answers)} registry answers",
            "updated_answers": updated_answers
        }

    except Exception as e:
        logger.error(f"Error syncing registry answers: {e}")
        await session.rollback()
        raise


async def handler(form: SyncGoogleMapsDataForm, db: DBSession):
    """
    Main handler for syncing Google Maps data to site or organization tables
    """
    try:
        place_id = form.place_id
        profile_id = form.profile_id
        profile_type = form.type
        photo_ids = form.photo_ids

        is_org = (profile_type == ProfileType.ORG)
        entity_type = "Organization" if is_org else "Site"
        
        # 1. Verify site or organization exists and get entity data
        if is_org:
            entity_query = select(Organization).where(Organization.profile_id == profile_id)
            entity_result = await db.execute(entity_query)
            entity = entity_result.scalars().first()
            
            if not entity:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"{entity_type} with profile ID {profile_id} not found",
                    data=None
                )
            
            entity_id = entity.id
            # Orgs use numeric org_id for S3 paths, not profile_id
            entity_path_id = str(entity.id)
        else:
            entity_query = select(KitsaSite).where(KitsaSite.profile_id == profile_id)
            entity_result = await db.execute(entity_query)
            entity = entity_result.scalars().first()
            
            if not entity:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"{entity_type} with profile ID {profile_id} not found",
                    data=None
                )
            
            # Extract data early to avoid lazy loading issues after rollbacks
            entity_id = entity.id
            # Sites use kitsa_id (string format like 'dana-farber-mas-boston-massachusetts-a724c1')
            entity_path_id = entity.kitsa_id
        
        # 2. Fetch Google Maps data for the given place_id
        google_maps_query = select(SiteDataGoogleMaps).where(
            SiteDataGoogleMaps.place_id == place_id
        )
        google_maps_result = await db.execute(google_maps_query)
        google_maps_records = google_maps_result.scalars().all()
        
        if not google_maps_records:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"No Google Maps data found for place_id: {place_id}",
                data=None
            )
        
        logger.info(f"Found {len(google_maps_records)} Google Maps records for place_id: {place_id}")
        
        # 3. Parse the data into a dictionary
        parsed_data = parse_google_maps_data(google_maps_records)
        
        # 4. Sync data to appropriate tables
        results = {
            'contact': None,
            'location': None,
            'media': None,
            'registry_answers': None
        }

        # Sync contact info from Google Maps data
        try:
            results['contact'] = await sync_contact_info(db, entity_id, parsed_data, is_org)
        except Exception as e:
            logger.error(f"Failed to sync contact info: {e}")
            results['contact'] = {"success": False, "error": str(e)}

        # Sync Location info from Google Maps data
        try:
            results['location'] = await sync_location_info(db, entity_id, place_id, parsed_data, is_org)
        except Exception as e:
            logger.error(f"Failed to sync location info: {e}")
            results['location'] = {"success": False, "error": str(e)}
        
        # Sync Media info from Google Maps data
        try:
            results['media'] = await sync_media_info(db, entity_id, entity_path_id, photo_ids, parsed_data, is_org)
        except Exception as e:
            logger.error(f"Failed to sync media info: {e}")
            results['media'] = {"success": False, "error": str(e)}

        # Sync Registry question answers
        try:
            results['registry_answers'] = await sync_registry_answers(db, entity_id, place_id, parsed_data, is_org)
        except Exception as e:
            logger.error(f"Failed to sync registry answers: {e}")
            results['registry_answers'] = {"success": False, "error": str(e)}

        # 5. Prepare response
        success_count = sum(1 for r in results.values() if r and r.get('success'))
        total_count = len(results)
        
        if success_count == 0:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Failed to sync any data to {entity_type.lower()} tables",
                data=results
            )
        elif success_count < total_count:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=f"Partially synced data: {success_count}/{total_count} operations successful",
                data=results
            )
        else:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=f"Successfully synced Google Maps data to {entity_type.lower()} tables",
                data=results
            )
    
    except Exception as e:
        logger.error(f"Error in sync handler: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error syncing Google Maps data: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test the sync functionality
    request = SyncGoogleMapsDataForm(
        place_id="ChIJa31QjA73wokRmpOuNpYQCEM",
        profile_id='1051-riverside-new-york-new-york-5a5e01',
        type = 'site',
        # photo_ids = [
        #     "AF1QipNPXS84iZtlV55krg96vHTNw4dH7G2PsOGeURIA",
        #     "oYbeIw2gnqCM40xnwUeMbg",
        #     "AF1QipNaGyJAcvFC670yEr_ZxCb7BJISFo6KRP8_d8xI",
        #     "AF1QipMcqThP-6tX-M2yoB411D6Pjbon3uLhAsYkOypG",
        #     "AF1QipNOlKJ-9hfYFhmLGo8edSzZ4ieRcKq7HAHZDBsu",
        #     "AF1QipNK3MqzpJXI_UH6oTb0B0VoKLlPcdFVdHnvKkKp",
        #     "CIHM0ogKEICAgICB8vDDXQ",
        #     "AF1QipPzv9mw5PFdk1xlDtc2r21DCahDRmmnSpYXXMAE",
        #     "AF1QipNM0B--FxIytMZZ3rLTyClMg9fHhx07EUc6fRU0",
        #     "AF1QipNU5rLdYoo2QXjPBKUurgWSAQyLpM-ZXTSXtSSi"
        # ],
        user_id=33
    )
    result = test_handler(handler, request, stage='dev')
    print(result)