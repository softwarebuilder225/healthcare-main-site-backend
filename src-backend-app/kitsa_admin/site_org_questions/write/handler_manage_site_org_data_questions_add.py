import logging
from typing import Optional, Dict, Any, Literal
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site_data import SiteDataQuestionGroups, SiteDataQuestionRegistry
from common.sqlalchemy_models.user.org_data import OrgDataQuestionGroups, OrgDataQuestionRegistry
from common.sqlalchemy_models.sites.enums import QuestionFormFieldType, QuestionDataType

# Set up logging
logger = logging.getLogger(__name__)

# ===============================
# QUESTION GROUP FORMS
# ===============================

class AddQuestionGroupForm(BaseModel):
    """Form for creating a new question group"""
    
    type: Literal['site', 'org'] = Field(..., description="Type of data: 'site' or 'org'")
    name: str = Field(..., min_length=1, max_length=100, description="Unique name for the question group")
    label: str = Field(..., min_length=1, max_length=512, description="Display label for the question group")
    order: int = Field(0, ge=0, description="Order in which this group appears")
    is_active: bool = Field(True, description="Whether this group is active")
    is_public: bool = Field(False, description="Whether this group is public")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "type": "site",
                "name": "capabilities_experience",
                "label": "Capabilities and Experience",
                "order": 1,
                "is_active": True,
                "is_public": False
            }
        }
    }

class QuestionGroupResponse(BaseModel):
    """Response model for a question group"""
    
    id: int = Field(..., description="Question group ID")
    name: str = Field(..., description="Question group name")
    label: str = Field(..., description="Question group label")
    order: int = Field(..., description="Question group order")
    is_active: bool = Field(..., description="Whether the group is active")
    is_public: bool = Field(..., description="Whether the group is public")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": 1,
                "name": "capabilities_experience",
                "label": "Capabilities and Experience",
                "order": 1,
                "is_active": True,
                "is_public": False
            }
        }
    }

# ===============================
# QUESTION FORMS
# ===============================

class AddQuestionForm(BaseModel):
    """Form for creating a new question"""
    
    type: Literal['site', 'org'] = Field(..., description="Type of data: 'site' or 'org'")
    question_group_id: int = Field(..., description="ID of the question group this question belongs to")
    id: str = Field(..., min_length=1, max_length=100, description="Unique ID (name) for the question")
    label: str = Field(..., min_length=1, max_length=200, description="Display label for the question")
    order: int = Field(0, ge=0, description="Order within the group")
    category: str = Field(..., min_length=1, max_length=100, description="Question category")
    subcategory: Optional[str] = Field(None, max_length=100, description="Question subcategory")
    form_field_type: QuestionFormFieldType = Field(..., description="Form field type")
    answer_data_type: QuestionDataType = Field(..., description="Answer data type")
    is_required: bool = Field(False, description="Whether this question is required")
    default_value: Dict[str, Any] = Field(default_factory=dict, description="Default value for the question")
    allow_multiple: bool = Field(False, description="Whether multiple answers are allowed")
    allowed_values: Dict[str, Any] = Field(default_factory=dict, description="Allowed values for the question")
    is_active: bool = Field(True, description="Whether this question is active")

    model_config = {
        "from_attributes": True,
        "use_enum_values": True,
        "json_schema_extra": {
            "example": {
                "type": "site",
                "question_group_id": 1,
                "id": "facility_type",
                "label": "Type of facility",
                "order": 1,
                "category": "Infrastructure",
                "subcategory": "Facility Type",
                "form_field_type": "select",
                "answer_data_type": "string",
                "is_required": True,
                "default_value": {},
                "allow_multiple": False,
                "allowed_values": {"options": ["Hospital", "Clinic", "Research Center"]},
                "is_active": True
            }
        }
    }

class QuestionResponse(BaseModel):
    """Response model for a question"""
    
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

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": "facility_type",
                "question_group_id": 1,
                "label": "Type of facility",
                "order": 1,
                "category": "Infrastructure",
                "subcategory": "Facility Type",
                "form_field_type": "select",
                "answer_data_type": "string",
                "is_required": True,
                "default_value": {},
                "allow_multiple": False,
                "allowed_values": {"options": ["Hospital", "Clinic", "Research Center"]},
                "is_active": True
            }
        }
    }

