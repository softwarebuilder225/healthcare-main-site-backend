import logging
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import select

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

# Import the necessary models
from common.sqlalchemy_models.sites.site import KitsaSite
from common.sqlalchemy_models.sites.site_data import SiteDataAnswerRegistry, SiteDataQuestionRegistry

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class SiteDataRequest(BaseModel):
    """Request model for retrieving site question/answer data"""
    profile_id: str = Field(..., description="The Profile ID of the site to retrieve data for")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "profile_id": "84009-meridian-lincoln-nebraska-707545"
            }
        }
    }


class SiteDataResponse(BaseModel):
    """Response model for site question/answer data"""
    site_id: int
    profile_id: str
    site_data: Dict[str, Any]  # Organized site data from answer registry


def get_value_and_source(answer_data: SiteDataAnswerRegistry) -> tuple[Any, str]:
    """
    Determine the final value and its source based on priority: override > ctgov > google > public > ai
    Returns a tuple of (value, source)
    """
    # Define priority order with (field_name, source_name) pairs
    priority_sources = [
        (answer_data.value_override, "override"),
        (answer_data.value_ctgov, "ctgov"),
        (answer_data.value_google, "google"),
        (answer_data.value_public, "public"),
        (answer_data.value_ai, "ai")
    ]
    
    # Return the first non-empty value and its source
    for value, source in priority_sources:
        if value is not None and value != "":
            return value, source
    
    return None, "none"


async def handler(request: SiteDataRequest, db: DBSession):
    """Get site question/answer data from SiteDataAnswerRegistry."""
    try:
        # Get all site data from SiteDataAnswerRegistry by joining with KitsaSite
        site_data_query = (
            select(SiteDataAnswerRegistry, SiteDataQuestionRegistry, KitsaSite)
            .join(SiteDataQuestionRegistry, SiteDataAnswerRegistry.question_id == SiteDataQuestionRegistry.id)
            .join(KitsaSite, SiteDataAnswerRegistry.site_id == KitsaSite.id)
            .where(KitsaSite.profile_id == request.profile_id)
            .where(SiteDataAnswerRegistry.is_active == True)
            .where(SiteDataQuestionRegistry.is_active == True)
        )
        site_data_result = await db.execute(site_data_query)
        site_data_rows = site_data_result.all()
        
        # If no data found, return empty result
        if not site_data_rows:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No site data found",
                data=None
            )
        
        # Organize site data by categories and questions
        site_data = {}
        site = None
        
        for answer_data, question, kitsa_site in site_data_rows:
            # Get site info from first iteration
            if site is None:
                site = kitsa_site
            category = question.category
            subcategory = question.subcategory
            question_name = question.name
            question_label = question.label
            
            if category not in site_data:
                site_data[category] = {}
            if subcategory not in site_data[category]:
                site_data[category][subcategory] = {}
            
            final_value, value_source = get_value_and_source(answer_data)
            if final_value is not None:  # Only include if value is not None
                site_data[category][subcategory][question_name] = {
                    "label": question_label,
                    "value": final_value,
                    "data_type": question.answer_data_type.value if question.answer_data_type else None,
                    "source": value_source
                }
        
        # Create response
        response = SiteDataResponse(
            site_id=site.id,
            profile_id=site.profile_id,
            site_data=site_data
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site data retrieved successfully",
            data=response.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error retrieving site data: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving site data: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = SiteDataRequest(
        profile_id="910-medical-minneapoli-minnesota-92674d"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)