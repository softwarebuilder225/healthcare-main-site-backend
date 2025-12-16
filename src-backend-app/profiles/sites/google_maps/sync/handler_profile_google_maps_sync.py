"""
Handler for syncing Google Maps data to site tables.
This script retrieves data from SiteDataGoogleMaps for a given place_id
and populates KitsaSiteContact, KitsaSiteNameLocation, and SiteMedia tables.

Uses common/utils/google_maps/google_maps_qa_mapping.py for field mappings.
"""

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
from common.sqlalchemy_models.sites.enums import MediaType
from common.sqlalchemy_models.sites.site_data import SiteDataGoogleMaps, SiteDataAnswerRegistry, SiteDataQuestionRegistry

from common.utils.utils_photos import (
    validate_image_file, process_image, upload_photo_to_s3, 
    delete_s3_objects, list_profile_objects, generate_random_key,
    get_site_profile_prefix
)
from common.utils.google_maps.sync_table_mapping import (
    CONTACT_MAPPING,
    SITE_LOCATION_MAPPING,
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

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Get application settings
settings = get_settings()


class SyncGoogleMapsDataForm(BaseModel):
    """Request model for syncing Google Maps data to site tables"""
    
    place_id                        : str = Field(..., description="Google Maps place_id")
    profile_id                      : str = Field(..., description="Profile ID of the site to sync data to")
    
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
    
def validate_answer_value(question: SiteDataQuestionRegistry, answer_value: Any) -> Dict[str, Any]:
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


async def sync_contact_info(session, site_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Sync contact information to KitsaSiteContact table using mapping configuration
    """
    try:
        contact_data = {'site_id': site_id}
        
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
        
        # Upsert contact data
        if len(contact_data) > 1:  # More than just site_id
            stmt = insert(KitsaSiteContact).values(**contact_data)
            stmt = stmt.on_conflict_do_update(
                constraint='uq_sites_site_contact',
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
            
            logger.info(f"Contact info synced for site_id: {site_id} - {len(contact_data)-1} fields")
            return {
                "success": True, 
                "message": f"Contact info synced: {len(contact_data)-1} fields", 
                "fields": list(contact_data.keys())
            }
        else:
            logger.info(f"No contact info found to sync for site_id: {site_id}")
            return {"success": True, "message": "No contact info to sync"}
            
    except Exception as e:
        logger.error(f"Error syncing contact info: {e}")
        await session.rollback()
        raise


async def sync_location_info(session, site_id: int, place_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Sync location information to KitsaSiteNameLocation table using mapping configuration
    """
    try:
        location_data = {
            'site_id': site_id,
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
                    KitsaSiteNameLocation.site_id == site_id
                )
            )
            existing = existing_location.scalar()
            location_data['name'] = existing if existing else f"Location {site_id}"
        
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
        
        for db_field, mapping_list in field_mappings.items():
            value = get_mapped_value(data, mapping_list)
            if value:
                # Skip if in SKIP_IF_EMPTY and value is empty
                if db_field in SKIP_IF_EMPTY and (value == '' or value is None):
                    continue
                location_data[db_field] = str(value)
        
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
            KitsaSiteNameLocation.site_id == site_id
        )
        existing_location_result = await session.execute(existing_location_query)
        existing_location = existing_location_result.scalars().first()
        
        if existing_location:
            # Update existing location
            update_stmt = update(KitsaSiteNameLocation).where(
                KitsaSiteNameLocation.site_id == site_id
            ).values(**{k: v for k, v in location_data.items() if k != 'site_id'})
            await session.execute(update_stmt)
        else:
            # Insert new location
            new_location = KitsaSiteNameLocation(**location_data)
            session.add(new_location)
        
        await session.commit()
        
        logger.info(f"Location info synced for site_id: {site_id} - {len(location_data)} fields")
        return {
            "success": True, 
            "message": f"Location info synced: {len(location_data)} fields", 
            "fields": list(location_data.keys())
        }
            
    except Exception as e:
        logger.error(f"Error syncing location info: {e}")
        await session.rollback()
        raise


