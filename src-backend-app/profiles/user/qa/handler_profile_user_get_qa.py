#!/usr/bin/env python3
"""
Handler for retrieving user Q&A data formatted for frontend display.
Returns data organized by groups and categories with proper value resolution.
"""

import logging
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from sqlalchemy import select, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User
from common.sqlalchemy_models.user.profile import UserProfile
from common.sqlalchemy_models.user.user_data import (
    UserDataAnswerRegistry,
    UserDataQuestionRegistry,
    UserDataQuestionGroups
)

logger = logging.getLogger(__name__)


class UserDataDisplayRequest(BaseModel):
    """Request model for retrieving user data for display"""
    user_id:    Optional[int]   = Field(None, description="User ID - Added by system")
    profile_id: Optional[str]   = Field(None, description="User profile ID (URL slug) - Added by system")

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "profile_id": "example-profile-id",
            }
        }
    }


def get_final_value_and_source(answer: UserDataAnswerRegistry) -> Any:
    """
    Determine the final value based on priority.
    Priority: override > public > google > ai
    """
    priority_sources = [
        answer.value_override,
        answer.value_public,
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


def convert_values_to_labels(value: Any, question: UserDataQuestionRegistry) -> Any:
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


async def handler(request: UserDataDisplayRequest, db: DBSession):
    """
    Get user Q&A data organized by groups.
    Returns a dictionary of group_name: {question_name: value} pairs.
    """
    try:
        user = None

        # Case 1: user_id provided directly (owner accessing their own data)
        if request.user_id and not request.profile_id:
            user_result = await db.execute(select(User).where(User.id == request.user_id))
            user = user_result.scalars().first()

            if not user:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="User not found",
                    data=None
                )

        # Case 2 & 3: profile_id provided — resolve user from User.profile_id
        elif request.profile_id:
            user_result = await db.execute(select(User).where(User.profile_id == request.profile_id))
            user = user_result.scalars().first()

            if not user:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="User not found",
                    data=None
                )

            # Case 3: not the owner — check visibility via UserProfile
            if user.id != request.user_id:
                profile_result = await db.execute(
                    select(UserProfile).where(UserProfile.user_id == user.id)
                )
                profile = profile_result.scalars().first()

                if not profile or not profile.is_profile_visible:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message="User profile is not visible",
                        data=None
                    )

        else:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Either user_id or profile_id must be provided",
                data=None
            )

        # 4. Get all active questions with their groups and answers for this user
        query = (
            select(
                UserDataQuestionGroups,
                UserDataQuestionRegistry,
                UserDataAnswerRegistry
            )
            .join(
                UserDataQuestionRegistry,
                UserDataQuestionGroups.id == UserDataQuestionRegistry.question_group_id
            )
            .outerjoin(
                UserDataAnswerRegistry,
                and_(
                    UserDataAnswerRegistry.question_id == UserDataQuestionRegistry.id,
                    UserDataAnswerRegistry.user_id == user.id,
                    UserDataAnswerRegistry.is_active == True
                )
            )
            .where(
                and_(
                    UserDataQuestionGroups.is_active == True,
                    UserDataQuestionRegistry.is_active == True
                )
            )
            .order_by(
                UserDataQuestionGroups.order,
                UserDataQuestionRegistry.order
            )
        )

        result = await db.execute(query)
        rows = result.all()

        # 4. Build answers dictionary organized by groups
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

        # 5. Return response organized by groups
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="User Q&A data retrieved successfully",
            data={
                "groups": groups
            }
        )

    except Exception as e:
        logger.error(f"Error retrieving user Q&A data: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving user Q&A data: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test retrieval
    request = UserDataDisplayRequest(
        user_id=69
    )

    result = test_handler(handler, request, stage='dev', db='m')
    print(result)
