import logging
import os
from typing     import List, Dict, Any, Optional, Tuple
from sqlalchemy import select, func, or_, and_, cast, String, Boolean

from common.db.dependencies                     import DBSession
from common.sqlalchemy_models.sites.site        import KitsaSite, KitsaSiteNameLocation, KitsaCtGovSiteMapping
from common.sqlalchemy_models.sites.metrics     import SiteStatistics
from common.sqlalchemy_models.user.saved_sites  import UserSavedSite
from common.sqlalchemy_models.sites.helpers     import SiteConditions, SiteSponsors
from common.sqlalchemy_models.ctgov_clone       import Facilities  # Added import for Facilities model

from common.nlq.entity_extraction               import extract_nlq_entities, get_or_create_nlq_result

logger = logging.getLogger(__name__)

# Define valid recruitment status values
VALID_RECRUITMENT_STATUSES = [
    "TERMINATED",
    "WITHDRAWN",
    "ENROLLING_BY_INVITATION",
    "RECRUITING",
    "ACTIVE_NOT_RECRUITING",
    "SUSPENDED", 
    "COMPLETED",
    "AVAILABLE",
    "NOT_YET_RECRUITING"
]

class SiteFilterProcessor:
    """Common class to process filters for site queries for both map and list views"""
    
    def __init__(self, db: DBSession):
        self.db = db
        self.processed_filters = None  # Add this to store processed filters
    
    async def run_extract_nlq_entities(self, nlq_text: str) -> Dict[str, Any]:
        """
        Extract entities from natural language query using cached results or LLM
        Returns extracted condition and sponsor names
        """
        logger.info(f"Processing NLQ: {nlq_text}")
        
        # Get the model name from environment or use default
        model_name = os.environ.get("WEBSITE_MAP_NLQ_LLM_MODEL", "groq/llama3-70b-8192")
        
        # Get cache duration from environment or use default (14 days)
        cache_days = int(os.environ.get("NLQ_CACHE_DAYS", "14"))
        
        # Use the central extract_nlq_entities function with database caching
        try:
            extracted = await extract_nlq_entities(
                nlq_text, 
                db=self.db,  # Pass the DB session for caching
                model_name=model_name,
                cache_days=cache_days
            )
            logger.info(f"Extracted entities from NLQ: {extracted}")
            return extracted
        except Exception as e:
            logger.error(f"Error in NLQ extraction: {str(e)}", exc_info=True)
            # Fallback to direct LLM call if there's an error with caching
            extracted = await extract_nlq_entities(
                nlq_text,
                db=None,  # No DB caching in fallback
                model_name=model_name
            )
            logger.info(f"Fallback extraction from NLQ: {extracted}")
            return extracted
    
    async def build_base_query(self, user_id: Optional[int] = None):
        """Build the base query with site information and statistics"""
        
        # Start with fields common to both map and list views
        base_fields = [
            KitsaSite.id,
            KitsaSite.kitsa_id,
            KitsaSite.profile_id,
            KitsaSiteNameLocation.id.label('location_id'),
            KitsaSiteNameLocation.name,
            KitsaSiteNameLocation.address,
            KitsaSiteNameLocation.city,
            KitsaSiteNameLocation.state,
            KitsaSiteNameLocation.zip,
            KitsaSiteNameLocation.country,
            KitsaSiteNameLocation.latitude,
            KitsaSiteNameLocation.longitude,
            # Include the statistics we need
            SiteStatistics.recruiting_trials_count,
            SiteStatistics.unique_sponsors_count,
            SiteStatistics.unique_conditions_count,
            SiteStatistics.total_trials_count,
            SiteStatistics.all_conditions,
            SiteStatistics.all_sponsors,
        ]
        
        # If user_id is present, add information about saved sites (UserSavedSite)
        if user_id:
            # Create the new query with saved site information
            user_fields = base_fields + [
                # Use func.bool to check if site is saved by the user
                func.bool(UserSavedSite.id != None).label("is_saved")
            ]
            
            base_query = (
                select(*user_fields)
                .join(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
                .outerjoin(SiteStatistics, KitsaSite.id == SiteStatistics.site_id)
                # Left join with UserSavedSite to check if the site is saved by this user
                .outerjoin(
                    UserSavedSite, 
                    and_(
                        UserSavedSite.site_id == KitsaSite.id,
                        UserSavedSite.user_id == user_id
                    )
                )
            )
        else:
            # Add is_saved = False when no user_id is provided
            base_fields = base_fields + [
                # Include is_saved as False when no user is logged in
                func.cast(False, Boolean).label("is_saved")
            ]
            
            # Base query joining with site location and statistics
            base_query = (
                select(*base_fields)
                .join(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
                # Left join with SiteStatistics to ensure we get all sites even if they don't have statistics
                .outerjoin(SiteStatistics, KitsaSite.id == SiteStatistics.site_id)
            )
        
        return base_query

    async def apply_bounding_box_filter(self, query, min_lat: float, min_lon: float, max_lat: float, max_lon: float):
        """Apply bounding box filter for map view"""
        query = query.filter(
            KitsaSiteNameLocation.latitude >= min_lat,
            KitsaSiteNameLocation.latitude <= max_lat,
            KitsaSiteNameLocation.longitude >= min_lon,
            KitsaSiteNameLocation.longitude <= max_lon
        )
        return query
    
    async def process_filters(self, filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Process filters and return the processed version"""
        if not filters:
            return {}
            
        # Create a copy to avoid modifying the original
        processed = filters.copy()
            
        # Process NLQ and convert it to structured filters
        if nlq := processed.get("nlq"):
            # Extract entities from natural language query
            extracted = await self.run_extract_nlq_entities(nlq)
            
            # Add extracted conditions and sponsors to the filters
            if "conditions" in extracted and extracted["conditions"] is not None:
                # Convert conditions to list if it's a string
                if "conditions" in processed:
                    if isinstance(processed["conditions"], str):
                        processed["conditions"] = [processed["conditions"]]
                else:
                    processed["conditions"] = []
                
                # Now safely extend the list
                processed["conditions"].extend(extracted.get("conditions", []))
                
            if "sponsors" in extracted and extracted["sponsors"] is not None:
                # Convert sponsors to list if it's a string
                if "sponsors" in processed:
                    if isinstance(processed["sponsors"], str):
                        processed["sponsors"] = [processed["sponsors"]]
                else:
                    processed["sponsors"] = []
                
                # Now safely extend the list
                processed["sponsors"].extend(extracted.get("sponsors", []))
            
            # Extract recruitment status if present in NLQ
            if "recruitment_status" in extracted:
                recruit_status = extracted.get("recruitment_status")
                if recruit_status and isinstance(recruit_status, str):
                    # Uppercase for consistent matching
                    processed["recruit_status"] = recruit_status.upper()
            
            # Copy over additional location-related fields
            location_fields = ["city", "state", "zip", "country"]
            for field in location_fields:
                if field in extracted and extracted[field] is not None:
                    processed[field] = extracted[field]
        
        # Also ensure that conditions and sponsors are always lists for other filters
        if "conditions" in processed and isinstance(processed["conditions"], str):
            processed["conditions"] = [processed["conditions"]]
        if "sponsors" in processed and isinstance(processed["sponsors"], str):
            processed["sponsors"] = [processed["sponsors"]]
        
        if "recruit_status" in processed and processed["recruit_status"] is not None:
            processed["recruit_status"] = processed["recruit_status"].upper()
        
        return processed
        
    async def apply_filters(self, query, processed_filters: Optional[Dict[str, Any]] = None):
        """Apply filters to query including location, conditions, sponsors, recruit status, and NLQ"""
        if not processed_filters:
            return query
        
        # Apply location filters - make them case insensitive
        if state := processed_filters.get("state"):
            query = query.filter(func.lower(KitsaSiteNameLocation.state) == func.lower(state))
        
        if city := processed_filters.get("city"):
            query = query.filter(func.lower(KitsaSiteNameLocation.city) == func.lower(city))
            
        if zip_code := processed_filters.get("zip"):
            query = query.filter(func.lower(KitsaSiteNameLocation.zip) == func.lower(zip_code))

        if country := processed_filters.get("country"):
            query = query.filter(func.lower(KitsaSiteNameLocation.country) == func.lower(country))
        
        # Apply condition filters - OPTIMIZED version using a single query
        if conditions := processed_filters.get("conditions"):
            # Create a combined subquery with all conditions at once
            condition_filters = []
            for condition in conditions:
                condition_filters.append(
                    or_(
                        SiteConditions.condition_name.ilike(f"%{condition}%"),
                        SiteConditions.normalized_name.ilike(f"%{condition}%")
                    )
                )
                
            if condition_filters:
                condition_subquery = (
                    select(SiteConditions.site_id)
                    .where(or_(*condition_filters))
                    .group_by(SiteConditions.site_id)
                )
                query = query.filter(KitsaSite.id.in_(condition_subquery.scalar_subquery()))
        
        # Apply sponsor filters - OPTIMIZED version using a single query
        if sponsors := processed_filters.get("sponsors"):
            # Create a combined subquery with all sponsors at once
            sponsor_filters = []
            for sponsor in sponsors:
                sponsor_filters.append(
                    or_(
                        SiteSponsors.sponsor_name.ilike(f"%{sponsor}%"),
                        SiteSponsors.normalized_name.ilike(f"%{sponsor}%")
                    )
                )
                
            if sponsor_filters:
                sponsor_subquery = (
                    select(SiteSponsors.site_id)
                    .where(or_(*sponsor_filters))
                    .group_by(SiteSponsors.site_id)
                )
                query = query.filter(KitsaSite.id.in_(sponsor_subquery.scalar_subquery()))
        
        # Apply recruitment status filter - NEW
        if recruit_status := processed_filters.get("recruit_status"):
            # Validate recruitment status
            if recruit_status.upper() in VALID_RECRUITMENT_STATUSES:
                # Create subquery to find sites with specified recruitment status
                recruit_subquery = (
                    select(KitsaCtGovSiteMapping.site_id)
                    .join(
                        Facilities, 
                        KitsaCtGovSiteMapping.ctgov_facility_id == Facilities.id
                    )
                    .where(
                        # Case-insensitive comparison
                        func.upper(Facilities.status) == recruit_status.upper()
                    )
                    .group_by(KitsaCtGovSiteMapping.site_id)
                )
                
                # Apply the filter to the main query
                query = query.filter(KitsaSite.id.in_(recruit_subquery.scalar_subquery()))
            else:
                logger.warning(f"Invalid recruitment status filter: {recruit_status}")
                
        return query
    
    async def apply_pagination(self, query, page: int = 0, limit: int = 20):
        """
        Apply pagination to query
        
        Args:
            query: The SQLAlchemy query to paginate
            page: Page number (0-based)
            limit: Results per page
            
        Returns:
            Paginated query
        """
        # Calculate offset from page (0-based) and limit
        offset = page * limit
        return query.offset(offset).limit(limit)
    
    async def apply_sorting(self, query, sort_by: str = None, sort_dir: str = "asc"):
        """Apply sorting to query"""
        if not sort_by:
            # Default sort by name
            return query.order_by(KitsaSiteNameLocation.name)
            
        # Define sort field mapping
        sort_fields = {
            "name": KitsaSiteNameLocation.name,
            "city": KitsaSiteNameLocation.city,
            "state": KitsaSiteNameLocation.state,
            "zip": KitsaSiteNameLocation.zip,
            "country": KitsaSiteNameLocation.country,
            "recruiting_trials_count": SiteStatistics.recruiting_trials_count,
            "total_trials_count": SiteStatistics.total_trials_count,
            "unique_sponsors_count": SiteStatistics.unique_sponsors_count,
            "unique_conditions_count": SiteStatistics.unique_conditions_count,
        }
        
        # Get sort field or default to name
        sort_field = sort_fields.get(sort_by, KitsaSiteNameLocation.name)
        
        # Apply sort direction
        if sort_dir.lower() == "desc":
            return query.order_by(sort_field.desc())
        else:
            return query.order_by(sort_field)
    
    async def query_sites(self, 
                         processed_filters: Optional[Dict[str, Any]] = None,
                         bounds: Optional[Tuple[float, float, float, float]] = None,
                         user_id: Optional[int] = None,
                         page: Optional[int] = None,
                         limit: Optional[int] = None,
                         sort_by: Optional[str] = None,
                         sort_dir: Optional[str] = "asc") -> List:
        """
        Main entry point for querying sites with filtering, pagination and sorting
        
        Args:
            processed_filters: Dictionary of processed filters to apply
            bounds: Optional bounding box as (min_lon, min_lat, max_lon, max_lat)
            user_id: Optional user ID for saved sites
            page: Page number for pagination
            limit: Results per page
            sort_by: Field to sort by
            sort_dir: Sort direction (asc/desc)
            
        Returns:
            List of site objects
        """
        # Build base query
        query = await self.build_base_query(user_id)
        
        # Apply bounding box filter if provided
        if bounds:
            min_lon, min_lat, max_lon, max_lat = bounds
            query = await self.apply_bounding_box_filter(query, min_lat, min_lon, max_lat, max_lon)
        
        # Apply other filters
        query = await self.apply_filters(query, processed_filters)
        
        # Apply sorting
        query = await self.apply_sorting(query, sort_by, sort_dir)
        
        # Apply pagination if requested
        if page and limit:
            query = await self.apply_pagination(query, page, limit)
        elif limit:
            # Just apply limit without pagination
            query = query.limit(limit)
            
        # Execute the query
        result = await self.db.execute(query)
        return result.all()
    
    async def count_filtered_sites(self, 
                                processed_filters: Optional[Dict[str, Any]] = None,
                                bounds: Optional[Tuple[float, float, float, float]] = None) -> int:
        """Get total count of sites matching filters for pagination using window functions"""
        # Start with a base query that includes a window function for counting
        base_query = (
            select(
                KitsaSite.id,
                func.count().over().label('total_count')
            )
            .join(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
            .outerjoin(SiteStatistics, KitsaSite.id == SiteStatistics.site_id)
        )
        
        # Apply bounding box filter if provided
        if bounds:
            min_lon, min_lat, max_lon, max_lat = bounds
            base_query = await self.apply_bounding_box_filter(base_query, min_lat, min_lon, max_lat, max_lon)
        
        # Apply filters to base query
        base_query = await self.apply_filters(base_query, processed_filters)
        
        # Limit to just one row since we're using a window function for the count
        base_query = base_query.limit(1)
        
        # Execute the query and extract the count
        result = await self.db.execute(base_query)
        row = result.first()
        
        # Return 0 if no results, otherwise return the total_count from the window function
        return row.total_count if row else 0