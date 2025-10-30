"""
Handler for Getting Location data from Google Maps.
"""

import os
import json
import logging
import requests
from datetime import datetime
from tqdm import tqdm
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload

from common.db.dependencies import DBSession
from common.utils.util_general import get_ssm_parameter_value
from common.models.api_models import StandardResponse, ResponseStatus

from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation
from common.sqlalchemy_models.sites.site_data import SiteDataGoogleMaps
from common.sqlalchemy_models.sites.site_data import (
    SiteDataGoogleMaps,
    SiteDataAnswerRegistry
)
from common.sqlalchemy_models.sites.enums import QuestionDataType
from common.utils.util_user_permissions import check_kitsa_admin_superadmin

from manage_sites.update_google_maps.generate.google_maps_qa_mapping import GOOGLE_MAPS_QA_MAPPING
from manage_sites.update_google_maps.generate.rapid_api import RapidAPIDetailsFetcher

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


class GetLocationDataGoogleMapsForm(BaseModel):
    """Request model for extraction of location data from Google Maps"""

    profile_id                      : Optional[str] = Field(None, description="Profile ID associated with the site")
    place_url                       : Optional[str] = Field(None, description="Google Maps Place URL")
    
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
    google_data:  List[Dict]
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
            return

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
                    'field_value'      :  unmapped_data,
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


async def handler(form: GetLocationDataGoogleMapsForm, db: DBSession):
    """
    Main handler for extracting location data from Google Maps.
    """
    try:
        profile_id = form.profile_id
        place_url = form.place_url

        if not profile_id and not place_url:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Either profile_id or place_url must be provided to extract Google Maps data.",
                data=None
            )
        
        # Initialize RapidAPI fetcher
        search_url                  = get_ssm_parameter_value("/kitsa/dev/rapid_google_maps_api/search_url")
        business_detail_url         = get_ssm_parameter_value("/kitsa/dev/rapid_google_maps_api/business_detail_url")
        api_key                     = get_ssm_parameter_value("/kitsa/dev/rapid_google_maps_api/api_key")
        host                        = get_ssm_parameter_value("/kitsa/dev/rapid_google_maps_api/host")

        rapid_api = RapidAPIDetailsFetcher(search_url, business_detail_url, api_key, host)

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

            # First extract business ID from the resolved URL
            business_id = rapid_api.extract_business_id_from_url(resolved_url)

            if not business_id:
                logger.info("No business ID found in the provided place_url.")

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
                    "business_id": business_id
                })

        elif profile_id:
            # 1. Check if site exists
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
        
        else:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Either site_id or place_url must be provided to extract Google Maps data.",
                data=None
            )

        # Get details using RapidAPI Google Maps fetcher
        google_maps_data = rapid_api.get_location_business_data(
            query_string=querystring,
            use_business_id=use_business_id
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
        
        with open('google_maps_data.json', 'w', encoding='utf-8') as f:
            json.dump(google_maps_data, f, ensure_ascii=False, indent=4)

        # Process google maps data
        processed_google_maps_data = process_google_maps_data(google_maps_data.get('data', []))

        # Insert google maps data
        await insert_google_maps_data(db, processed_google_maps_data)

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Location data from Google Maps retrieved successfully",
            data=google_maps_data.get('data', [])
        )

    except Exception as e:
        logger.error(f"Error updating site data google maps: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Error updating site data google maps",
            data=None
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test with all question types from the schema
    request = GetLocationDataGoogleMapsForm(
        user_id=55,
        # profile_id='84000231-akdh-phoenix-arizona-49d4a6',
        place_url="https://maps.app.goo.gl/fEPZ7R4CNYWZzr4D9"
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
