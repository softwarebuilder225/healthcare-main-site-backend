import logging
from typing                     import Any, Dict, List, Optional
from dataclasses                import dataclass
from sqlalchemy                 import func, or_, and_
from sqlalchemy.orm             import Query
from sqlalchemy_models.ctgov    import TrialFinderDashboard, Sponsors, Conditions, Facilities
from sqlalchemy_models.ctgov    import Facilities
from util_postgres              import process_event_rds, publish_error_message, get_db_session, Event

from categorize_query           import categorize_query
from geo_util                   import filter_by_location
from address_util               import AddressGeocoder

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class UserCoordinates:
    latitude: Optional[float]
    longitude: Optional[float]
    radius: float = 50.0

@dataclass
class SearchCriteria:
    gender: List[str]
    age_range: Dict[str, str]
    all_keywords: str
    page: int
    limit: int
    query: str
    user_coordinates: Optional[UserCoordinates] = None


def get_radius_by_location_type(location_type: str, specified_distance: float = None) -> float:
    """
    Determine appropriate search radius based on location type
    """
    if specified_distance:
        return float(specified_distance)

    # Default radii for different location types (in miles)
    default_radii = {
        "zip": 50.0,
        "city": 100.0,
        "state": 500.0,
        "country": 3000.0,
        "address": 25.0
    }
    
    return default_radii.get(location_type.lower(), 50.0)

def apply_term_filters(query: Query, column: str, terms: Any, model: TrialFinderDashboard) -> Query:
    """Apply filters based on categorized terms."""
    terms_list = terms if isinstance(terms, list) else [terms]
    
    filter_mappings = {
        'nct_id'        : lambda: or_(*[model.nct_id.ilike(f'%{term}%') for term in terms_list]),
        'sponsors'      : lambda: or_(*[func.array_to_string(model.sponsors, ',').ilike(f'%{term}%') for term in terms_list]),
        'conditions'    : lambda: or_(*[func.array_to_string(model.conditions, ',').ilike(f'%{term}%') for term in terms_list]),
        'facilities'    : lambda: or_(*[func.array_to_string(model.facilities, ',').ilike(f'%{term}%') for term in terms_list]),
        'interventions' : lambda: or_(*[func.array_to_string(model.interventions, ',').ilike(f'%{term}%') for term in terms_list]),
        'gender'        : lambda: or_(*[model.gender.ilike(term) for term in terms_list]),
        'adult'         : lambda: model.adult == any(str(term).lower() in ['true', 'yes', '1'] for term in terms_list),
        'child'         : lambda: model.child == any(str(term).lower() in ['true', 'yes', '1'] for term in terms_list),
        'older_adult'   : lambda: model.older_adult == any(str(term).lower() in ['true', 'yes', '1'] for term in terms_list)
    }

    if column in filter_mappings:
        return query.filter(filter_mappings[column]())
    return query

def apply_search_filters(query: Query, criteria: SearchCriteria, model: TrialFinderDashboard) -> Query:
    """Apply all search filters to the query."""
    if criteria.gender:
        query = query.filter(or_(*[model.gender.ilike(value) for value in criteria.gender]))

    age_conditions = [
        (model.child, criteria.age_range.get("child")),
        (model.older_adult, criteria.age_range.get("older_adult")),
        (model.adult, criteria.age_range.get("adult"))
    ]
    age_filters = [condition for condition, value in age_conditions if value]
    if age_filters:
        query = query.filter(or_(*age_filters))

    if criteria.all_keywords:
        keyword_filters = [
            func.array_to_string(model.conditions, ',').ilike(f'%{criteria.all_keywords}%'),
            func.array_to_string(model.interventions, ',').ilike(f'%{criteria.all_keywords}%'),
            func.array_to_string(model.keywords, ',').ilike(f'%{criteria.all_keywords}%'),
            model.nct_id == criteria.all_keywords
        ]
        query = query.filter(or_(*keyword_filters))

    return query

