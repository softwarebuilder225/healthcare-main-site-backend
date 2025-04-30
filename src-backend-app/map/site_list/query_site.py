import logging
import json
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy import select, func, or_, and_, cast, String
from datetime import datetime

from common.db.dependencies import DBSession
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation
from common.sqlalchemy_models.sites.metrics import SiteStatistics
from common.sqlalchemy_models.user.saved_sites import UserSavedSite
from common.sqlalchemy_models.sites.helpers import SiteConditions, SiteSponsors

logger = logging.getLogger(__name__)

class SiteFilterProcessor:
    """Common class to process filters for site queries for both map and list views"""
    
    def __init__(self, db: DBSession):
        self.db = db
        self.processed_filters = None  # Add this to store processed filters
    
    async def extract_nlq_entities(self, nlq_text: str) -> Dict[str, Any]:
        """
        Extract entities from natural language query using a language model
        Returns extracted condition and sponsor names
        """
        # This is a placeholder for the LLM integration
        # You would implement your actual NLQ processing here
        
        logger.info(f"Processing NLQ: {nlq_text}")
        
        # Simple keyword matching for now - you'd replace this with proper LLM calls
        extracted = {}
        
        # Very basic extraction logic - in real implementation, use a proper LLM
        nlq_lower = nlq_text.lower()
        
        # Example condition extraction - replace with actual LLM call
        if "cancer" in nlq_lower:
            extracted["conditions"] = ["cancer"]
        elif "diabetes" in nlq_lower:
            extracted["conditions"] = ["diabetes"]
            
        # Example sponsor extraction - replace with actual LLM call
        if "pfizer" in nlq_lower:
            extracted["sponsors"] = ["Pfizer"]
        elif "merck" in nlq_lower:
            extracted["sponsors"] = ["Merck"]
            
        logger.info(f"Extracted entities from NLQ: {extracted}")
        return extracted
    
    async def build_base_query(self, user_id: Optional[int] = None):
        """Build the base query with site information and statistics"""
        
        # Start with fields common to both map and list views
        base_fields = [
            KitsaSite.id,
            KitsaSite.kitsa_id,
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
            SiteStatistics.recruitment_status,
            SiteStatistics.recruiting_trials_count,
            SiteStatistics.unique_sponsors_count,
            SiteStatistics.unique_conditions_count,
            SiteStatistics.total_trials_count,
        ]
        
        # Base query joining with site location and statistics
        base_query = (
            select(*base_fields)
            .join(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
            # Left join with SiteStatistics to ensure we get all sites even if they don't have statistics
            .outerjoin(SiteStatistics, KitsaSite.id == SiteStatistics.site_id)
        )
        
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
            extracted = await self.extract_nlq_entities(nlq)
            
            # Add extracted conditions and sponsors to the filters
            if "conditions" in extracted:
                if "conditions" not in processed:
                    processed["conditions"] = []
                processed["conditions"].extend(extracted.get("conditions", []))
                
            if "sponsors" in extracted:
                if "sponsors" not in processed:
                    processed["sponsors"] = []
                processed["sponsors"].extend(extracted.get("sponsors", []))
        
        return processed
        
    async def apply_filters(self, query, processed_filters: Optional[Dict[str, Any]] = None):
        """Apply filters to query including location, conditions, sponsors, and NLQ"""
        if not processed_filters:
            return query
        
        # Apply location filters - make them case insensitive
        if state := processed_filters.get("state"):
            query = query.filter(func.lower(KitsaSiteNameLocation.state) == state.lower())
        
        if city := processed_filters.get("city"):
            query = query.filter(func.lower(KitsaSiteNameLocation.city) == city.lower())
            
        if zip_code := processed_filters.get("zip"):
            query = query.filter(func.lower(KitsaSiteNameLocation.zip) == zip_code.lower())

        if country := processed_filters.get("country"):
            query = query.filter(func.lower(KitsaSiteNameLocation.country) == country.lower())
        
        # Apply condition filters using ilike on SiteConditions table
        if conditions := processed_filters.get("conditions"):
            condition_subqueries = []
            for condition in conditions:
                # Create a subquery for each condition
                condition_query = (
                    select(SiteConditions.site_id)
                    .where(
                        or_(
                            SiteConditions.condition_name.ilike(f"%{condition}%"),
                            SiteConditions.normalized_name.ilike(f"%{condition}%")
                        )
                    )
                    .group_by(SiteConditions.site_id)
                )
                condition_subqueries.append(condition_query.scalar_subquery())
            
            # Apply each condition subquery filter
            for subquery in condition_subqueries:
                query = query.filter(KitsaSite.id.in_(subquery))
        
        # Apply sponsor filters using ilike on SiteSponsors table
        if sponsors := processed_filters.get("sponsors"):
            sponsor_subqueries = []
            for sponsor in sponsors:
                # Create a subquery for each sponsor
                sponsor_query = (
                    select(SiteSponsors.site_id)
                    .where(
                        or_(
                            SiteSponsors.sponsor_name.ilike(f"%{sponsor}%"),
                            SiteSponsors.normalized_name.ilike(f"%{sponsor}%")
                        )
                    )
                    .group_by(SiteSponsors.site_id)
                )
                sponsor_subqueries.append(sponsor_query.scalar_subquery())
            
            # Apply each sponsor subquery filter
            for subquery in sponsor_subqueries:
                query = query.filter(KitsaSite.id.in_(subquery))
                
        # Additional filters can be added here
        # For example, filtering by recruitment status
        if recruitment_status := processed_filters.get("recruitment_status"):
            query = query.filter(SiteStatistics.recruitment_status == recruitment_status)
        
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
        """Get total count of sites matching filters for pagination"""
        # Start with a base query for the sites we want to count
        base_query = (
            select(func.count(func.distinct(KitsaSite.id)))
            .join(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
            .outerjoin(SiteStatistics, KitsaSite.id == SiteStatistics.site_id)
        )
        
        # Apply bounding box filter if provided
        if bounds:
            min_lon, min_lat, max_lon, max_lat = bounds
            base_query = await self.apply_bounding_box_filter(base_query, min_lat, min_lon, max_lat, max_lon)
        
        # Apply filters to base query
        base_query = await self.apply_filters(base_query, processed_filters)
        
        # Execute the count query directly
        result = await self.db.execute(base_query)
        return result.scalar_one()