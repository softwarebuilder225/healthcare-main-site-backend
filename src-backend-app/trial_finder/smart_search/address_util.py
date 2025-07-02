from typing import Optional, Tuple
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderServiceError
import logging

logger = logging.getLogger(__name__)

class AddressGeocoder:
    def __init__(self, timeout: int = 10):
        self.geolocator = Nominatim(user_agent="clinical_trials_finder", timeout=timeout)

    def get_coordinates(self, address: str) -> Optional[Tuple[float, float]]:
        """
        Convert address to coordinates (latitude, longitude)
        """
        try:
            # Handle ZIP code specific format
            if address.isdigit() and len(address) == 5:
                address = f"ZIP {address}, United States"
            
            location = self.geolocator.geocode(address)
            if location:
                return (location.latitude, location.longitude)
            return None
            
        except (GeocoderTimedOut, GeocoderServiceError) as e:
            logger.error(f"Geocoding error for address {address}: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error during geocoding: {str(e)}")
            return None