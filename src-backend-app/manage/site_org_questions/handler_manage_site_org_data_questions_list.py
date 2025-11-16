import logging
from typing import List, Optional, Literal
from pydantic import BaseModel, Field
from sqlalchemy import select, func, desc, asc, and_
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.sites.site_data import SiteDataQuestionGroups, SiteDataQuestionRegistry
from common.sqlalchemy_models.user.org_data import OrgDataQuestionGroups, OrgDataQuestionRegistry

# Set up logging
logger = logging.getLogger(__name__)

# ===============================
# LIST FORMS
# ===============================

class ListQuestionGroupsForm(BaseModel):
    """Form for listing question groups"""
    
    type: Literal['site', 'org'] = Field(..., description="Type of data: 'site' or 'org'")
    name: Optional[str] = Field(None, description="Filter by name (partial match)")
    label: Optional[str] = Field(None, description="Filter by label (partial match)")
    is_active: Optional[bool] = Field(None, description="Filter by active status")
    is_public: Optional[bool] = Field(None, description="Filter by public status")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "type": "site",
                "name": "capabilities",
                "label": "Experience",
                "is_active": True,
                "is_public": False,
                "pagination": {
                    "page": 0,
                    "limit": 20,
                    "sort_by": "order",
                    "sort_dir": "asc"
                }
            }
        }
    }

class ListQuestionsForm(BaseModel):
    """Form for listing questions"""
    
    type: Literal['site', 'org'] = Field(..., description="Type of data: 'site' or 'org'")
    question_group_id: Optional[int] = Field(None, description="Filter by question group ID")
    id: Optional[str] = Field(None, description="Filter by id (partial match)")
    label: Optional[str] = Field(None, description="Filter by label (partial match)")
    category: Optional[str] = Field(None, description="Filter by category (partial match)")
    subcategory: Optional[str] = Field(None, description="Filter by subcategory (partial match)")
    form_field_type: Optional[str] = Field(None, description="Filter by form field type")
    answer_data_type: Optional[str] = Field(None, description="Filter by answer data type")
    is_required: Optional[bool] = Field(None, description="Filter by required status")
    is_active: Optional[bool] = Field(None, description="Filter by active status")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "type": "site",
                "question_group_id": 1,
                "id": "facility",
                "label": "Type",
                "category": "Infrastructure",
                "subcategory": "Facility",
                "form_field_type": "select",
                "answer_data_type": "string",
                "is_required": True,
                "is_active": True,
                "pagination": {
                    "page": 0,
                    "limit": 20,
                    "sort_by": "order",
                    "sort_dir": "asc"
                }
            }
        }
    }

# ===============================
# RESPONSE MODELS
# ===============================

class QuestionGroupListItem(BaseModel):
    """Response model for question group list item"""
    
    id: int = Field(..., description="Question group ID")
    name: str = Field(..., description="Question group name")
    label: str = Field(..., description="Question group label")
    order: int = Field(..., description="Question group order")
    is_active: bool = Field(..., description="Whether the group is active")
    is_public: bool = Field(..., description="Whether the group is public")
    question_count: int = Field(..., description="Number of questions in this group")

    model_config = {"from_attributes": True}

class QuestionListItem(BaseModel):
    """Response model for question list item"""
    
    id: str = Field(..., description="Question ID (name)")
    question_group_id: int = Field(..., description="Question group ID")
    question_group_name: str = Field(..., description="Question group name")
    label: str = Field(..., description="Question label")
    order: int = Field(..., description="Question order")
    category: str = Field(..., description="Question category")
    subcategory: Optional[str] = Field(None, description="Question subcategory")
    form_field_type: Optional[str] = Field(None, description="Form field type")
    answer_data_type: Optional[str] = Field(None, description="Answer data type")
    is_required: bool = Field(..., description="Whether the question is required")
    is_active: bool = Field(..., description="Whether the question is active")

    model_config = {"from_attributes": True}

# ===============================
# HANDLERS
# ===============================

async def list_question_groups_handler(form: ListQuestionGroupsForm, db: DBSession) -> StandardResponse:
    """List question groups with filtering and pagination"""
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
        
        # Build base query with question count
        query = select(
            GroupModel,
            func.count(QuestionModel.id).label('question_count')
        ).outerjoin(
            QuestionModel,
            GroupModel.id == QuestionModel.question_group_id
        ).group_by(GroupModel.id)
        
        count_query = select(func.count(GroupModel.id))
        
        # Build filters
        filters = []
        
        if form.name:
            filters.append(GroupModel.name.ilike(f"%{form.name}%"))
        
        if form.label:
            filters.append(GroupModel.label.ilike(f"%{form.label}%"))
            
        if form.is_active is not None:
            filters.append(GroupModel.is_active == form.is_active)
            
        if form.is_public is not None:
            filters.append(GroupModel.is_public == form.is_public)
        
        # Apply filters
        if filters:
            query = query.where(and_(*filters))
            count_query = count_query.where(and_(*filters))
        
        # Get total count
        total_result = await db.execute(count_query)
        total_groups = total_result.scalar() or 0
        
        # Apply pagination and sorting
        offset = form.pagination.page * form.pagination.limit
        
        # Apply sorting - handle None sort_by
        sort_by = form.pagination.sort_by or "order"  # Default to "order" if None
        sort_column = getattr(GroupModel, sort_by, GroupModel.order)
        if form.pagination.sort_dir and form.pagination.sort_dir.lower() == "desc":
            query = query.order_by(desc(sort_column))
        else:
            query = query.order_by(asc(sort_column))
        
        # Apply limit and offset
        query = query.limit(form.pagination.limit).offset(offset)
        
        # Execute query
        result = await db.execute(query)
        groups_data = result.all()
        
        # Prepare response items
        items = []
        for group_row in groups_data:
            group = group_row[0]  # GroupModel object
            question_count = group_row[1]  # question count
            
            item = QuestionGroupListItem(
                id=group.id,
                name=group.name,
                label=group.label,
                order=group.order,
                is_active=group.is_active,
                is_public=group.is_public,
                question_count=question_count
            )
            items.append(item.model_dump())
        
        # Get pagination info
        pagination_info = get_pagination_dict(
            total_count=total_groups,
            page=form.pagination.page,
            limit=form.pagination.limit
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"{form.type.capitalize()} question groups retrieved successfully",
            data={
                "items": items,
                "pagination": pagination_info
            }
        )
        
    except Exception as e:
        logger.error(f"Error retrieving question groups: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to retrieve question groups",
            data=None
        )

