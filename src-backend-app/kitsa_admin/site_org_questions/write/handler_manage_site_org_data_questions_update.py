import logging
from typing import Optional, Dict, Any, Literal
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site_data import SiteDataQuestionGroups, SiteDataQuestionRegistry
from common.sqlalchemy_models.user.org_data import OrgDataQuestionGroups, OrgDataQuestionRegistry
from common.sqlalchemy_models.sites.enums import QuestionFormFieldType, QuestionDataType

# Set up logging
logger = logging.getLogger(__name__)

# ===============================
# UPDATE FORMS
# ===============================

class UpdateQuestionGroupForm(BaseModel):
    """Form for updating a question group"""
    
    type: Literal['site', 'org'] = Field(..., description="Type of data: 'site' or 'org'")
    question_group_id: Optional[int] = Field(None, description="Question group ID to update (set by API)")
    name: Optional[str] = Field(None, min_length=1, max_length=100, description="Unique name for the question group")
    label: Optional[str] = Field(None, min_length=1, max_length=512, description="Display label for the question group")
    order: Optional[int] = Field(None, ge=0, description="Order in which this group appears")
    is_active: Optional[bool] = Field(None, description="Whether this group is active")
    is_public: Optional[bool] = Field(None, description="Whether this group is public")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "type": "site",
                "question_group_id": 1,
                "name": "capabilities_experience_updated",
                "label": "Capabilities and Experience (Updated)",
                "order": 2,
                "is_active": True,
                "is_public": False
            }
        }
    }

class UpdateQuestionForm(BaseModel):
    """Form for updating a question"""
    
    type: Literal['site', 'org'] = Field(..., description="Type of data: 'site' or 'org'")
    question_id: Optional[str] = Field(None, description="Question ID to update (set by API)")
    question_group_id: Optional[int] = Field(None, description="ID of the question group this question belongs to")
    label: Optional[str] = Field(None, min_length=1, max_length=200, description="Display label for the question")
    order: Optional[int] = Field(None, ge=0, description="Order within the group")
    category: Optional[str] = Field(None, min_length=1, max_length=100, description="Question category")
    subcategory: Optional[str] = Field(None, max_length=100, description="Question subcategory")
    form_field_type: Optional[QuestionFormFieldType] = Field(None, description="Form field type")
    answer_data_type: Optional[QuestionDataType] = Field(None, description="Answer data type")
    is_required: Optional[bool] = Field(None, description="Whether this question is required")
    default_value: Optional[Dict[str, Any]] = Field(None, description="Default value for the question")
    allow_multiple: Optional[bool] = Field(None, description="Whether multiple answers are allowed")
    allowed_values: Optional[Dict[str, Any]] = Field(None, description="Allowed values for the question")
    is_active: Optional[bool] = Field(None, description="Whether this question is active")

    model_config = {
        "from_attributes": True,
        "use_enum_values": True,
        "json_schema_extra": {
            "example": {
                "type": "site",
                "question_id": "facility_type",
                "question_group_id": 1,
                "label": "Type of facility (Updated)",
                "order": 2,
                "category": "Infrastructure",
                "subcategory": "Facility Type",
                "form_field_type": "select",
                "answer_data_type": "string",
                "is_required": False,
                "default_value": {},
                "allow_multiple": False,
                "allowed_values": {"options": ["Hospital", "Clinic", "Research Center", "University"]},
                "is_active": True
            }
        }
    }

# ===============================
# RESPONSE MODELS
# ===============================

class UpdatedQuestionGroupResponse(BaseModel):
    """Response model for updated question group"""
    
    id: int = Field(..., description="Question group ID")
    name: str = Field(..., description="Question group name")
    label: str = Field(..., description="Question group label")
    order: int = Field(..., description="Question group order")
    is_active: bool = Field(..., description="Whether the group is active")
    is_public: bool = Field(..., description="Whether the group is public")

    model_config = {"from_attributes": True}

class UpdatedQuestionResponse(BaseModel):
    """Response model for updated question"""
    
    id: str = Field(..., description="Question ID (name)")
    question_group_id: int = Field(..., description="Question group ID")
    label: str = Field(..., description="Question label")
    order: int = Field(..., description="Question order")
    category: str = Field(..., description="Question category")
    subcategory: Optional[str] = Field(None, description="Question subcategory")
    form_field_type: Optional[str] = Field(None, description="Form field type")
    answer_data_type: Optional[str] = Field(None, description="Answer data type")
    is_required: bool = Field(..., description="Whether the question is required")
    default_value: Dict[str, Any] = Field(..., description="Default value")
    allow_multiple: bool = Field(..., description="Whether multiple answers are allowed")
    allowed_values: Dict[str, Any] = Field(..., description="Allowed values")
    is_active: bool = Field(..., description="Whether the question is active")

    model_config = {"from_attributes": True}

# ===============================
# HANDLERS
# ===============================

