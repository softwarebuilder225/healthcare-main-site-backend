#!/usr/bin/env python3
"""
Handler for retrieving site Q&A data formatted for frontend display.
Returns data organized by groups and categories with proper value resolution.
"""

import logging
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite
from common.sqlalchemy_models.sites.site_data import (
    SiteDataAnswerRegistry, 
    SiteDataQuestionRegistry,
    SiteDataQuestionGroups
)

logger = logging.getLogger(__name__)


class SiteDataDisplayRequest(BaseModel):
    """Request model for retrieving site data for display"""
    profile_id: Optional[str] = Field(None, description="Profile ID of the site")
    site_id: Optional[int] = Field(None, description="Site ID")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "profile_id": "84009-meridian-lincoln-nebraska-707545"
            }
        }
    }


def get_final_value_and_source(answer: SiteDataAnswerRegistry) -> Any:
    """
    Determine the final value based on priority.
    Priority: override > public > ctgov > google > ai
    """
    priority_sources = [
        answer.value_override,
        answer.value_public,
        answer.value_ctgov,
        answer.value_google,
        answer.value_ai
    ]
    
    for value in priority_sources:
        if value is not None and value != {} and value != "":
            # Extract actual value if it's wrapped in {"value": ...}
            if isinstance(value, dict) and "value" in value:
                return value["value"]
            return value
    
    return None


def convert_values_to_labels(value: Any, question: SiteDataQuestionRegistry) -> Any:
    """
    Convert values to labels for standard items when labels are available in allowed_values.
    For multiselect_with_other: converts standard values only, leaves custom values as-is.
    For regular arrays: converts all values if labels are available.
    For other types: returns value as-is.
    """
    if value is None or not question.allowed_values or "options" not in question.allowed_values:
        return value
    
    options = question.allowed_values["options"]
    if not options:
        return value
    
    # Build value-to-label mapping if options have label/value structure
    value_to_label = {}
    if isinstance(options[0], dict) and "value" in options[0] and "label" in options[0]:
        value_to_label = {opt["value"]: opt["label"] for opt in options}
    else:
        # No labels available, return as-is
        return value
    
    # Handle multiselect_with_other format (dict with standard/custom)
    if isinstance(value, dict) and ("standard" in value or "custom" in value):
        result = {}
        
        # Convert standard values to labels
        if "standard" in value and isinstance(value["standard"], list):
            result["standard"] = [value_to_label.get(v, v) for v in value["standard"]]
        
        # Keep custom values as-is
        if "custom" in value:
            result["custom"] = value["custom"]
        
        return result
    
    # Handle regular array values
    if isinstance(value, list):
        return [value_to_label.get(v, v) for v in value]
    
    # Handle single values
    if value in value_to_label:
        return value_to_label[value]
    
    return value


async def handler(request: SiteDataDisplayRequest, db: DBSession):
    """
    Get site Q&A data organized by groups.
    Returns a dictionary of group_name: {question_name: value} pairs.
    """
    try:
        # 1. Get site based on profile_id or site_id
        if request.profile_id:
            site_query = select(KitsaSite).where(KitsaSite.profile_id == request.profile_id)
        elif request.site_id:
            site_query = select(KitsaSite).where(KitsaSite.id == request.site_id)
        else:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Either profile_id or site_id must be provided",
                data=None
            )
        
        site_result = await db.execute(site_query)
        site = site_result.scalars().first()
        
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Site not found",
                data=None
            )
        
        # 2. Get all active questions with their groups and answers for this site
        query = (
            select(
                SiteDataQuestionGroups,
                SiteDataQuestionRegistry,
                SiteDataAnswerRegistry
            )
            .join(
                SiteDataQuestionRegistry,
                SiteDataQuestionGroups.id == SiteDataQuestionRegistry.question_group_id
            )
            .outerjoin(
                SiteDataAnswerRegistry,
                and_(
                    SiteDataAnswerRegistry.question_id == SiteDataQuestionRegistry.id,
                    SiteDataAnswerRegistry.site_id == site.id,
                    SiteDataAnswerRegistry.is_active == True
                )
            )
            .where(
                and_(
                    SiteDataQuestionGroups.is_active == True,
                    SiteDataQuestionRegistry.is_active == True
                )
            )
            .order_by(
                SiteDataQuestionGroups.order,
                SiteDataQuestionRegistry.order
            )
        )
        
        result = await db.execute(query)
        rows = result.all()
        
        # 3. Build answers dictionary organized by groups
        groups = {}
        
        for group, question, answer in rows:
            # Initialize group if not exists
            if group.name not in groups:
                groups[group.name] = {}
            
            # Get value from answer if exists
            if answer:
                value = get_final_value_and_source(answer)
                if value is not None:
                    # Convert values to labels for standard items
                    labeled_value = convert_values_to_labels(value, question)
                    groups[group.name][question.id] = labeled_value
        
        # 4. Return response organized by groups
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site Q&A data retrieved successfully",
            data={
                "groups": groups
            }
        )
        
    except Exception as e:
        logger.error(f"Error retrieving site Q&A data: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving site Q&A data: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test retrieval
    request = SiteDataDisplayRequest(
        profile_id="clinical-resear-philadelph-pennsylvania-f7b195"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)