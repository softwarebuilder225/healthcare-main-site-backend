from typing import List, Dict, Optional, Tuple
from sqlalchemy import func, or_, and_, select
from common.sqlalchemy_models.modules.trial_finder import TrialFinderDashboard
from common.sqlalchemy_models.ctgov_clone import Facilities
import logging

logger = logging.getLogger(__name__)


def haversine_distance(lat1, lon1, lat2, lon2):
    """
    More accurate haversine distance calculation using SQLAlchemy functions
    """
    return func.acos(
        func.least(1.0, func.cos(func.radians(lat1)) * 
        func.cos(func.radians(lat2)) * 
        func.cos(func.radians(lon1 - lon2)) + 
        func.sin(func.radians(lat1)) * 
        func.sin(func.radians(lat2)))
    ) * 3959.87433  # Earth's radius in miles


async def filter_by_location(
    query,  # SQLAlchemy 2.0 select query
    db_session,  # Database session
    location: str,
    location_type: str,
    user_lat: float = None,
    user_lon: float = None,
    max_distance: float = None
):
    """
    Filter trials based on location, returning modified query
    """
    try:
        logger.info(f"Filtering by location: {location} (type: {location_type}, coords: {user_lat},{user_lon}, distance: {max_distance})")

        # For ZIP codes and addresses, go straight to coordinate-based search if coordinates are available
        if location_type.lower() in ['zip', 'address'] and user_lat is not None and user_lon is not None:
            return await filter_locations_by_distance(
                query,
                db_session,
                user_lat,
                user_lon,
                max_distance
            )

        # For other location types, try text-based search first
        facilities_filter = None
        if location_type.lower() == 'state':
            facilities_filter = func.lower(Facilities.state).like(f"%{location.lower()}%")
        elif location_type.lower() == 'city':
            facilities_filter = func.lower(Facilities.city).like(f"%{location.lower()}%")
        elif location_type.lower() == 'country':
            facilities_filter = func.lower(Facilities.country).like(f"%{location.lower()}%")

        if facilities_filter is not None:
            # Get matching facility NCT IDs
            matching_facilities_query = (
                select(Facilities.nct_id)
                .where(facilities_filter)
                .distinct()
            )
            
            facilities_result = await db_session.execute(matching_facilities_query)
            matching_nct_ids = [row[0] for row in facilities_result.all()]
            
            if matching_nct_ids:
                # Apply filter to main query
                filtered_query = query.where(TrialFinderDashboard.nct_id.in_(matching_nct_ids))
                logger.info(f"Text-based filter found {len(matching_nct_ids)} matching trials")
                return filtered_query

        # If no other filtering worked and we have coordinates, use distance-based search
        if user_lat is not None and user_lon is not None and max_distance is not None:
            return await filter_locations_by_distance(
                query,
                db_session,
                user_lat,
                user_lon,
                max_distance
            )

        return query

    except Exception as e:
        logger.error(f"Error in filter_by_location: {str(e)}")
        return query


async def filter_locations_by_distance(
    query,  # SQLAlchemy 2.0 select query
    db_session,  # Database session
    user_lat: float,
    user_lon: float,
    max_distance: float
):
    """
    Filter trials based on distance from a given location
    """
    try:
        logger.info(f"Distance-based filtering: lat={user_lat}, lon={user_lon}, max_distance={max_distance}")

        # Query to find facilities within range
        nearby_facilities_query = (
            select(Facilities.nct_id)
            .where(
                and_(
                    Facilities.latitude.isnot(None),
                    Facilities.longitude.isnot(None),
                    haversine_distance(
                        user_lat,
                        user_lon,
                        Facilities.latitude,
                        Facilities.longitude
                    ) <= max_distance
                )
            )
            .distinct()
        )

        # Execute the facilities query
        facilities_result = await db_session.execute(nearby_facilities_query)
        nearby_nct_ids = [row[0] for row in facilities_result.all()]

        if nearby_nct_ids:
            # Apply the filter to the main query
            filtered_query = query.where(TrialFinderDashboard.nct_id.in_(nearby_nct_ids))
            logger.info(f"Distance-based filter found {len(nearby_nct_ids)} trials within {max_distance} miles")
            return filtered_query
        else:
            logger.info("No trials found within the specified distance")
            # Return a query that will return no results
            return query.where(TrialFinderDashboard.nct_id == 'NO_RESULTS')

    except Exception as e:
        logger.error(f"Error in filter_locations_by_distance: {str(e)}")
        return query