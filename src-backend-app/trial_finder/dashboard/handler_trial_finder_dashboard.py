import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.modules.trial_finder import TrialFinderDashboard

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class TrialFinderDashboardForm(BaseModel):
    """Request model for retrieving trial finder dashboard data"""
    user_id         : Optional[int] = Field(None, description="User ID for personalized results")
    all_keywords    : Optional[str] = Field(None, description="Keywords to search across multiple fields")
    gender          : List[str] = Field(default_factory=list, description="List of genders to filter by")
    age_range       : Dict[str, bool] = Field(default_factory=dict, description="Age range filters")
    page            : int = Field(0, ge=0, description="Page number (0-indexed)")
    limit           : int = Field(10, ge=1, le=100, description="Number of results per page")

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
                },
                "page": 0,
                "limit": 10
            }
        }
    }


class TrialDashboardResponse(BaseModel):
    """Response model for a single trial in dashboard"""
    nct_id: str
    brief_title: str
    lead_sponsor: str
    conditions: List[str]
    facility_dashboard: List[str]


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


async def handler(form: TrialFinderDashboardForm, db: DBSession):
    try:
        # Build filters using shared logic
        filters = build_trial_finder_filters(form.gender, form.age_range, form.all_keywords)
        
        # Define the columns we want to select
        selected_columns = [
            TrialFinderDashboard.nct_id,
            TrialFinderDashboard.brief_title,
            TrialFinderDashboard.lead_sponsor,
            TrialFinderDashboard.conditions,
            TrialFinderDashboard.facility_dashboard
        ]
        
        # Build the main query
        query = select(*selected_columns)
        if filters:
            query = query.where(and_(*filters))
        
        # Get total count using the same filters
        count_query = select(func.count(TrialFinderDashboard.nct_id))
        if filters:
            count_query = count_query.where(and_(*filters))
        
        total_count_result = await db.execute(count_query)
        total_count = total_count_result.scalar() or 0
        
        # Apply pagination and execute query
        paginated_query = query.limit(form.limit).offset(form.page * form.limit)
        result = await db.execute(paginated_query)
        trials = result.fetchall()
        
        # Transform results
        data = []
        for trial in trials:
            trial_data = {
                "nct_id": trial.nct_id,
                "brief_title": trial.brief_title,
                "lead_sponsor": trial.lead_sponsor,
                "conditions": trial.conditions,
                "facility_dashboard": trial.facility_dashboard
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
            message="Trial dashboard data retrieved successfully",
            data={
                "trials": data,
                "total": total_count,
                "pagination": pagination
            }
        )
        
    except Exception as e:
        logger.error(f"Error retrieving trial dashboard: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving trial dashboard: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = TrialFinderDashboardForm(
        user_id=None,
        all_keywords="cancer",
        gender=["male", "female"],
        age_range={"adult": True, "child": False, "older_adult": True},
        page=0,
        limit=10
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)