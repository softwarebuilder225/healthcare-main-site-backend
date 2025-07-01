import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, and_
import asyncio

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.modules.trial_finder import TrialFinderDashboard
from common.sqlalchemy_models.ctgov_clone import Sponsors, Conditions, Facilities

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class TrialFinderStatisticsForm(BaseModel):
    """Request model for retrieving trial finder statistics"""
    user_id         : Optional[int] = Field(None, description="User ID for personalized results")
    all_keywords    : Optional[str] = Field(None, description="Keywords to search across multiple fields")
    gender          : List[str] = Field(default_factory=list, description="List of genders to filter by")
    age_range       : Dict[str, bool] = Field(default_factory=dict, description="Age range filters")

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 123,
                "all_keywords": "breast cancer",
                "gender": ["male", "female"],
                "age_range": {
                    "adult": True,
                    "child": False,
                    "older_adult": True
                }
            }
        }
    }


class TrialStatisticsResponse(BaseModel):
    """Response model for trial statistics"""
    total_trials: int
    total_sponsors: int
    total_conditions: int
    total_facilities: int


def build_trial_finder_filters(gender: List[str], age_range: Dict[str, bool], all_keywords: Optional[str]):
    """Build filters for TrialFinderDashboard - shared logic"""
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
    
    # Keywords Filtering
    if all_keywords:
        conditions_filter = func.array_to_string(TrialFinderDashboard.conditions, ',').ilike(f'%{all_keywords}%')
        interventions_filter = func.array_to_string(TrialFinderDashboard.interventions, ',').ilike(f'%{all_keywords}%')
        keywords_filter = func.array_to_string(TrialFinderDashboard.keywords, ',').ilike(f'%{all_keywords}%')
        nct_id_filter = TrialFinderDashboard.nct_id == all_keywords
        
        filters.append(or_(
            conditions_filter,
            interventions_filter,
            keywords_filter,
            nct_id_filter
        ))
    
    return filters


async def handler(form: TrialFinderStatisticsForm, db: DBSession):
    try:
        # Build filters using shared logic
        filters = build_trial_finder_filters(form.gender, form.age_range, form.all_keywords)
        
        # Build base filter condition
        base_filter = and_(*filters) if filters else True
        
        # Get total trials count (sequential - needed first)
        total_trials_query = select(func.count(TrialFinderDashboard.nct_id)).where(base_filter)
        total_trials_result = await db.execute(total_trials_query)
        total_trials = total_trials_result.scalar() or 0
        
        # Get NCT IDs for related table queries (sequential - needed for next queries)
        nct_ids_query = select(TrialFinderDashboard.nct_id).where(base_filter)
        nct_ids_result = await db.execute(nct_ids_query)
        matching_nct_ids = [row[0] for row in nct_ids_result.all()]
        
        if not matching_nct_ids:
            # No trials match the filters, return zeros
            statistics_data = TrialStatisticsResponse(
                total_trials=0,
                total_sponsors=0,
                total_conditions=0,
                total_facilities=0
            )
        else:
            # Execute the 3 related table queries in parallel - these are independent!
            sponsors_query = select(func.count(func.distinct(Sponsors.name))).where(Sponsors.nct_id.in_(matching_nct_ids))
            conditions_query = select(func.count(func.distinct(Conditions.name))).where(Conditions.nct_id.in_(matching_nct_ids))
            facilities_query = select(func.count(func.distinct(Facilities.id))).where(Facilities.nct_id.in_(matching_nct_ids))
            
            # Run these 3 queries in parallel since they're independent
            sponsors_result, conditions_result, facilities_result = await asyncio.gather(
                db.execute(sponsors_query),
                db.execute(conditions_query),
                db.execute(facilities_query)
            )
            
            total_sponsors = sponsors_result.scalar() or 0
            total_conditions = conditions_result.scalar() or 0
            total_facilities = facilities_result.scalar() or 0
            
            # Create response data
            statistics_data = TrialStatisticsResponse(
                total_trials=total_trials,
                total_sponsors=total_sponsors,
                total_conditions=total_conditions,
                total_facilities=total_facilities
            )
        
        # Return response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Trial statistics retrieved successfully",
            data=statistics_data.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error retrieving trial statistics: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving trial statistics: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = TrialFinderStatisticsForm(
        user_id=None,
        all_keywords="breast",
        gender=["male", "female", "all"],
        age_range={"adult": True, "child": True, "older_adult": True}
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)