import os
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, and_, text, cast, Date

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.modules.trial_finder import TrialFinderDashboard
from common.sqlalchemy_models.ctgov_clone import Sponsors, Conditions, Facilities

# Import NLQ entity extraction for caching - using the central mechanism
from common.nlq.entity_extraction import extract_nlq_entities

# Import address utility for location processing
from trial_finder.smart_search.address_util import AddressGeocoder

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class UserCoordinates(BaseModel):
    """User coordinates for location-based search"""
    latitude: float
    longitude: float


class TrialFinderSmartSearchForm(BaseModel):
    """Request model for trial finder smart search"""
    user_id             : Optional[int] = Field(None, description="User ID for personalized results")
    query               : Optional[str] = Field(None, description="Natural language search query")
    conditions          : Optional[List[str]] = Field(default_factory=list, description="Conditions to filter by")
    interventions       : Optional[List[str]] = Field(default_factory=list, description="Interventions to filter by")
    sponsors            : Optional[List[str]] = Field(default_factory=list, description="Sponsors to filter by")
    all_keywords        : Optional[List[str]] = Field(default_factory=list, description="Keywords to search across nct_id, trial_identifier, and keywords fields")
    gender              : Optional[List[str]] = Field(default_factory=list, description="List of genders to filter by")
    age_range           : Optional[Dict[str, bool]] = Field(default_factory=dict, description="Age range filters")
    study_phases        : Optional[List[str]] = Field(default_factory=list, description="Study phases to filter by")
    study_types         : Optional[List[str]] = Field(default_factory=list, description="Study types to filter by")
    trial_statuses      : Optional[List[str]] = Field(default_factory=list, description="Trial statuses to filter by")
    study_start_date    : Optional[str] = Field(None, description="Minimum study start date")
    user_coordinates    : Optional[UserCoordinates] = Field(None, description="User location coordinates")
    page                : int = Field(0, ge=0, description="Page number (0-indexed)")
    limit               : int = Field(10, ge=1, le=100, description="Number of results per page")

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 123,
                "query": "trials recruiting for breast cancer near me",
                "conditions": ["breast cancer"],
                "interventions": ["chemotherapy"],
                "sponsors": ["Pfizer"],
                "all_keywords": ["NCT12345678"],
                "gender": ["female"],
                "age_range": {"adult": True, "child": False, "older_adult": False},
                "study_phases": ["PHASE2", "PHASE3"],
                "study_types": ["INTERVENTIONAL"],
                "trial_statuses": ["RECRUITING"],
                "study_start_date": "2020-01-01",
                "user_coordinates": {"latitude": 40.7128, "longitude": -74.0060},
                "page": 0,
                "limit": 10
            }
        }
    }


def build_trial_finder_filters(gender: List[str], age_range: Dict[str, bool], conditions: List[str], interventions: List[str], sponsors: List[str], all_keywords: List[str]):
    """Build filters for TrialFinderDashboard - shared logic with dashboard/statistics"""
    filters = []
    
    # Gender filtering
    if gender:
        gender_conditions = []
        for gender_value in gender:
            gender_conditions.append(TrialFinderDashboard.gender.ilike(gender_value))
        filters.append(or_(*gender_conditions))
    
    # Age Range filtering
    age_conditions = []
    if age_range.get("child"):
        age_conditions.append(TrialFinderDashboard.child == True)
    if age_range.get("older_adult"):
        age_conditions.append(TrialFinderDashboard.older_adult == True)
    if age_range.get("adult"):
        age_conditions.append(TrialFinderDashboard.adult == True)
    
    if age_conditions:
        filters.append(or_(*age_conditions))
    
    # Conditions Filtering
    if conditions:
        for condition in conditions:
            filters.append(func.array_to_string(TrialFinderDashboard.conditions, ',').ilike(f'%{condition}%'))
    
    # Interventions Filtering
    if interventions:
        for intervention in interventions:
            filters.append(func.array_to_string(TrialFinderDashboard.interventions, ',').ilike(f'%{intervention}%'))
    
    # Sponsors Filtering
    if sponsors:
        for sponsor in sponsors:
            filters.append(func.array_to_string(TrialFinderDashboard.sponsors, ',').ilike(f'%{sponsor}%'))
    
    # Keywords Filtering (nct_id, trial_identifier, keywords only)
    if all_keywords:
        for keyword in all_keywords:
            keyword_filters = [
                func.array_to_string(TrialFinderDashboard.keywords, ',').ilike(f'%{keyword}%'),
                func.array_to_string(TrialFinderDashboard.trial_identifier, ',').ilike(f'%{keyword}%'),
                TrialFinderDashboard.nct_id == keyword
            ]
            filters.append(or_(*keyword_filters))
    
    return filters


