from fastapi import APIRouter
from pydantic import BaseModel
from typing import Dict, Any


from map.active_trials.handler_map_active_trials import handler as handler_map_active_trial, MapActiveTrialsForm


# Create router with prefix and tag
map_router = APIRouter()

class APIEvent(BaseModel):
    context: Dict[str, Any]
    body: Dict[str, Any]

# Contact US Route
@map_router.get(
        "/active_trials",
       summary = "Get Active Trials for a Site",
       description= "Return Active Trials running at a site when the site is clicked on Site Finder Map"
        )
async def main(
    request: MapActiveTrialsForm
    ):
    """
    Find Active Trials for a Site on Map

    - **facility_name_id**: Site Name - Concatenation of Name, City, State, Zip, Country separated by commas (required)
    - **(lat, lon)**: Latitude / Longitude Tuple - Latitude & Logitude of a location returned as tuple (required)
    
    """
    return await handler_map_active_trial(request)
