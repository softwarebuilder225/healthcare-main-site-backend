import logging
import mercantile
import mapbox_vector_tile
from sqlalchemy import select, func, text
from fastapi import Response, HTTPException
from typing import Optional, Union
from pydantic import BaseModel, Field
import sys
import os
from datetime import datetime
import concurrent.futures
import asyncio


from common.db.dependencies import DBSession
from common.cache.redis_dependencies import RedisSession
from common.db.direct_async_db_connect import direct_async_db_connect, get_db_session
from temp_site_layer_models import DiseaseClaimsData, DemographicsData

# Set up file logging
log_dir = "logs"
if not os.path.exists(log_dir):
    os.makedirs(log_dir)

# Create logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Create file handler
log_file = os.path.join(log_dir, f"tile_generation_{datetime.now().strftime('%Y%m%d')}.log")
file_handler = logging.FileHandler(log_file)
file_handler.setLevel(logging.INFO)

# Create console handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)

# Create formatter
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
file_handler.setFormatter(formatter)
console_handler.setFormatter(formatter)

# Add handlers to logger
logger.addHandler(file_handler)
logger.addHandler(console_handler)

# State code mapping for demographics
STATE_CODE_MAP = {
    'CA': 6, 'TX': 48, 'NY': 36, 'FL': 12, 'IL': 17,
    'PA': 42, 'OH': 39, 'GA': 13, 'NC': 37, 'MI': 26,
    'NJ': 34, 'VA': 51, 'WA': 53, 'AZ': 4, 'MA': 25,
    'TN': 47, 'IN': 18, 'MO': 29, 'MD': 24, 'WI': 55,
    'CO': 8, 'MN': 27, 'SC': 45, 'AL': 1, 'LA': 22,
    'KY': 21, 'OR': 41, 'OK': 40, 'CT': 9, 'UT': 49,
    'IA': 19, 'NV': 32, 'AR': 5, 'MS': 28, 'KS': 20,
    'NM': 35, 'NE': 31, 'WV': 54, 'ID': 16, 'HI': 15,
    'NH': 33, 'ME': 23, 'RI': 44, 'MT': 30, 'DE': 10,
    'SD': 46, 'ND': 38, 'AK': 2, 'VT': 50, 'WY': 56
}

# Thread pool for tile generation (following the working pattern)
MAX_WORKERS = min(32, os.cpu_count() * 2 + 1)
THREAD_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS)

class LayerTileRequest(BaseModel):
    layer_type: str = Field(..., description="Type of layer: 'disease_claims' or 'demographics'")
    z: int = Field(..., ge=0, le=22)
    x: int = Field(..., ge=0)
    y: int = Field(..., ge=0)
    
    # Keep filter fields for future use but ignore them for now
    cancer_type: Optional[str] = None
    state_abbr: Optional[str] = None
    claim_year: Optional[int] = None
    min_claims: Optional[int] = None
    state: Optional[str] = None
    year: Optional[int] = None
    agegrp: Optional[str] = None
    min_population: Optional[int] = None    