def apply_categorized_terms_filters(categorized_terms: Dict[str, Any]):
    """Apply filters based on categorized terms from LLM"""
    filters = []
    
    for column, terms in categorized_terms.items():
        if column in ['location', 'location_type', 'distance', 'use_local_coordinates']:
            continue  # Handle these separately
        
        if not terms:
            continue
            
        terms_list = terms if isinstance(terms, list) else [terms]
        
        if column == 'nct_id':
            filters.append(or_(*[TrialFinderDashboard.nct_id.ilike(f'%{term}%') for term in terms_list]))
        elif column == 'sponsors':
            filters.append(or_(*[func.array_to_string(TrialFinderDashboard.sponsors, ',').ilike(f'%{term}%') for term in terms_list]))
        elif column == 'conditions':
            filters.append(or_(*[func.array_to_string(TrialFinderDashboard.conditions, ',').ilike(f'%{term}%') for term in terms_list]))
        elif column == 'facilities':
            filters.append(or_(*[func.array_to_string(TrialFinderDashboard.facilities, ',').ilike(f'%{term}%') for term in terms_list]))
        elif column == 'interventions':
            filters.append(or_(*[func.array_to_string(TrialFinderDashboard.interventions, ',').ilike(f'%{term}%') for term in terms_list]))
        elif column == 'gender':
            filters.append(or_(*[TrialFinderDashboard.gender.ilike(term) for term in terms_list]))
        elif column == 'adult':
            if any(str(term).lower() in ['true', 'yes', '1'] for term in terms_list):
                filters.append(TrialFinderDashboard.adult == True)
        elif column == 'child':
            if any(str(term).lower() in ['true', 'yes', '1'] for term in terms_list):
                filters.append(TrialFinderDashboard.child == True)
        elif column == 'older_adult':
            if any(str(term).lower() in ['true', 'yes', '1'] for term in terms_list):
                filters.append(TrialFinderDashboard.older_adult == True)
    
    return filters


async def apply_location_filter(db: DBSession, categorized_terms: Dict[str, Any], form: TrialFinderSmartSearchForm):
    """Handle location-based filtering and return list of NCT IDs"""
    try:
        # Handle direct location search
        if categorized_terms.get('location'):
            location = categorized_terms['location']
            location_type = categorized_terms.get('location_type', 'address')
            distance = categorized_terms.get('distance', 50.0)
            
            # If we have coordinates in the location, try geocoding
            geocoder = AddressGeocoder()
            coordinates = await geocoder.get_coordinates(location)
            
            if coordinates:
                return await filter_by_coordinates(db, coordinates['lat'], coordinates['lng'], distance)
            else:
                return await filter_by_text_location(db, location, location_type)
                
        elif categorized_terms.get('use_local_coordinates') and form.user_coordinates:
            # Handle "near me" queries with user coordinates
            distance = categorized_terms.get('distance', 25.0)  # Default 25 miles for "near me"
            return await filter_by_coordinates(
                db, 
                form.user_coordinates.latitude, 
                form.user_coordinates.longitude,
                distance
            )
        
        return None  # No location filtering
        
    except Exception as e:
        logger.error(f"Error in location filtering: {str(e)}")
        return None