async def list_questions_handler(form: ListQuestionsForm, db: DBSession) -> StandardResponse:
    """List questions with filtering and pagination"""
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
        
        # Build base query with join to get group name
        query = select(
            QuestionModel,
            GroupModel.name.label('group_name')
        ).join(
            GroupModel,
            QuestionModel.question_group_id == GroupModel.id
        )
        
        count_query = select(func.count(QuestionModel.id)).join(
            GroupModel,
            QuestionModel.question_group_id == GroupModel.id
        )
        
        # Build filters
        filters = []
        
        if form.question_group_id:
            filters.append(QuestionModel.question_group_id == form.question_group_id)
        
        if form.id:
            filters.append(QuestionModel.id.ilike(f"%{form.id}%"))
        
        if form.label:
            filters.append(QuestionModel.label.ilike(f"%{form.label}%"))
            
        if form.category:
            filters.append(QuestionModel.category.ilike(f"%{form.category}%"))
            
        if form.subcategory:
            filters.append(QuestionModel.subcategory.ilike(f"%{form.subcategory}%"))
            
        if form.form_field_type:
            filters.append(QuestionModel.form_field_type == form.form_field_type)
            
        if form.answer_data_type:
            filters.append(QuestionModel.answer_data_type == form.answer_data_type)
            
        if form.is_required is not None:
            filters.append(QuestionModel.is_required == form.is_required)
            
        if form.is_active is not None:
            filters.append(QuestionModel.is_active == form.is_active)
        
        # Apply filters
        if filters:
            query = query.where(and_(*filters))
            count_query = count_query.where(and_(*filters))
        
        # Get total count
        total_result = await db.execute(count_query)
        total_questions = total_result.scalar() or 0
        
        # Apply pagination and sorting
        offset = form.pagination.page * form.pagination.limit
        
        # Apply sorting - handle None sort_by
        sort_by = form.pagination.sort_by or "question_group_id"  # Default to "question_group_id" if None
        sort_column = getattr(QuestionModel, sort_by, QuestionModel.id)
        if form.pagination.sort_dir and form.pagination.sort_dir.lower() == "desc":
            query = query.order_by(desc(sort_column))
        else:
            query = query.order_by(asc(sort_column))
        
        # Apply limit and offset
        query = query.limit(form.pagination.limit).offset(offset)
        
        # Execute query
        result = await db.execute(query)
        questions_data = result.all()
        
        # Prepare response items
        items = []
        for question_row in questions_data:
            question = question_row[0]  # QuestionModel object
            group_name = question_row[1]  # group name
            
            item = QuestionListItem(
                id=question.id,
                question_group_id=question.question_group_id,
                question_group_name=group_name,
                label=question.label,
                order=question.order,
                category=question.category,
                subcategory=question.subcategory,
                form_field_type=question.form_field_type,
                answer_data_type=question.answer_data_type,
                is_required=question.is_required,
                is_active=question.is_active
            )
            items.append(item.model_dump())
        
        # Get pagination info
        pagination_info = get_pagination_dict(
            total_count=total_questions,
            page=form.pagination.page,
            limit=form.pagination.limit
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"{form.type.capitalize()} questions retrieved successfully",
            data={
                "items": items,
                "pagination": pagination_info
            }
        )
        
    except Exception as e:
        logger.error(f"Error retrieving questions: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to retrieve questions",
            data=None
        )

# Test handlers
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # # Test question groups list
    # groups_form = ListQuestionGroupsForm(
    #     type="site",
    #     is_active=True,
    #     pagination=PaginationRequest(
    #         page=0,
    #         limit=10,
    #         sort_by="order",
    #         sort_dir="asc"
    #     )
    # )
    
    # print("Testing question groups list...")
    # result = test_handler(list_question_groups_handler, groups_form, stage='dev')
    # print(result)
    
    # Test questions list
    questions_form = ListQuestionsForm(
        type="site",
        is_active=True,
        pagination=PaginationRequest(
            page=0,
            limit=10
        )
    )
    
    result = test_handler(list_questions_handler, questions_form, stage='dev')
    print(result)