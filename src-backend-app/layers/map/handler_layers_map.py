import logging
import mapbox_vector_tile
import json
import os
from shapely                    import wkb
from fastapi                    import Depends, Path, HTTPException, Query, Response
from typing                     import List, Dict, Any, Optional, Tuple
from pydantic                   import BaseModel, Field
from shapely.geometry           import mapping
import time
from common.db.dependencies             import DBSession
from common.cache.redis_dependencies    import RedisSession
from common.models.api_models           import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.map_layers import USCountyDiseaseClaimICD10Layer, USCountyDemographicsLayer
from fetch_layers_records                           import fetch_disease_claims_data, fetch_demographics_data
import concurrent.futures


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)



MAX_WORKERS = min(32, os.cpu_count() * 2 + 1)  # Optimal for I/O bound tasks
THREAD_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS)

##############################################################################
# MVT Creation Utility
##############################################################################

def create_mvtile(records: List[dict], layer: str) -> bytes:
    logger.info(f"Creating MVT for {len(records)} records")

    def process_data(record):
        properties = record.copy()
        geometry = properties.pop('geometry', None)
        
        if not geometry:
            return None
        try:
            if hasattr(geometry, 'data'):
                # Extract the raw WKB data
                wkb_data = geometry.data
            else:
                wkb_data = geometry
                
            shapely_geom = wkb.loads(wkb_data)
            return {
                "geometry": mapping(shapely_geom),
                "properties": properties,
            }
        except Exception as e:
            logger.warning(f"Geometry mapping failed: {e}")
            return None

    features = [f for f in THREAD_POOL.map(process_data, records) if f]
    tile = mapbox_vector_tile.encode({"name":layer, "features": features})
    return tile

##############################################################################
# Cache Key Generation Utility
##############################################################################

def _generate_layer_cache_key(layer: str, params: Dict[str, Any]) -> str:
    """Generate a unique cache key for a layer based on its name and parameters."""
    params_str = json.dumps(params, sort_keys=True) if params else ""
    key_data = f"layer:{layer}:{params_str}"
    return key_data

##############################################################################
# Layer Tile Cache Handler
##############################################################################

async def _get_cached_layer_tile(
    layer: str,
    params: Dict[str, Any],
    db: DBSession,
    redis: RedisSession,
    fetch_data_func,
    cache_ttl: int = 3600
) -> Tuple[bytes, bool, Dict[str, Any]]:

    logger.info(f"Getting layer tile for {layer} with params={params}")

    cache_key = _generate_layer_cache_key(layer, params)
    is_cache_hit = False
    tile_data = None

    try:
        cached_data = await redis.get(cache_key)
        if cached_data:
            import base64
            cached_dict = json.loads(cached_data)
            tile_data = base64.b64decode(cached_dict.get('tile_data'))
            is_cache_hit = True
            logger.info(f"Cache hit for layer {layer} with params={params}")
        else:
            logger.info(f"Cache miss for layer {layer} with params={params}")
    except Exception as e:
        logger.warning(f"Redis cache unavailable, falling back to direct generation: {str(e)}")

    if not is_cache_hit:
        try:
            # Fetch data for the layer using the provided function
            data = await fetch_data_func(db, **params)
            tile_data = create_mvtile(data, layer)
            try:
                import base64
                cache_value = {
                    'tile_data': base64.b64encode(tile_data).decode('utf-8'),
                }
                await redis.setex(
                    cache_key,
                    cache_ttl,
                    json.dumps(cache_value)
                )
                logger.info(f"Stored layer tile in cache: {cache_key}")
            except Exception as e:
                logger.warning(f"Could not store layer tile in Redis cache: {str(e)}")
        except Exception as e:
            logger.error(f"Error generating layer tile: {str(e)}", exc_info=True)
            raise

    return tile_data, is_cache_hit

##############################################################################
# Main Handler
##############################################################################

async def handler(payload: Dict[str, Any], session: DBSession, redis: RedisSession) -> StandardResponse:
    try:
        start_time = time.time()
        layer = payload.get("layer")
        if layer == USCountyDiseaseClaimICD10Layer.__tablename__:
            year = payload.get("year", None)
            icd_code = payload.get("icd_code", None)
            if year is None or agegrp is None:
                raise HTTPException(status_code=400, detail="Year and ICD code are required for disease claim layer")

            tile_data, is_cache_hit = await _get_cached_layer_tile(layer, {"year": year, "icd_code": icd_code}, session, redis, fetch_disease_claims_data)

            if not tile_data:
                raise HTTPException(status_code=404, detail="No data found for the given ICD code and year")
        elif layer == USCountyDemographicsLayer.__tablename__:
            year = payload.get("year", None)
            agegrp = payload.get("agegrp", None)
            if year is None or agegrp is None:
                raise HTTPException(status_code=400, detail="Year and age group are required for demographics layer")
            
            tile_data, is_cache_hit = await _get_cached_layer_tile(layer, {"year": year, "agegrp": agegrp}, session, redis, fetch_demographics_data)
            if not tile_data:
                raise HTTPException(status_code=404, detail="No data found for the given year and age group")
        else:
            raise HTTPException(status_code=400, detail="Invalid layer specified")
        
        # For successful vector tile generation, return binary data with appropriate headers
        response_headers = {
            "Cache-Control": "public, max-age=3600",
            "X-Cache": "HIT" if is_cache_hit else "MISS",
            "X-Parameters": json.dumps(payload) if payload else "{}",
        }
        if is_cache_hit:
            logger.info(f"Returning cached tile for layer {layer} in {int((time.time() - start_time) * 1000)} ms")
        else:
            logger.info(f"Generated new tile for layer {layer} in {time.time() - start_time:.2f} seconds")
        
        # Return the tile data as a response
        return Response(
            content=tile_data,
            media_type="application/x-protobuf",
            headers=response_headers
        )
            
    except Exception as e:
        # For unexpected errors, return a StandardResponse
        logger.error(f"Error generating tile: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Error generating map tile",
            data=None
        )

##############################################################################
# Main Test Entrypoint
##############################################################################

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # result = test_handler(handler, {"layer": "us_county_disease_claims_icd10_layer", "year": 2024, "icd_code": "C182"}, stage='dev')
    result = test_handler(handler, {"layer": "us_county_demographics_layer", "year": 2024, "agegrp": 0}, stage='dev')
    print(result)