async def filter_by_coordinates(db: DBSession, lat: float, lon: float, max_distance: float):
    """Filter by distance using coordinates"""
    try:
        # Haversine distance calculation
        distance_calc = func.acos(
            func.least(1.0, func.cos(func.radians(lat)) * 
            func.cos(func.radians(Facilities.latitude)) * 
            func.cos(func.radians(lon - Facilities.longitude)) + 
            func.sin(func.radians(lat)) * 
            func.sin(func.radians(Facilities.latitude)))
        ) * 3959.87433  # Earth's radius in miles
        
        # Query for nearby facilities
        nearby_facilities_query = (
            select(Facilities.nct_id)
            .where(
                and_(
                    Facilities.latitude.isnot(None),
                    Facilities.longitude.isnot(None),
                    distance_calc <= max_distance
                )
            )
            .distinct()
        )
        
        result = await db.execute(nearby_facilities_query)
        nct_ids = [row[0] for row in result.fetchall()]
        
        logger.info(f"Found {len(nct_ids)} trials within {max_distance} miles of coordinates")
        return nct_ids if nct_ids else ['NO_RESULTS']  # Return dummy value if no results
        
    except Exception as e:
        logger.error(f"Error in coordinate-based filtering: {str(e)}")
        return None


async def filter_by_text_location(db: DBSession, location: str, location_type: str):
    """Filter by text-based location matching"""
    try:
        facilities_filter = None
        if location_type.lower() == 'state':
            facilities_filter = func.lower(Facilities.state).like(f"%{location.lower()}%")
        elif location_type.lower() == 'city':
            facilities_filter = func.lower(Facilities.city).like(f"%{location.lower()}%")
        elif location_type.lower() == 'country':
            facilities_filter = func.lower(Facilities.country).like(f"%{location.lower()}%")
        
        if facilities_filter is not None:
            matching_facilities_query = (
                select(Facilities.nct_id)
                .where(facilities_filter)
                .distinct()
            )
            
            result = await db.execute(matching_facilities_query)
            nct_ids = [row[0] for row in result.fetchall()]
            
            logger.info(f"Found {len(nct_ids)} trials matching location text: {location}")
            return nct_ids if nct_ids else ['NO_RESULTS']
        
        return None
        
    except Exception as e:
        logger.error(f"Error in text-based location filtering: {str(e)}")
        return None


async def extract_entities_from_query(query: str, db: DBSession) -> Dict[str, Any]:
    """
    Extract entities from a query using the central NLQ mechanism.
    Uses the same approach as SiteFilterProcessor.
    """
    try:
        logger.info(f"Extracting entities from query using central NLQ: {query}")
        
        # Get the model name from environment or use default
        model_name = os.environ.get("WEBSITE_MAP_NLQ_LLM_MODEL", "anthropic/claude-3-haiku-20240307")
        
        # Get cache duration from environment or use default (7 days for trials)
        cache_days = int(os.environ.get("NLQ_CACHE_DAYS", "7"))
        
        # Use the central extract_nlq_entities function with database caching and trial_search context
        extracted = await extract_nlq_entities(
            nlq_text=query,
            db=db,  # Pass the DB session for caching
            model_name=model_name,
            search_context="trial_search",  # Use trial_search context
            cache_days=cache_days
        )
        
        logger.info(f"Extracted entities from NLQ: {extracted}")
        return extracted
        
    except Exception as e:
        logger.error(f"Error in NLQ extraction: {str(e)}", exc_info=True)
        # Fallback to direct LLM call if there's an error with caching
        try:
            extracted = await extract_nlq_entities(
                nlq_text=query,
                db=None,  # No DB caching in fallback
                model_name=model_name,
                search_context="trial_search"
            )
            logger.info(f"Fallback extraction from NLQ: {extracted}")
            return extracted
        except Exception as fallback_error:
            logger.error(f"Fallback extraction also failed: {str(fallback_error)}")
            # Return empty structure matching trial search format
            return {
                "conditions": [], 
                "sponsors": [],
                "facilities": [],
                "interventions": [],
                "nct_id": [],
                "gender": None,
                "adult": None,
                "child": None,
                "older_adult": None,
                "location": None,
                "location_type": None,
                "use_local_coordinates": False,
                "distance": None
            }