async def sync_media_info(session, site_id: int, kitsa_id: str, photo_ids: List[str], data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Sync media (photos) information to SiteMedia table using mapping configuration.
    
    Handles photos array structure where each photo object contains fields
    defined in SITE_MEDIA_MAPPING.
    
    Args:
        session: Database session
        site_id: Site ID (integer)
        kitsa_id: Site Kitsa ID (string)
        photo_ids: List of photo IDs to sync
        data: Parsed Google Maps data dictionary
    """
    try:
        
        # Get photos array from data using mapping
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
            logger.info(f"No photos found to sync for site_id: {site_id}")
            return {"success": True, "message": "No media to sync"}
        
        # if photo_ids provided, filter photos to only those IDs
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
        

        if photos:
            # Delete photos for this site_id before inserting new ones
            logger.info(f"Processing deletion of existing photos for site_id: {site_id}")
            # Get the photos to delete
            photos_to_delete_query = select(SiteMedia).where(
                SiteMedia.site_id == site_id,
                SiteMedia.media_type == MediaType.PHOTO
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
            delete_stmt = delete(SiteMedia).where(
                SiteMedia.site_id == site_id,
                SiteMedia.media_type == MediaType.PHOTO
            )
            await session.execute(delete_stmt)
            logger.info(f"Deleted {len(photos_to_delete)} site media records from database")
    


        # Process each photo and insert new records
        uploaded_photos = []

        # Process each photo object in the array
        for idx, photo in enumerate(photos):
            if not isinstance(photo, dict):
                logger.warning(f"Skipping photo at index {idx} - not a dict object")
                continue
            
            media_data = {
                'site_id': site_id,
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

            ### Map URL (required field) ###
            url = get_mapped_value(photo, MEDIA_MAPPING.get('url', []))
            if url:
                # Download the image from URL
                response = requests.get(url)
                response.raise_for_status()  # Raise an error if the request failed
                
                # Get image data
                file_data = response.content
                
                # Validate file size
                if len(file_data) > settings.PROFILE_MAX_FILE_SIZE:
                    logger.warning(f"Skipping photo at index {idx} - file too large ({len(file_data)} bytes)")
                    continue
                
                # Validate it's a valid image by trying to open with PIL
                try:
                    image = Image.open(BytesIO(file_data))
                    image.verify()  # Verify it's a valid image
                    # Re-open since verify() closes the file
                    image = Image.open(BytesIO(file_data))
                except Exception as e:
                    logger.warning(f"Skipping photo at index {idx} - invalid image: {e}")
                    continue
            
                # Generate unique filename base (temp variable, not stored in metadata)
                upload_key = generate_random_key()
            
                # Process and upload images
                uploaded_urls = {}
                
                # Define image variants to process
                image_variants = [
                    ("original", settings.PROFILE_ORIGINAL_MAX_SIZE, 100),
                    ("thumbnail", settings.PROFILE_THUMBNAIL_SIZES["small"], 100),
                    ("medium", settings.PROFILE_THUMBNAIL_SIZES["medium"], 100)
                ]
            
                for variant_name, size, quality in image_variants:
                    # Process image
                    processed_data = process_image(file_data, size, quality=quality)
                    
                    # Generate CloudFront path with photo_id  
                    # Store with public/ prefix for site photos (they are public)
                    cloudfront_path = f"public/site_profile/{kitsa_id}/{idx+1}/{upload_key}/photo_{variant_name}.webp"
                    
                    # Generate S3 key for upload (already has public/ prefix)
                    s3_key = settings.get_public_s3_key(f"site_profile/{kitsa_id}/{idx+1}/{upload_key}/photo_{variant_name}.webp")
                    
                    logger.debug(f"CloudFront path: {cloudfront_path}")
                    logger.debug(f"S3 key for upload: {s3_key}")
                    
                    # Upload to S3
                    if not upload_photo_to_s3(processed_data, s3_key):
                        # Clean up any previously uploaded files for this batch (NOT existing photos)
                        for prev_photo in uploaded_photos:
                            prev_photo_id = prev_photo["photo_id"]
                            prev_upload_key = prev_photo["upload_key"]
                            # Use config settings for cleanup prefix
                            cleanup_site_prefix = get_site_profile_prefix(kitsa_id)
                            prev_prefix = f"{cleanup_site_prefix}{kitsa_id}/{prev_photo_id}/{prev_upload_key}/"
                            prev_objects = list_profile_objects(prev_prefix)
                            if prev_objects:
                                logger.info(f"Cleaning up {len(prev_objects)} newly uploaded objects for failed batch")
                                delete_s3_objects(prev_objects)
                        
                        raise HTTPException(
                            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail=f"Failed to upload {variant_name} image for photo {idx+1}"
                        )
                    
                    # Store CloudFront path (not full URL)
                    uploaded_urls[variant_name] = cloudfront_path
                    logger.info(f"Uploaded {variant_name} image for photo {idx+1} with key: {cloudfront_path}")
                
                # Create SiteMedia record with media_order and empty file_metadata
                site_media = SiteMedia(
                    site_id=site_id,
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
                
                session.add(site_media)
                
                # Store info for response (include upload_key for cleanup purposes)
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
                    "upload_key": upload_key  # Store in temp response for cleanup
                })
            else:
                logger.warning(f"Skipping photo at index {idx} - no URL found")
                continue
        
        await session.commit()
        logger.info(f"Successfully uploaded {len(uploaded_photos)} photos for site {site_id}")

        return {
            "success": True, 
            "message": f"Synced {len(uploaded_photos)} media records", 
            "count": len(uploaded_photos)
        }
            
    except Exception as e:
        logger.error(f"Error syncing media info: {e}")
        await session.rollback()
        raise


async def sync_registry_answers(session, site_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Sync registry question answers to SiteDataAnswerRegistry table using mapping configuration
    TO DO: Implement this function based on registry question mappings
    """
    try:
        # Placeholder implementation
        logger.info(f"Syncing registry answers for site_id: {site_id}")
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

        print(f"Registry answers data to sync: {registry_answers_data}")

        if not registry_answers_data:
            logger.info(f"No registry answers found to sync for site_id: {site_id}")
            return {"success": True, "message": "No registry answers to sync"}
        
        # Get question details for validation
        question_names = list(registry_answers_data.keys())
        if not question_names:
            logger.info(f"No registry answers found to sync for site_id: {site_id}")
            return {"success": True, "message": "No registry answers to sync"}
        
        # Get full question details for validation
        questions_query = select(SiteDataQuestionRegistry).where(
            and_(
                SiteDataQuestionRegistry.id.in_(question_names),
                SiteDataQuestionRegistry.is_active == True
            )
        )
        questions_result = await session.execute(questions_query)
        questions = {q.id: q for q in questions_result.scalars().all()}
        
        # Check for invalid question names
        invalid_question_names = set(question_names) - set(questions.keys())
        if invalid_question_names:
            return {"success": False, "message": f"Invalid question names: {list(invalid_question_names)}"}

        # Reset the existing answers for the site to null before updating
        reset_stmt = update(SiteDataAnswerRegistry).where(
            SiteDataAnswerRegistry.site_id == site_id
        ).values(
            value_google={}
        )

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
            
            # Use PostgreSQL UPSERT
            upsert_stmt = insert(SiteDataAnswerRegistry).values(
                site_id=site_id,
                question_id=question.id,
                value_google=formatted_value,
                value_override=formatted_value,
                is_active=True
            )
            
            # On conflict, update only value_override
            upsert_stmt = upsert_stmt.on_conflict_do_update(
                index_elements=['site_id', 'question_id'],
                set_={'value_google': formatted_value, 'value_override': formatted_value}
            )
            
            await session.execute(upsert_stmt)
            updated_answers.append({
                "question_name": question_name,
                "question_id": question.id
            })

        await session.commit()

        logger.info(f"Updated {len(updated_answers)} registry answers for site_id: {site_id}")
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
    Main handler for syncing Google Maps data to site tables
    """
    try:
        place_id = form.place_id
        profile_id = form.profile_id
        photo_ids = form.photo_ids
        
        # 1. Verify site exists
        site_query = select(KitsaSite).where(KitsaSite.profile_id == profile_id)
        site_result = await db.execute(site_query)
        site = site_result.scalars().first()
        
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site with profile ID {profile_id} not found",
                data=None
            )
        
        # Extract site data early to avoid lazy loading issues after rollbacks
        site_id = site.id
        site_kitsa_id = site.kitsa_id
        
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
            results['contact'] = await sync_contact_info(db, site_id, parsed_data)
        except Exception as e:
            logger.error(f"Failed to sync contact info: {e}")
            results['contact'] = {"success": False, "error": str(e)}

    
        # Sync Location info from Google Maps data
        try:
            results['location'] = await sync_location_info(db, site_id, place_id, parsed_data)
        except Exception as e:
            logger.error(f"Failed to sync location info: {e}")
            results['location'] = {"success": False, "error": str(e)}
        
        # Sync Media info from Google Maps data
        try:
            results['media'] = await sync_media_info(db, site_id, site_kitsa_id, photo_ids, parsed_data)
        except Exception as e:
            logger.error(f"Failed to sync media info: {e}")
            results['media'] = {"success": False, "error": str(e)}

        # Sync Registry question answers
        try:
            results['registry_answers'] = await sync_registry_answers(db, site_id, parsed_data)
        except Exception as e:
            logger.error(f"Failed to sync registry answers: {e}")
            results['registry_answers'] = {"success": False, "error": str(e)}

        
        # 5. Prepare response
        success_count = sum(1 for r in results.values() if r and r.get('success'))
        total_count = len(results)
        
        if success_count == 0:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Failed to sync any data to site tables",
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
                message=f"Successfully synced Google Maps data to site tables",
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
        place_id="ChIJzfyB5o1544kRGE9ebfEuhyg",
        profile_id='dana-farber-mas-boston-massachusetts-a724c1',
        photo_ids = [
            "CIHM0ogKEICAgIC-9dKmxQE",
            "CIHM0ogKEICAgIC8m8H4pgE",
            "CIHM0ogKEICAgICB0teEPA",
            "AF1QipPjDWoruilgeEEfYvKTKmy-ZoViZrLbzAtPsfkK",
            "CIHM0ogKEICAgID2h5fe3gE",
            "CIHM0ogKEICAgIDEv9y8xQE",
            "CIHM0ogKEICAgICJipuXUw",
            "CIHM0ogKEICAgICBqOeR6gE",
            "CIHM0ogKEICAgIC07KfwJQ",
            "CIHM0ogKEICAgICmoduIfw",
        ],
        user_id=33
    )
    result = test_handler(handler, request, stage='dev')
    print(result)