# ===============================
# HANDLERS
# ===============================

async def add_question_group_handler(form: AddQuestionGroupForm, db: DBSession) -> StandardResponse:
    """Add a new question group"""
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
        
        # Check if question group with same name already exists
        existing_group_query = select(GroupModel).where(
            GroupModel.name == form.name
        )
        existing_group_result = await db.execute(existing_group_query)
        existing_group = existing_group_result.scalar_one_or_none()
        
        if existing_group:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Question group with name '{form.name}' already exists for type '{form.type}'",
                data=None
            )
        
        # Create new question group
        new_group = GroupModel(
            name=form.name,
            label=form.label,
            order=form.order,
            is_active=form.is_active,
            is_public=form.is_public
        )
        
        db.add(new_group)
        await db.commit()
        
        response = QuestionGroupResponse(
            id=new_group.id,
            name=new_group.name,
            label=new_group.label,
            order=new_group.order,
            is_active=new_group.is_active,
            is_public=new_group.is_public
        )
        
        logger.info(f"{form.type.capitalize()} question group created successfully: ID {new_group.id}, name '{new_group.name}'")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"{form.type.capitalize()} question group created successfully",
            data=response.model_dump()
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error creating question group: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while creating question group",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error creating question group: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred while creating question group",
            data=None
        )

async def add_question_handler(form: AddQuestionForm, db: DBSession) -> StandardResponse:
    """Add a new question"""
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
        
        # Check if question with same id already exists
        existing_question_query = select(QuestionModel).where(
            QuestionModel.id == form.id
        )
        existing_question_result = await db.execute(existing_question_query)
        existing_question = existing_question_result.scalar_one_or_none()
        
        if existing_question:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Question with id '{form.id}' already exists for type '{form.type}'",
                data=None
            )
        
        # Create new question
        new_question = QuestionModel(
            question_group_id=form.question_group_id,
            id=form.id,
            label=form.label,
            order=form.order,
            category=form.category,
            subcategory=form.subcategory,
            form_field_type=form.form_field_type,
            answer_data_type=form.answer_data_type,
            is_required=form.is_required,
            default_value=form.default_value,
            allow_multiple=form.allow_multiple,
            allowed_values=form.allowed_values,
            is_active=form.is_active
        )
        
        db.add(new_question)
        await db.commit()
        
        response = QuestionResponse(
            id=new_question.id,
            question_group_id=new_question.question_group_id,
            label=new_question.label,
            order=new_question.order,
            category=new_question.category,
            subcategory=new_question.subcategory,
            form_field_type=new_question.form_field_type,
            answer_data_type=new_question.answer_data_type,
            is_required=new_question.is_required,
            default_value=new_question.default_value,
            allow_multiple=new_question.allow_multiple,
            allowed_values=new_question.allowed_values,
            is_active=new_question.is_active
        )
        
        logger.info(f"{form.type.capitalize()} question created successfully: ID {new_question.id}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"{form.type.capitalize()} question created successfully",
            data=response.model_dump()
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error creating question: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while creating question",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error creating question: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred while creating question",
            data=None
        )

# Test handlers
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test question group creation
    group_form = AddQuestionGroupForm(
        type="site",
        name="test_group",
        label="Test Group",
        order=1,
        is_active=True,
        is_public=False
    )
    
    # print("Testing question group creation...")
    # result = test_handler(add_question_group_handler, group_form, stage='dev')
    # print(result)
    
    # Test question creation
    question_form = AddQuestionForm(
        type="site",
        question_group_id=1,
        id="test_question4",
        label="Test Question",
        order=1,
        category="Test Category",
        subcategory="Test Subcategory",
        form_field_type=QuestionFormFieldType.TEXT,
        answer_data_type=QuestionDataType.STRING,
        is_required=False,
        default_value={},
        allow_multiple=False,
        allowed_values={},
        is_active=True
    )
    
    print("\nTesting question creation...")
    result = test_handler(add_question_handler, question_form, stage='dev')
    print(result)