async def handler(form: TrialFinderSmartSearchForm, db: DBSession):
    try:
        categorized_terms = {}
        
        # Step 1: Extract entities from the search query using central NLQ system
        if form.query:
            categorized_terms = await extract_entities_from_query(form.query, db)

        # Step 2: Handle location filtering
        location_nct_ids = await apply_location_filter(db, categorized_terms, form)

        # Build all filters
        base_filters = build_trial_finder_filters(form.gender, form.age_range, form.conditions, form.interventions, form.sponsors, form.all_keywords)
        categorized_filters = apply_categorized_terms_filters(categorized_terms)
        
        # Combine all base filters
        all_filters = base_filters + categorized_filters
        
        # Apply additional filters
        if form.study_phases:
            all_filters.append(or_(*[TrialFinderDashboard.phase.ilike(phase) for phase in form.study_phases]))
        
        if form.study_types:
            all_filters.append(or_(*[TrialFinderDashboard.study_type.ilike(f'%{study_type}%') for study_type in form.study_types]))
        
        if form.trial_statuses:
            all_filters.append(or_(*[TrialFinderDashboard.overall_status.ilike(f'%{status}%') for status in form.trial_statuses]))
        
        if form.study_start_date:
            try:
                # Convert string date to datetime object, then extract date
                start_date = datetime.strptime(form.study_start_date, '%Y-%m-%d').date()
                all_filters.append(TrialFinderDashboard.start_date >= start_date)
            except Exception as e:
                logger.error(f"Error filtering by start date: {e}")
        
        # Add location filter if we have location NCT IDs
        if location_nct_ids is not None:
            all_filters.append(TrialFinderDashboard.nct_id.in_(location_nct_ids))
        
        # Define columns to select
        selected_columns = [
            TrialFinderDashboard.nct_id,
            TrialFinderDashboard.brief_title,
            TrialFinderDashboard.phase,
            TrialFinderDashboard.trial_identifier,
            TrialFinderDashboard.lead_sponsor,
            TrialFinderDashboard.conditions,
            TrialFinderDashboard.facility_dashboard,
            TrialFinderDashboard.study_type,
            TrialFinderDashboard.overall_status,
            TrialFinderDashboard.start_date,
            TrialFinderDashboard.gender,
            TrialFinderDashboard.adult,
            TrialFinderDashboard.child,
            TrialFinderDashboard.older_adult,
        ]
        
        # Build base filter condition
        base_filter = and_(*all_filters) if all_filters else True
        
        # Step 3: Get total count
        count_query = select(func.count(TrialFinderDashboard.nct_id)).where(base_filter)
        count_result = await db.execute(count_query)
        total_count = count_result.scalar() or 0
        
        # Step 4: Get main results
        main_query = select(*selected_columns).where(base_filter).limit(form.limit).offset(form.page * form.limit)
        results_result = await db.execute(main_query)
        results = results_result.fetchall()
        
        # Step 5: Get statistics if we have results
        if total_count > 0:
            try:
                # Handle the case where base_filter might be True (no filters applied)
                filter_condition = base_filter if all_filters else None
                
                # Get sponsor counts using proper join syntax
                sponsor_counts_query = (
                    select(Sponsors.name, func.count(Sponsors.nct_id).label('count'))
                    .select_from(TrialFinderDashboard.__table__.join(Sponsors.__table__, TrialFinderDashboard.nct_id == Sponsors.nct_id))
                    .group_by(Sponsors.name)
                    .order_by(text('count DESC'))
                    .limit(5)
                )
                if filter_condition is not None:
                    sponsor_counts_query = sponsor_counts_query.where(filter_condition)
                
                sponsor_counts_result = await db.execute(sponsor_counts_query)
                sponsor_counts = sponsor_counts_result.fetchall()
                
                # Get phase counts directly from TrialFinderDashboard
                phase_counts_query = (
                    select(TrialFinderDashboard.phase, func.count(TrialFinderDashboard.nct_id).label('count'))
                    .where(TrialFinderDashboard.phase.isnot(None))
                    .group_by(TrialFinderDashboard.phase)
                    .order_by(text('count DESC'))
                )
                if filter_condition is not None:
                    phase_counts_query = phase_counts_query.where(filter_condition)
                
                phase_counts_result = await db.execute(phase_counts_query)
                phase_counts = phase_counts_result.fetchall()
                
                # Get study type counts directly from TrialFinderDashboard
                study_type_counts_query = (
                    select(TrialFinderDashboard.study_type, func.count(TrialFinderDashboard.nct_id).label('count'))
                    .where(TrialFinderDashboard.study_type.isnot(None))
                    .group_by(TrialFinderDashboard.study_type)
                )
                if filter_condition is not None:
                    study_type_counts_query = study_type_counts_query.where(filter_condition)
                
                study_type_counts_result = await db.execute(study_type_counts_query)
                study_type_counts = study_type_counts_result.fetchall()
                
                # Get total unique sponsors using proper join syntax
                total_sponsors_query = (
                    select(func.count(func.distinct(Sponsors.name)))
                    .select_from(TrialFinderDashboard.__table__.join(Sponsors.__table__, TrialFinderDashboard.nct_id == Sponsors.nct_id))
                )
                if filter_condition is not None:
                    total_sponsors_query = total_sponsors_query.where(filter_condition)
                
                total_sponsors_result = await db.execute(total_sponsors_query)
                total_sponsors = total_sponsors_result.scalar() or 0
                
            except Exception as e:
                logger.error(f"Error getting statistics: {str(e)}")
                # Fallback to empty statistics if there's an error
                sponsor_counts = []
                phase_counts = []
                study_type_counts = []
                total_sponsors = 0
        else:
            sponsor_counts = []
            phase_counts = []
            study_type_counts = []
            total_sponsors = 0
        
        # Transform results
        data = []
        for result in results:
            trial_data = {
                "nct_id": result.nct_id,
                "brief_title": result.brief_title,
                "phase": result.phase,
                "trial_identifier": result.trial_identifier,
                "lead_sponsor": result.lead_sponsor,
                "conditions": result.conditions,
                "facility_dashboard": result.facility_dashboard,
                "study_type": result.study_type,
                "overall_status": result.overall_status,
                "start_date": result.start_date,
                "gender": result.gender,
                "age_range": {
                    "adult": result.adult,
                    "child": result.child,
                    "older_adult": result.older_adult
                }
            }
            data.append(trial_data)
        
        # Get pagination metadata
        pagination = get_pagination_dict(
            total_count=total_count,
            page=form.page,
            limit=form.limit
        )
        
        # Return response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Smart search completed successfully",
            data={
                "trials": data,
                "total": total_count,
                "pagination": pagination,
                "extracted_entities": categorized_terms,  # Renamed for clarity
                "statistics": {
                    "total_sponsors": total_sponsors,
                    "sponsor_counts": {sponsor: count for sponsor, count in sponsor_counts},
                    "phase_counts": {phase: count for phase, count in phase_counts},
                    "study_type_counts": {study_type: count for study_type, count in study_type_counts}
                }
            }
        )
        
    except Exception as e:
        logger.error(f"Error in smart search: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error in smart search: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = TrialFinderSmartSearchForm(
        user_id=None,
        # query="trials recruiting for breast cancer",
        conditions=[],
        interventions=[],
        sponsors=[],
        all_keywords=[],
        # gender=[],
        # age_range={"adult": True, "child": False, "older_adult": False},
        # study_phases=["PHASE2", "PHASE3"],
        study_types=["EXPANDED_ACCESS"],
        # trial_statuses=["RECRUITING"],
        # study_start_date="2020-01-01",
        # page=0,
        # limit=10
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)