async def debug_database_content(db: DBSession):
    """Debug function to check what's actually in the database"""
    logger.info("="*60)
    logger.info("DEBUGGING DATABASE CONTENT")
    logger.info("="*60)
    
    try:
        # Check if disease claims table has any data at all
        disease_count_query = select(func.count(DiseaseClaimsData.id))
        disease_count_result = await db.execute(disease_count_query)
        disease_count = disease_count_result.scalar()
        logger.info(f"Total disease claims records: {disease_count}")
        
        # Check if demographics table has any data at all
        demo_count_query = select(func.count(DemographicsData.id))
        demo_count_result = await db.execute(demo_count_query)
        demo_count = demo_count_result.scalar()
        logger.info(f"Total demographics records: {demo_count}")
        
        if disease_count > 0:
            # Get a few sample disease claims records
            sample_disease_query = select(DiseaseClaimsData).limit(3)
            sample_disease_result = await db.execute(sample_disease_query)
            sample_disease_records = sample_disease_result.scalars().all()
            
            logger.info("Sample disease claims records:")
            for i, record in enumerate(sample_disease_records):
                logger.info(f"  Record {i+1}: ID={record.id}, County={record.county_name_short}, "
                           f"State={record.state_abbr}, HasGeometry={record.geometry is not None}")
                if record.geometry:
                    # Check if we can get geometry bounds
                    try:
                        bounds_query = select(func.ST_Extent(DiseaseClaimsData.geometry)).limit(1)
                        bounds_result = await db.execute(bounds_query)
                        bounds = bounds_result.scalar()
                        logger.info(f"Disease claims geometry bounds: {bounds}")
                        break
                    except Exception as e:
                        logger.warning(f"Could not get geometry bounds: {e}")
        
        if demo_count > 0:
            # Get a few sample demographics records
            sample_demo_query = select(DemographicsData).limit(3)
            sample_demo_result = await db.execute(sample_demo_query)
            sample_demo_records = sample_demo_result.scalars().all()
            
            logger.info("Sample demographics records:")
            for i, record in enumerate(sample_demo_records):
                logger.info(f"  Record {i+1}: ID={record.id}, County={record.ctyname}, "
                           f"State={record.stname}, HasGeometry={record.geometry is not None}")
                if record.geometry:
                    # Check if we can get geometry bounds
                    try:
                        bounds_query = select(func.ST_Extent(DemographicsData.geometry)).limit(1)
                        bounds_result = await db.execute(bounds_query)
                        bounds = bounds_result.scalar()
                        logger.info(f"Demographics geometry bounds: {bounds}")
                        break
                    except Exception as e:
                        logger.warning(f"Could not get geometry bounds: {e}")
                        
    except Exception as e:
        logger.error(f"Error during database debugging: {e}")
        raise

async def _generate_disease_claims_tile(z: int, x: int, y: int, records):
    """Generate vector tiles from disease claims data using thread pool (following working pattern)"""
    
    def process_disease_record(record):
        if not record.geometry:
            return None
            
        # Convert PostGIS geometry to GeoJSON using database function
        # This is the key fix - we need to convert the geometry properly
        try:
            # The geometry should already be converted to GeoJSON by the query
            # If it's still in PostGIS format, we need to handle that
            geometry = record.geometry
            
            # Create properties efficiently (following working pattern)
            properties = {}
            if record.id:
                properties["id"] = record.id
            if record.county_name_short:
                properties["county"] = record.county_name_short
            if record.state_abbr:
                properties["state"] = record.state_abbr
            if record.cancer_type:
                properties["cancer"] = record.cancer_type
            if record.claims:
                properties["claims"] = record.claims
            if record.patients:
                properties["patients"] = record.patients
            if record.claim_year:
                properties["year"] = record.claim_year
            if record.fips_id:
                properties["fips"] = record.fips_id
            
            return {
                "geometry": geometry,
                "properties": properties
            }
        except Exception as e:
            logger.warning(f"Error processing record {record.id}: {e}")
            return None
    
    # Use thread pool for parallel processing (following working pattern)
    features_or_none = list(THREAD_POOL.map(process_disease_record, records))
    
    # Filter out None values
    features = [f for f in features_or_none if f is not None]
    
    logger.info(f"Processed {len(features)} features from {len(records)} records")
    
    # Create the tile (following working pattern)
    tile_data = mapbox_vector_tile.encode(
        {
            "name": "disease_claims",
            "features": features
        },
        default_options={
            "quantize_bounds": mercantile.bounds(x, y, z),
            "extents": 4096
        }
    )
    
    return tile_data

