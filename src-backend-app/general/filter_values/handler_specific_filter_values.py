import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from fastapi import HTTPException

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

from common.sqlalchemy_models.my_trials.prescreening.smart_match import SmartMatchTrialVolunteerDetails


logger = logging.getLogger(__name__)


class SpecificFilterValuesForm(BaseModel):
    """Request model for specific filter values"""
    user_id             : Optional[int] = Field(None, description="User ID making the request")
    module              : str = Field(..., description="Module name to get filter values for")
    selected_org_ids    : Optional[List[str]] = Field(None, description="Selected organization IDs")
    active_org_id       : Optional[int] = Field(None, description="Active organization ID")
    active_org_type     : Optional[str] = Field(None, description="Active organization type")
    kitsa_admin         : bool = Field(False, description="If True, return all organizations (requires Kitsa membership)")
    text_filter         : Optional[str] = Field(None, description="Text filter for searching (minimum 3 characters)")
    trial_id            : Optional[int] = Field(None, description="Selected Trial(MyPreScreening) ID")

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id"           : 1,
                "module"            : "trial_finder_dashboard",
                "selected_org_ids"  : [],
                "active_org_id"     : 1,
                "active_org_type"   : "kitsa",
                "kitsa_admin"       : False,
                "text_filter"       : None
            }
        }
    }


async def handler(form: SpecificFilterValuesForm, db: DBSession):
    """FastAPI async handler for general filter values"""
    try:
        module = form.module
        user_id = form.user_id
        kitsa_admin = form.kitsa_admin
        text_filter = form.text_filter

        # Initialize output
        output = {}

        if module == 'my_prescreening_volunteers':
            tags_query = select(
                func.unnest(SmartMatchTrialVolunteerDetails.tags).label('tag')
            ).where(
                SmartMatchTrialVolunteerDetails.tags.isnot(None),
                SmartMatchTrialVolunteerDetails.org_id == form.active_org_id,
            ).distinct()

            if form.trial_id is not None:
                tags_query = tags_query.where(
                    SmartMatchTrialVolunteerDetails.trial_id == form.trial_id
                )

            tags_result = await db.execute(tags_query)
            tags = [row[0] for row in tags_result.all() if row[0]]

            output = {
                'tags': sorted(tags)
            }

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Filter values retrieved successfully",
            data=output
        )

    except HTTPException as he:
        # Re-raise HTTP exceptions (like validation errors)
        raise he
    except Exception as e:
        logger.error(f"Error in general filter values handler: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving filter values: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = SpecificFilterValuesForm(
        module="my_prescreening_volunteers",
        kitsa_admin=False
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
