"""
Shared utilities for handling user saved sites across map and table views.
Implements DRY principle for common saved site operations.
"""
import logging
from typing import List, Tuple
from sqlalchemy import select, func

from common.db.dependencies import DBSession
from common.sqlalchemy_models.user.saved_sites import UserSavedSite
from common.sqlalchemy_models.sites.site import KitsaSiteNameLocation

logger = logging.getLogger(__name__)


async def get_user_saved_sites_by_ids(db: DBSession, user_id: int, site_ids: List[int]) -> set:
    """
    Get saved status for a list of site IDs for a specific user.
    
    Used by table/list views where we have a specific set of site IDs to check.
    
    Args:
        db: Database session
        user_id: User ID to check saved sites for
        site_ids: List of site IDs to check
        
    Returns:
        Set of site IDs that are saved by this user
    """
    if not user_id or not site_ids:
        return set()
    
    try:
        # Query UserSavedSite for the given user and site IDs
        query = (
            select(UserSavedSite.site_id)
            .where(
                UserSavedSite.user_id == user_id,
                UserSavedSite.site_id.in_(site_ids)
            )
        )
        
        result = await db.execute(query)
        return {row[0] for row in result.all()}
    except Exception as e:
        logger.error(f"Error fetching saved sites by IDs: {str(e)}", exc_info=True)
        return set()


async def get_user_saved_sites_in_bounds(
    db: DBSession, 
    user_id: int, 
    bounds: Tuple[float, float, float, float]
) -> set:
    """
    Get all site IDs saved by this user within the specified geographic bounds.
    
    Used by map views where we need to find saved sites within a tile/viewport.
    Uses PostGIS spatial index for efficient geographic queries.
    
    Args:
        db: Database session
        user_id: User ID to check saved sites for
        bounds: Geographic bounds as (min_lon, min_lat, max_lon, max_lat)
        
    Returns:
        Set of site IDs that are saved by this user within the bounds
    """
    if not user_id:
        return set()
    
    min_lon, min_lat, max_lon, max_lat = bounds
    
    try:
        # Create a bounding box query using PostGIS spatial functions
        # This uses the spatial index for efficient geographic queries
        bbox_query = (
            select(UserSavedSite.site_id)
            .distinct()
            .join(
                KitsaSiteNameLocation,
                UserSavedSite.site_id == KitsaSiteNameLocation.site_id
            )
            .where(
                UserSavedSite.user_id == user_id,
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
        logger.error(f"Error fetching saved sites in bounds: {str(e)}", exc_info=True)
        return set()
