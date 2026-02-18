"""
Shared utilities for handling user saved sites across map and table views.
Implements DRY principle for common saved site operations with caching.
"""
import json
import logging
from typing import List, Tuple
from sqlalchemy import select, func

from common.db.dependencies import DBSession
from common.cache.redis_config import get_redis_client
from common.sqlalchemy_models.user.saved_sites import UserSavedSite
from common.sqlalchemy_models.sites.site import KitsaSiteNameLocation

logger = logging.getLogger(__name__)

# Cache TTL for saved sites (7 days - cache is invalidated on save/unsave, this is just a safety net)
SAVED_SITES_CACHE_TTL = 604800  # 7 days

# Maximum number of sites a user can save (prevents abuse and ensures good UX)
MAX_SAVED_SITES = 500


def _get_saved_sites_cache_key(user_id: int) -> str:
    """Generate cache key for user's saved sites"""
    return f"user:saved_sites:{user_id}"


async def _get_all_user_saved_sites_from_db(db: DBSession, user_id: int) -> set:
    """
    Internal function: Query all saved site IDs for a user from database.
    This should only be called when cache misses.
    """
    if not user_id:
        return set()
    
    try:
        query = select(UserSavedSite.site_id).where(UserSavedSite.user_id == user_id)
        result = await db.execute(query)
        return {row[0] for row in result.all()}
    except Exception as e:
        logger.error(f"Error fetching all saved sites from DB for user {user_id}: {str(e)}", exc_info=True)
        return set()


async def _get_all_user_saved_sites_cached(db: DBSession, user_id: int) -> set:
    """
    Get all saved site IDs for a user with Redis caching.
    
    This is the core caching function that other functions use.
    Cache is invalidated when user saves/unsaves sites.
    
    Args:
        db: Database session
        user_id: User ID
        
    Returns:
        Set of all saved site IDs for this user
    """
    if not user_id:
        return set()
    
    # Try to get Redis client
    try:
        redis = await get_redis_client()
    except Exception as e:
        logger.warning(f"Redis unavailable for saved sites cache: {e}")
        # Fall back to direct DB query
        return await _get_all_user_saved_sites_from_db(db, user_id)
    
    if not redis:
        return await _get_all_user_saved_sites_from_db(db, user_id)
    
    cache_key = _get_saved_sites_cache_key(user_id)
    
    try:
        # Try to get from cache
        cached_data = await redis.get(cache_key)
        
        if cached_data:
            # Cache hit - deserialize the set
            if isinstance(cached_data, bytes):
                cached_data = cached_data.decode('utf-8')
            
            site_ids_list = json.loads(cached_data)
            logger.debug(f"Cache HIT for user {user_id} saved sites ({len(site_ids_list)} sites)")
            return set(site_ids_list)
        else:
            logger.debug(f"Cache MISS for user {user_id} saved sites")
    except Exception as e:
        logger.warning(f"Error reading saved sites cache: {e}")
    
    # Cache miss or error - query from database
    saved_sites = await _get_all_user_saved_sites_from_db(db, user_id)
    
    # Store in cache for next time
    try:
        await redis.setex(
            cache_key,
            SAVED_SITES_CACHE_TTL,
            json.dumps(list(saved_sites)).encode('utf-8')
        )
        logger.debug(f"Cached {len(saved_sites)} saved sites for user {user_id}")
    except Exception as e:
        logger.warning(f"Error caching saved sites: {e}")
    
    return saved_sites


async def invalidate_user_saved_sites_cache(user_id: int, redis=None):
    """
    Invalidate the saved sites cache for a specific user.
    
    Call this function when:
    - User saves a site
    - User unsaves a site
    
    Args:
        user_id: User ID whose cache should be invalidated
        redis: Optional Redis client (will get one if not provided)
    """
    if not user_id:
        return
    
    if redis is None:
        try:
            redis = await get_redis_client()
        except Exception as e:
            logger.warning(f"Could not get Redis client for cache invalidation: {e}")
            return
    
    if not redis:
        return
    
    cache_key = _get_saved_sites_cache_key(user_id)
    
    try:
        deleted = await redis.delete(cache_key)
        if deleted:
            logger.info(f"Invalidated saved sites cache for user {user_id}")
    except Exception as e:
        logger.warning(f"Error invalidating saved sites cache: {e}")


async def get_user_saved_sites_by_ids(db: DBSession, user_id: int, site_ids: List[int]) -> set:
    """
    Get saved status for a list of site IDs for a specific user (with caching).
    
    Used by table/list views where we have a specific set of site IDs to check.
    
    This function now uses caching for better performance:
    1. Gets all saved sites for user from cache (or DB if cache miss)
    2. Filters to only the requested site_ids in memory (very fast)
    
    Args:
        db: Database session
        user_id: User ID to check saved sites for
        site_ids: List of site IDs to check
        
    Returns:
        Set of site IDs that are saved by this user (only from requested site_ids)
    """
    if not user_id or not site_ids:
        return set()
    
    # Get all saved sites for user (cached)
    all_saved_sites = await _get_all_user_saved_sites_cached(db, user_id)
    
    # Filter to only the requested site IDs (in-memory operation, very fast)
    site_ids_set = set(site_ids)
    return all_saved_sites & site_ids_set


async def get_user_saved_sites_in_bounds(
    db: DBSession, 
    user_id: int, 
    bounds: Tuple[float, float, float, float]
) -> set:
    """
    Get all site IDs saved by this user within the specified geographic bounds (with caching).
    
    Used by map views where we need to find saved sites within a tile/viewport.
    
    NEW OPTIMIZED APPROACH:
    1. Gets all saved site IDs for user from cache (or DB if cache miss)
    2. For each saved site ID, queries location and checks bounds (single query with IN clause)
    3. This is faster than the old approach when users have many saved sites
    
    Args:
        db: Database session
        user_id: User ID to check saved sites for
        bounds: Geographic bounds as (min_lon, min_lat, max_lon, max_lat)
        
    Returns:
        Set of site IDs that are saved by this user within the bounds
    """
    if not user_id:
        return set()
    
    # Get all saved sites for user (cached)
    all_saved_sites = await _get_all_user_saved_sites_cached(db, user_id)
    
    if not all_saved_sites:
        return set()
    
    min_lon, min_lat, max_lon, max_lat = bounds
    
    try:
        # Now query which of these saved sites are within bounds
        # This uses PostGIS spatial index for efficient geographic queries
        # Note: With MAX_SAVED_SITES=500 limit, IN clause is always efficient
        bbox_query = (
            select(KitsaSiteNameLocation.site_id)
            .where(
                KitsaSiteNameLocation.site_id.in_(all_saved_sites),
                # Use ST_Contains to check if point is within bounding box
                func.ST_Contains(
                    func.ST_MakeEnvelope(min_lon, min_lat, max_lon, max_lat, 4326),
                    func.ST_SetSRID(
                        func.ST_MakePoint(
                            KitsaSiteNameLocation.longitude, 
                            KitsaSiteNameLocation.latitude
                        ), 
                        4326
                    )
                )
            )
        )
        
        result = await db.execute(bbox_query)
        return {row[0] for row in result.all()}
    except Exception as e:
        logger.error(f"Error filtering saved sites by bounds: {str(e)}", exc_info=True)
        return set()