async def update_question_group_handler(form: UpdateQuestionGroupForm, db: DBSession) -> StandardResponse:
    """Update a question group"""
    try:
        # Determine which model to use based on type
        if form.type == 'site':
            GroupModel = SiteDataQuestionGroups
        elif form.type == 'org':
            GroupModel = OrgDataQuestionGroups
        else:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Invalid type '{form.type}'. Must be 'site' or 'org'",
                data=None
            )
        
        # Check if question group exists
        group_query = select(GroupModel).where(
            GroupModel.id == form.question_group_id
        )
        group_result = await db.execute(group_query)
        group = group_result.scalar_one_or_none()
        
        if not group:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Question group with ID {form.question_group_id} not found for type '{form.type}'",
                data=None
            )
        
        # Check if name is being updated and if it conflicts with existing names
        if form.name and form.name != group.name:
            existing_name_query = select(GroupModel).where(
                GroupModel.name == form.name,
                GroupModel.id != form.question_group_id
            )
            existing_name_result = await db.execute(existing_name_query)
            existing_name = existing_name_result.scalar_one_or_none()
            
            if existing_name:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Question group with name '{form.name}' already exists for type '{form.type}'",
                    data=None
                )
        
        # Prepare update data
        update_data = {}
        if form.name is not None:
            update_data['name'] = form.name
        if form.label is not None:
            update_data['label'] = form.label
        if form.order is not None:
            update_data['order'] = form.order
        if form.is_active is not None:
            update_data['is_active'] = form.is_active
        if form.is_public is not None:
            update_data['is_public'] = form.is_public
        
        if not update_data:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="No update data provided",
                data=None
            )
        
        # Update the question group
        update_stmt = update(GroupModel).where(
            GroupModel.id == form.question_group_id
        ).values(**update_data)
        
        await db.execute(update_stmt)
        await db.commit()
        
        # Fetch updated group
        updated_group_result = await db.execute(group_query)
        updated_group = updated_group_result.scalar_one()
        
        response = UpdatedQuestionGroupResponse(
            id=updated_group.id,
            name=updated_group.name,
            label=updated_group.label,
            order=updated_group.order,
            is_active=updated_group.is_active,
            is_public=updated_group.is_public
        )
        
        logger.info(f"{form.type.capitalize()} question group updated successfully: ID {updated_group.id}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"{form.type.capitalize()} question group updated successfully",
            data=response.model_dump()
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating question group: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while updating question group",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error updating question group: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred while updating question group",
            data=None
        )

async def update_question_handler(form: UpdateQuestionForm, db: DBSession) -> StandardResponse:
    """Update a question"""
    try:
        # Determine which models to use based on type
        if form.type == 'site':
            GroupModel = SiteDataQuestionGroups
            QuestionModel = SiteDataQuestionRegistry
        elif form.type == 'org':
            GroupModel = OrgDataQuestionGroups
            QuestionModel = OrgDataQuestionRegistry
        else:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Invalid type '{form.type}'. Must be 'site' or 'org'",
                data=None
            )
        
        # Check if question exists
        question_query = select(QuestionModel).where(
            QuestionModel.id == form.question_id
        )
        question_result = await db.execute(question_query)
        question = question_result.scalar_one_or_none()
        
        if not question:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Question with ID {form.question_id} not found for type '{form.type}'",
                data=None
            )
        
        # Check if question group exists (if being updated)
        if form.question_group_id and form.question_group_id != question.question_group_id:
            group_query = select(GroupModel).where(
                GroupModel.id == form.question_group_id
            )
            group_result = await db.execute(group_query)
            group = group_result.scalar_one_or_none()
            
            if not group:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Question group with ID {form.question_group_id} not found for type '{form.type}'",
                    data=None
                )
        
        # Prepare update data (note: id cannot be updated as it's the primary key)
        update_data = {}
        if form.question_group_id is not None:
            update_data['question_group_id'] = form.question_group_id
        if form.label is not None:
            update_data['label'] = form.label
        if form.order is not None:
            update_data['order'] = form.order
        if form.category is not None:
            update_data['category'] = form.category
        if form.subcategory is not None:
            update_data['subcategory'] = form.subcategory
        if form.form_field_type is not None:
            update_data['form_field_type'] = form.form_field_type
        if form.answer_data_type is not None:
            update_data['answer_data_type'] = form.answer_data_type
        if form.is_required is not None:
            update_data['is_required'] = form.is_required
        if form.default_value is not None:
            update_data['default_value'] = form.default_value
        if form.allow_multiple is not None:
            update_data['allow_multiple'] = form.allow_multiple
        if form.allowed_values is not None:
            update_data['allowed_values'] = form.allowed_values
        if form.is_active is not None:
            update_data['is_active'] = form.is_active
        
        if not update_data:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="No update data provided",
                data=None
            )
        
        # Update the question
        update_stmt = update(QuestionModel).where(
            QuestionModel.id == form.question_id
        ).values(**update_data)
        
        await db.execute(update_stmt)
        await db.commit()
        
        # Fetch updated question
        updated_question_result = await db.execute(question_query)
        updated_question = updated_question_result.scalar_one()
        
        response = UpdatedQuestionResponse(
            id=updated_question.id,
            question_group_id=updated_question.question_group_id,
            label=updated_question.label,
            order=updated_question.order,
            category=updated_question.category,
            subcategory=updated_question.subcategory,
            form_field_type=updated_question.form_field_type,
            answer_data_type=updated_question.answer_data_type,
            is_required=updated_question.is_required,
            default_value=updated_question.default_value,
            allow_multiple=updated_question.allow_multiple,
            allowed_values=updated_question.allowed_values,
            is_active=updated_question.is_active
        )
        
        logger.info(f"{form.type.capitalize()} question updated successfully: ID {updated_question.id}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"{form.type.capitalize()} question updated successfully",
            data=response.model_dump()
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating question: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while updating question",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error updating question: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred while updating question",
            data=None
        )

# Test handlers
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test question group update
    group_form = UpdateQuestionGroupForm(
        type="site",
        question_group_id=1,
        label="Updated Test Group Label",
        order=5,
        is_active=False
    )
    
    # print("Testing question group update...")
    # result = test_handler(update_question_group_handler, group_form, stage='dev')
    # print(result)
    
    # Test question update
    question_form = UpdateQuestionForm(
        type="site",
        question_id="facility_type",
        label="Updated Test Question Label",
        order=3,
        is_required=True,
        allowed_values={"options": ["Option A", "Option B", "Option C"]}
    )
    
    print("\nTesting question update...")
    result = test_handler(update_question_handler, question_form, stage='dev')
    print(result)