@process_event_rds("page", "limit")
def handler(event: Dict[str, Any], context: Any, e: Event, pg_conn: Any) -> Dict[str, Any]:
    try:
        with get_db_session() as session:

            geocoder = AddressGeocoder()

            criteria = SearchCriteria(
                gender=e.event_body.get("gender", []),
                age_range=e.event_body.get("age_range", {}),
                all_keywords=e.event_body.get("all_keywords", ""),
                page=e.event_body.get("page", 0),
                limit=e.event_body.get("limit", 10),
                query=e.event_body.get("query", ""),
                user_coordinates=None
            )


            # Build base query
            query = session.query(TrialFinderDashboard)

            # Apply categorized terms
            try:
                categorized_terms = categorize_query(criteria.query) if criteria.query else {}
                logger.info(f"Categorized terms: {categorized_terms}")

                # Handle location search
                if categorized_terms.get('location'):
                    location = categorized_terms['location']
                    location_type = categorized_terms.get('location_type', 'address')
                    distance = get_radius_by_location_type(
                        location_type,
                        categorized_terms.get('distance')
                    )
                    
                    logger.info(f"Location search: {location} ({location_type})")

                    # Get coordinates for potential fallback
                    coordinates = None
                    if geocoder:
                        coordinates = geocoder.get_coordinates(location)
                        if coordinates:
                            logger.info(f"Got coordinates for location: {coordinates}")

                    # Convert address to coordinates
                    query = filter_by_location(
                            query,
                            location=location,
                            location_type=location_type,
                            user_lat=coordinates[0] if coordinates else None,
                            user_lon=coordinates[1] if coordinates else None,
                            max_distance=distance
                        )                    

                # Handle "near me" searches
                elif categorized_terms.get('use_local_coordinates') and e.event_body.get('user_coordinates'):
                    user_coords = e.event_body['user_coordinates']
                    distance = float(categorized_terms.get('distance', 50.0))
                    
                    # Use filter_by_location instead
                    query = filter_by_location(
                        query,
                        location="current location",  # descriptive placeholder
                        location_type="coordinates",  # new type for direct coordinate search
                        user_lat=float(user_coords.get('latitude')),
                        user_lon=float(user_coords.get('longitude')),
                        max_distance=distance
                    )

                for column, terms in categorized_terms.items():
                    if terms and column not in ['distance', 'address', 'use_local_coordinates']:
                        query = apply_term_filters(query, column, terms, TrialFinderDashboard)

            except Exception as err:
                logger.error(f"Error in query categorization: {err}")


            # Apply remaining filters
            query = apply_search_filters(query, criteria, TrialFinderDashboard)

            # Execute query with pagination
            total_count = query.count()
            results = query.limit(criteria.limit).offset(criteria.page * criteria.limit).all()

            statistics = {
                'total_trials'      : total_count,
                'total_sponsors'    : query.join(Sponsors   , Sponsors.nct_id == TrialFinderDashboard.nct_id).with_entities(func.count(func.distinct(Sponsors.name))).scalar(),
                'total_conditions'  : query.join(Conditions , Conditions.nct_id == TrialFinderDashboard.nct_id).with_entities(func.count(func.distinct(Conditions.conditions))).scalar(),
                'total_facilities'  : query.join(Facilities , Facilities.nct_id == TrialFinderDashboard.nct_id).with_entities(func.count(func.distinct(Facilities.facility_name_id))).scalar()
            }
            

            # Format output
            output_columns = ['nct_id', 'brief_title', 'lead_sponsor', 'conditions', 'facility_dashboard']
            return {
                'total': total_count,
                'statistics': statistics,
                'categorized_terms': categorized_terms,
                'data': [{key: result.as_dict()[key] for key in output_columns} for result in results]
            }

    except Exception as e:
        return publish_error_message(e)

if __name__ == "__main__":
    event = {
        "context": {"sub": "kitsa_backend_operations"},
        "body": {
            "_rds_conn_": "local",
            "page": 0,
            "limit": 1,
            "all_keywords": "",
            "gender": [],
            "age_range": {"adult": "", "child": "", "older_adult": ""},
            "query": "Give me the trial information for NCT06268730"
        },
    }
    print(handler(event, ""))


# Give me the trial information for NCT06268730
# I am suffering for Tall Cell Variant Thyroid Cancer. Can you find clinical trials recruiting for my condition
# Can you find clinical trials recruiting in  United States
# Find clinical trials recruiting for breast cancer near me
# I am suffering for Stage 4 Lung Cancer. Can you find clinical trials recruiting for my condition near Pin Code 07076
# Can you list all trials that are recruiting for pancreatic cancer in texas
# List all clinical trials sponsored by Eli Lilly and Company
# List all trials that test Molecular tumor board assisted care
# List all clinical trials that are recruiting male participants
# List all clinical trials that are recruiting only female participants
# List all trials open for senior citizen participants
# List all trials recruiting for childers
# List all the trials within 10 miles from my current location