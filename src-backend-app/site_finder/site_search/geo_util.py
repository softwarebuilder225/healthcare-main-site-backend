from typing import List, Dict, Optional, Tuple
from functools import lru_cache
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderServiceError
from sqlalchemy import cast, Float, func, or_, and_, String, select, literal_column
from sqlalchemy.orm import Query
from sqlalchemy_models.ctgov import TrialFinderDashboard, Facilities
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def haversine_distance(lat1, lon1, lat2, lon2):
    """
    More accurate haversine distance calculation
    """
    return func.acos(
        func.least(1.0, func.cos(func.radians(lat1)) * 
        func.cos(func.radians(lat2)) * 
        func.cos(func.radians(lon1 - lon2)) + 
        func.sin(func.radians(lat1)) * 
        func.sin(func.radians(lat2)))
    ) * 3959.87433  # Earth's radius in miles

def filter_by_location(
    query_trial_finder: Query,
    location: str,
    location_type: str,
    user_lat: float = None,
    user_lon: float = None,
    max_distance: float = None
) -> Query:
    """
    Filter trials based on location, first trying exact matches, then using coordinate-based search
    """
    try:
        logger.info(f"Filtering by location: {location} (type: {location_type}, coords: {user_lat},{user_lon}, distance: {max_distance})")
        
        initial_count = query_trial_finder.count()
        logger.info(f"Initial query count: {initial_count}")

        # For ZIP codes and addresses, go straight to coordinate-based search if coordinates are available
        if location_type.lower() in ['zip', 'address'] and user_lat is not None and user_lon is not None:
            return filter_locations_by_distance(
                query_trial_finder,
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
            matching_facilities = (
                select(Facilities.nct_id)
                .where(facilities_filter)
                .distinct()
                .scalar_subquery()
            )

            filtered_query = query_trial_finder.where(
                TrialFinderDashboard.nct_id.in_(matching_facilities)
            )

            filtered_count = filtered_query.count()
            logger.info(f"Text-based filter count: {filtered_count}")

            return filtered_query

        # If no other filtering worked and we have coordinates, use distance-based search
        if user_lat is not None and user_lon is not None and max_distance is not None:
            return filter_locations_by_distance(
                query_trial_finder,
                user_lat,
                user_lon,
                max_distance
            )

        return query_trial_finder

    except Exception as e:
        logger.error(f"Error in filter_by_location: {str(e)}")
        logger.exception("Full traceback:")
        return query_trial_finder

def filter_locations_by_distance(
    query_trial_finder: Query,
    user_lat: float,
    user_lon: float,
    max_distance: float
) -> Query:
    """
    Filter trials based on distance from a given location.
    """
    try:
        logger.info(f"Distance-based filtering: lat={user_lat}, lon={user_lon}, max_distance={max_distance}")

        # Subquery to find facilities within range
        nearby_facilities = (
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
            .scalar_subquery()
        )

        # Apply the filter to the main query
        filtered_query = query_trial_finder.where(
            TrialFinderDashboard.nct_id.in_(nearby_facilities)
        )

        filtered_count = filtered_query.count()
        logger.info(f"Distance-based filter count: {filtered_count}")

        return filtered_query

    except Exception as e:
        logger.error(f"Error in filter_locations_by_distance: {str(e)}")
        logger.exception("Full traceback:")
        return query_trial_finder