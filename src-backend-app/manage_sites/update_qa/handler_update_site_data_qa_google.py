"""
Handler for updating site Q&A data from Google Maps.
"""

import os
import json
import logging
import requests
from datetime import datetime
from tqdm import tqdm
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload

from common.db.dependencies import DBSession
from common.utils.util_general import get_ssm_parameter_value
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSiteNameLocation
from common.sqlalchemy_models.sites.site_data import SiteDataGoogleMaps


logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


class UpdateSiteDataGoogleMapsForm(BaseModel):
    """Form for getting google maps data and storing it in SiteDataGoogleMaps"""
    site_id: int                                = Field(..., description="Site ID")
    limit: Optional[int]                        = Field(1, description="Limit the number of results")
    lat: Optional[float]                        = Field(37.359428, description="Latitude")
    lng: Optional[float]                        = Field(-121.925337, description="Longitude")
    zoom: Optional[int]                         = Field(13, description="Zoom level")
    language: Optional[str]                     = Field("en", description="Language")
    region: Optional[str]                       = Field("us", description="Region")
    extract_emails_and_contacts: Optional[bool] = Field(True, description="Extract emails and contacts")



def load_json_file(file_path: str):
    """Load JSON data from file"""
    with open(file_path, 'r', encoding='utf-8') as f:
        return json.load(f)
    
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



def get_local_business_data(
    site_id: str,
    query: str, 
    limit: int = 1, 
    lat: float = 37.359428, 
    lng: float = -121.925337, 
    zoom: int = 13, 
    language: str = "en",
    region: str = "us", 
    extract_emails_and_contacts: bool = True
) -> Dict:

    url = "https://local-business-data.p.rapidapi.com/search"

    querystring = {"query":query,
    "limit":limit,
    "lat":lat,
    "lng":lng,
    "zoom":zoom,
    "language":language,
    "region":region,
    "extract_emails_and_contacts":extract_emails_and_contacts}

    try:
        headers = {
            "x-rapidapi-key":  get_ssm_parameter_value("/kitsa/dev/rapid_google_maps_api/api_key"),
            "x-rapidapi-host": "local-business-data.p.rapidapi.com"
        }
        logger.info(f"Getting google maps data for {query}")

        response = requests.get(url, headers=headers, params=querystring)
        response.raise_for_status()  # Raises an HTTPError for bad responses

        data = response.json()
        data["site_id"] = site_id
        return data
    
    except KeyError as e:
        raise ValueError(f"Missing required environment variable: {e}")
    
    except requests.exceptions.RequestException as e:
        raise RuntimeError(f"Request failed: {e}")
    
    except Exception as e:
        raise RuntimeError(f"Unexpected error occurred: {e}")


def process_google_maps_data(
    google_data:  List[Dict],
    schema_file_path: str = "src-backend-app/manage_sites/update_qa/google_maps_qa_mapping.json",
) -> List[Dict]:
    """Process Google Maps data to create Google Maps table records only"""
    
    # Load data
    logger.info(f"Loading google maps schema from {schema_file_path}")
    schema      = load_json_file(schema_file_path)
    
    # Get mapping info
    categories   = schema.get('category_mappings', {})
    excluded     = set(schema.get('excluded_fields', []))
    descriptions = schema.get('field_descriptions', {})
    
    google_maps_records = []
    
    if google_data.get('status') != 'OK' or 'data' not in google_data:
        return
        
    site_id = google_data.get('site_id')
    
    logger.info(f"Processing google maps data for site ID: {site_id}")

    for business in google_data['data']:
        place_id            = business.get('place_id', '')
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
                        'site_id'          : site_id,
                        'field_name'       : field,
                        'field_label'      : descriptions.get(field, field.replace('_', ' ').title()),
                        'field_value'      : value,
                        'category'         : category,
                        'subcategory'      : subcategory,
                        'source_record_id' : place_id,
                        'source_updated_at': datetime.now().isoformat()
                    }
                    google_maps_records.append(google_record)
        
        # Handle unmapped data
        unmapped_data = {k: v for k, v in all_business_fields.items() 
                        if k not in mapped_fields and k not in excluded and v is not None}
        
        if unmapped_data:
            google_record = {
                'site_id'          : site_id,
                'field_name'       : 'unmapped_data',
                'field_label'      : 'Unmapped Google Maps Data',
                'field_value'      :  unmapped_data,
                'category'         : 'Unmapped',
                'subcategory'      : None,
                'source_record_id' : place_id,
                'source_updated_at': datetime.now().isoformat()
            }
            google_maps_records.append(google_record)
    
    logger.info(f"Processed {len(google_maps_records)} Google Maps records")
    
    return google_maps_records

async def insert_google_maps_data(session, google_data):
    """Insert Google Maps data into the database"""
    try:
        total_records = len(google_data)
        processed_count = 0        
        records = []
        
        for data_record in google_data:
            records.append({
                'site_id'          : data_record['site_id'],
                'field_name'       : data_record['field_name'],
                'field_label'      : data_record['field_label'],
                'field_value'      : data_record['field_value'],
                'category'         : data_record.get('category'),
                'subcategory'      : data_record.get('subcategory'),
                'source_record_id' : data_record.get('source_record_id'),
                'source_updated_at': datetime.fromisoformat(data_record['source_updated_at']) 
                    if data_record.get('source_updated_at') else None
            })
        
        if records:
            stmt = insert(SiteDataGoogleMaps).values(records)
            upsert_stmt = stmt.on_conflict_do_update(
                index_elements=['site_id', 'field_name'],
                set_={
                    col: getattr(stmt.excluded, col)
                    for col in ['field_label', 'field_value', 
                                'category', 'subcategory', 'source_record_id', 'source_updated_at']
                }
            )
            await session.execute(upsert_stmt)
            await session.commit()
            processed_count += len(records)

        logger.info(f"Google Maps data inserted: {processed_count} records")
        return {"success": True, "processed": processed_count}
        
    except Exception as e:
        logger.error(f"Error inserting Google Maps data: {e}")
        await session.rollback()
        raise    


async def handler(request: UpdateSiteDataGoogleMapsForm, db: DBSession):
    try:
        site_id = request.site_id

        # Get site name, city, state. 
        site_query = select(KitsaSiteNameLocation.name, 
                            KitsaSiteNameLocation.city, 
                            KitsaSiteNameLocation.state
                            ).where(KitsaSiteNameLocation.site_id == site_id)

        site_result = await db.execute(site_query)
        site_data = site_result.first()

        if not site_data:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Site name, city, state not found",
                data=None
            )

        site_name, city, state = site_data

        search_query = f"{site_name}, {city}, {state}"

        # Get google maps data
        google_maps_data = get_local_business_data(**request.model_dump(), query=search_query)

        # Process google maps data
        google_maps_data = process_google_maps_data(google_maps_data)

        # Insert google maps data
        await insert_google_maps_data(db, google_maps_data)

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site data google maps updated successfully",
            data=None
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
    request = UpdateSiteDataGoogleMapsForm(
        site_id=72
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