async def handler(request: LayerTileRequest, db: DBSession):
    """Generate tiles for different layer types"""
    logger.info(f"=== Starting tile generation ===")
    logger.info(f"Layer type: {request.layer_type}")
    logger.info(f"Tile coordinates: z={request.z}, x={request.x}, y={request.y}")
    
    # Get tile bounds
    bounds = mercantile.bounds(request.x, request.y, request.z)
    min_lon, min_lat, max_lon, max_lat = bounds
    logger.info(f"Tile bounds: {bounds}")
    
    if request.layer_type == "disease_claims":
        return await _handle_disease_claims(request, db, bounds)
    elif request.layer_type == "demographics":
        return await _handle_demographics(request, db, bounds)
    else:
        logger.error(f"Unknown layer type: {request.layer_type}")
        raise HTTPException(status_code=400, detail=f"Unknown layer type: {request.layer_type}")

async def _handle_disease_claims(request: LayerTileRequest, db: DBSession, bounds):
    """Handle disease claims layer"""
    logger.info("=" * 50)
    logger.info("PROCESSING DISEASE CLAIMS LAYER")
    logger.info("=" * 50)
    
    # Build the tile bounds
    west, south, east, north = bounds
    logger.info(f"Tile bounds: West={west}, South={south}, East={east}, North={north}")
    
    raw_query = text("""
        SELECT 
            id, claim_year, state_abbr, county_name_short, cancer_type, 
            icd10_code, icd10_description, claims, patients, 
            icd_claim_category, fips_id,
            ST_AsGeoJSON(ST_Transform(geometry, 4326)) as geojson
        FROM map_layers.disease_claim_layer
        WHERE geometry && ST_Transform(ST_MakeEnvelope(:west, :south, :east, :north, 4326), 3857)
        LIMIT 1000;
    """)
    
    logger.info("Executing SQL query:")
    logger.info(str(raw_query))
    logger.info(f"Parameters: west={west}, south={south}, east={east}, north={north}")
    
    try:
        result = await db.execute(raw_query, {
            'west': west,
            'south': south, 
            'east': east,
            'north': north
        })
        
        records = result.fetchall()
        logger.info(f"[SUCCESS] Found {len(records)} disease claims records")
        
        # Log sample data
        if records:
            logger.info("Sample records:")
            for i, record in enumerate(records[:3]):  # Show first 3 records
                logger.info(f"Record {i+1}:")
                logger.info(f"  ID: {record.id}")
                logger.info(f"  Year: {record.claim_year}")
                logger.info(f"  State: {record.state_abbr}")
                logger.info(f"  County: {record.county_name_short}")
                logger.info(f"  Cancer Type: {record.cancer_type}")
                logger.info(f"  Claims: {record.claims}")
                logger.info(f"  Patients: {record.patients}")
                logger.info(f"  FIPS: {record.fips_id}")
                logger.info(f"  Geometry (first 100 chars): {str(record.geojson)[:100]}...")
                logger.info("-" * 30)
        else:
            logger.info("[WARNING] No records found in database!")
            
        # Process records for tile generation
        features = []
        for record in records:
            try:
                import json
                geometry = json.loads(record.geojson)
                
                feature = {
                    "type": "Feature",
                    "geometry": geometry,
                    "properties": {
                        "id": record.id,
                        "claim_year": record.claim_year,
                        "state_abbr": record.state_abbr,
                        "county_name_short": record.county_name_short,
                        "cancer_type": record.cancer_type,
                        "icd10_code": record.icd10_code,
                        "icd10_description": record.icd10_description,
                        "claims": record.claims,
                        "patients": record.patients,
                        "icd_claim_category": record.icd_claim_category,
                        "fips_id": record.fips_id
                    }
                }
                features.append(feature)
                
            except Exception as e:
                logger.error(f"[ERROR] Failed to process record {record.id}: {str(e)}")
        
        logger.info(f"[SUCCESS] Processed {len(features)} features for tile generation")
        
        # Generate tile
        if features:
            logger.info("Generating vector tile...")
            
            tile_layer = {
                "name": "disease_claims",
                "features": features
            }
            
            tile_data = mapbox_vector_tile.encode({
                "disease_claims": tile_layer
            })
            
            logger.info(f"[SUCCESS] Vector tile generated - Size: {len(tile_data)} bytes")
            logger.info(f"Tile contains {len(features)} features")
            
            return Response(
                content=tile_data,
                media_type="application/x-protobuf",
                headers={"Content-Encoding": "gzip"}
            )
        else:
            logger.info("[WARNING] No features to encode - returning minimal empty response")
            # Create a minimal valid tile with an empty layer
            try:
                # Try to create empty tile using same structure as successful tiles
                empty_layer = {
                    "name": "empty",
                    "features": []
                }
                empty_tile = mapbox_vector_tile.encode({
                    "empty": empty_layer
                })
                return Response(
                    content=empty_tile,
                    media_type="application/x-protobuf"
                )
            except:
                # If empty tile creation fails, return minimal response
                logger.info("[WARNING] Empty tile creation failed, returning minimal response")
                return Response(
                    content=b"",  # Empty byte content
                    media_type="application/x-protobuf",
                    status_code=204  # No Content
                )
            
    except Exception as e:
        logger.error(f"[ERROR] Database query failed: {str(e)}")
        import traceback
        logger.error(f"[ERROR] Full traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

async def _handle_demographics(request: LayerTileRequest, db: DBSession, bounds):
    """Handle demographics layer"""
    logger.info("=" * 50)
    logger.info("PROCESSING DEMOGRAPHICS LAYER")
    logger.info("=" * 50)
    
    # Build the tile bounds
    west, south, east, north = bounds
    logger.info(f"Tile bounds: West={west}, South={south}, East={east}, North={north}")
    
    raw_query = text("""
        SELECT 
            id, fips_code, state, county, stname, ctyname, year, agegrp,
            tot_pop, tot_male, tot_female, wa_male, wa_female, ba_male, ba_female,
            ia_male, ia_female, aa_male, aa_female, h_male, h_female,
            hwa_male, hwa_female, hba_male, hba_female, hia_male, hia_female,
            fips_id,
            ST_AsGeoJSON(ST_Transform(geometry, 4326)) as geojson
        FROM map_layers.us_county_demographics_layer
        WHERE geometry && ST_Transform(ST_MakeEnvelope(:west, :south, :east, :north, 4326), 3857)
        LIMIT 1000;
    """)
    
    logger.info("Executing SQL query:")
    logger.info(str(raw_query))
    logger.info(f"Parameters: west={west}, south={south}, east={east}, north={north}")
    
    try:
        result = await db.execute(raw_query, {
            'west': west,
            'south': south,
            'east': east, 
            'north': north
        })
        
        records = result.fetchall()
        logger.info(f"[SUCCESS] Found {len(records)} demographics records")
        
        # Log sample data
        if records:
            logger.info("Sample demographics records:")
            for i, record in enumerate(records[:3]):  # Show first 3 records
                logger.info(f"Record {i+1}:")
                logger.info(f"  ID: {record.id}")
                logger.info(f"  FIPS Code: {record.fips_code}")
                logger.info(f"  State: {record.state}")
                logger.info(f"  County: {record.county}")
                logger.info(f"  State Name: {record.stname}")
                logger.info(f"  County Name: {record.ctyname}")
                logger.info(f"  Year: {record.year}")
                logger.info(f"  Age Group: {record.agegrp}")
                logger.info(f"  Total Population: {record.tot_pop}")
                logger.info(f"  Total Male: {record.tot_male}")
                logger.info(f"  Total Female: {record.tot_female}")
                logger.info(f"  Geometry (first 100 chars): {str(record.geojson)[:100]}...")
                logger.info("-" * 30)
        else:
            logger.info("[WARNING] No demographics records found!")
            
        # Process records for tile generation
        features = []
        for record in records:
            try:
                import json
                geometry = json.loads(record.geojson)
                
                feature = {
                    "type": "Feature",
                    "geometry": geometry,
                    "properties": {
                        "id": record.id,
                        "fips_code": record.fips_code,
                        "state": record.state,
                        "county": record.county,
                        "stname": record.stname,
                        "ctyname": record.ctyname,
                        "year": record.year,
                        "agegrp": record.agegrp,
                        "tot_pop": record.tot_pop,
                        "tot_male": record.tot_male,
                        "tot_female": record.tot_female,
                        # Add other demographic fields as needed
                        "fips_id": record.fips_id
                    }
                }
                features.append(feature)
                
            except Exception as e:
                logger.error(f"[ERROR] Failed to process demographics record {record.id}: {str(e)}")
        
        logger.info(f"[SUCCESS] Processed {len(features)} demographics features for tile generation")
        
        # Generate tile
        if features:
            logger.info("Generating demographics vector tile...")
            
            tile_layer = {
                "name": "demographics",
                "features": features
            }
            
            tile_data = mapbox_vector_tile.encode({
                "demographics": tile_layer
            })
            
            logger.info(f"[SUCCESS] Demographics vector tile generated - Size: {len(tile_data)} bytes")
            logger.info(f"Tile contains {len(features)} features")
            
            return Response(
                content=tile_data,
                media_type="application/x-protobuf",
                headers={"Content-Encoding": "gzip"}
            )
        else:
            logger.info("[WARNING] No demographics features to encode - returning empty tile")
            empty_tile = mapbox_vector_tile.encode({
                "empty_layer": {
                    "name": "empty_layer",
                    "features": []
                }
            })
            return Response(
                content=empty_tile,
                media_type="application/x-protobuf"
            )
            
    except Exception as e:
        logger.error(f"[ERROR] Demographics database query failed: {str(e)}")
        import traceback
        logger.error(f"[ERROR] Full traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

# Simple test function
@direct_async_db_connect
async def test_simple():
    """Simple test function"""
    logger.info("=" * 60)
    logger.info("STARTING SIMPLE TILE TEST")
    logger.info("=" * 60)
    
    try:
        async with get_db_session() as db:
            
            # Check if there's ANY data in the database
            logger.info("Checking if database has any data...")
            
            count_query = text("SELECT COUNT(*) FROM map_layers.disease_claim_layer")
            count_result = await db.execute(count_query)
            total_count = count_result.scalar()
            logger.info(f"Total records in disease_claim_layer: {total_count}")
            
            if total_count == 0:
                logger.info("[WARNING] No data in disease_claim_layer table!")
                return
            
            # Try to get just a few records without spatial filtering
            logger.info("Getting sample records without spatial filtering...")
            simple_query = text("""
                SELECT 
                    id, claim_year, state_abbr, county_name_short, cancer_type, 
                    icd10_code, claims, patients, fips_id,
                    ST_AsGeoJSON(ST_Transform(geometry, 4326)) as geojson
                FROM map_layers.disease_claim_layer
                LIMIT 5;
            """)
            
            result = await db.execute(simple_query)
            records = result.fetchall()
            
            logger.info(f"Found {len(records)} sample records:")
            for i, record in enumerate(records):
                logger.info(f"Record {i+1}:")
                logger.info(f"  ID: {record.id}")
                logger.info(f"  Year: {record.claim_year}")
                logger.info(f"  State: {record.state_abbr}")
                logger.info(f"  County: {record.county_name_short}")
                logger.info(f"  Cancer: {record.cancer_type}")
                logger.info(f"  Claims: {record.claims}")
                logger.info(f"  FIPS: {record.fips_id}")
                logger.info(f"  Geometry: {str(record.geojson)[:200]}...")
                logger.info("-" * 40)
                
            logger.info("[SUCCESS] Sample data retrieval completed")
        
    except Exception as e:
        logger.error(f"[ERROR] Test failed: {str(e)}")
        import traceback
        logger.error(f"[ERROR] Traceback: {traceback.format_exc()}")

if __name__ == "__main__":
    import asyncio
    asyncio.run(test_simple())