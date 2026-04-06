#!/usr/bin/env python3
"""
Handler for retrieving question definitions to populate the user edit form.
Returns all questions organized by groups with their configuration and allowed values.
"""

import logging
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user_data import (
    UserDataQuestionRegistry,
    UserDataQuestionGroups
)

logger = logging.getLogger(__name__)


class QuestionDefinitionsRequest(BaseModel):
    """Request model for retrieving question definitions"""
    include_inactive: bool = Field(False, description="Include inactive questions")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "include_inactive": False,
            }
        }
    }


class QuestionDefinition(BaseModel):
    """Model for a single question definition"""
    question_id: str
    label: str
    category: str
    subcategory: Optional[str]
    form_field_type: Optional[str]
    answer_data_type: Optional[str]
    is_required: bool
    allow_multiple: Optional[bool]
    default_value: Any
    allowed_values: Optional[Dict[str, Any]]
    is_active: bool


class GroupDefinition(BaseModel):
    """Model for a question group with its questions"""
    group_name: str
    group_label: str
    is_public: bool
    is_active: bool
    questions: List[QuestionDefinition]



async def handler(request: QuestionDefinitionsRequest, db: DBSession):
    """
    Get question definitions for populating the organization edit form.
    Returns all questions organized by groups with their configuration.
    """
    try:
        # Build base query
        query = (
            select(UserDataQuestionGroups)
            .options(
                selectinload(UserDataQuestionGroups.questions)
            )
        )
        
        # Apply filters
        filters = []
        if not request.include_inactive:
            filters.append(UserDataQuestionGroups.is_active == True)
        
        if filters:
            query = query.where(and_(*filters))
        
        # Order by group order
        query = query.order_by(UserDataQuestionGroups.order)
        
        # Execute query
        result = await db.execute(query)
        groups = result.scalars().all()
        
        # Process groups and questions
        group_definitions = []
        
        for group in groups:
            # Filter questions
            questions = [q for q in group.questions if request.include_inactive or q.is_active]
            
            # Skip group if no questions after filtering
            if not questions:
                continue
            
            # Build question definitions
            question_defs = []
            
            for question in sorted(questions, key=lambda q: q.order):
                # Create question definition
                question_def = QuestionDefinition(
                    question_id=question.id,
                    label=question.label,
                    category=question.category,
                    subcategory=question.subcategory,
                    form_field_type=question.form_field_type.value if question.form_field_type else None,
                    answer_data_type=question.answer_data_type.value if question.answer_data_type else None,
                    is_required=question.is_required,
                    allow_multiple=question.allow_multiple,
                    default_value=question.default_value if question.default_value else None,
                    allowed_values=question.allowed_values if question.allowed_values else None,
                    is_active=question.is_active
                )
                
                question_defs.append(question_def)
            
            # Create group definition
            group_def = GroupDefinition(
                group_name=group.name,
                group_label=group.label,
                is_public=group.is_public,
                is_active=group.is_active,
                questions=question_defs
            )
            
            group_definitions.append(group_def)
        
        # Return response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Question definitions retrieved successfully",
            data={
                "groups": [g.model_dump() for g in group_definitions]
            }
        )        
    except Exception as e:
        logger.error(f"Error retrieving question definitions: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving question definitions: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test different request configurations
    
    # 1. Get all question definitions
    request_all = QuestionDefinitionsRequest()
    
    result = test_handler(handler, request_all, stage='dev', db='m')
    print(result)
