import logging
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site_data import SiteDataQuestionGroups, SiteDataQuestionRegistry

# Set up logging
logger = logging.getLogger(__name__)

# ===============================
# DELETE FORMS
# ===============================

class DeleteQuestionGroupForm(BaseModel):
    """Form for deleting a question group"""
    
    question_group_id: int = Field(..., description="Question group ID to delete")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "question_group_id": 1
            }
        }
    }

class DeleteQuestionForm(BaseModel):
    """Form for deleting a question"""
    
    question_id: int = Field(..., description="Question ID to delete")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "question_id": 1
            }
        }
    }

# ===============================
# RESPONSE MODELS
# ===============================

class DeletedQuestionGroupResponse(BaseModel):
    """Response model for deleted question group"""
    
    deleted_question_group_id: int = Field(..., description="ID of the deleted question group")
    deleted_questions_count: int = Field(..., description="Number of questions that were also deleted")
    message: str = Field(..., description="Success message")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "deleted_question_group_id": 1,
                "deleted_questions_count": 5,
                "message": "Question group and 5 associated questions deleted successfully"
            }
        }
    }

class DeletedQuestionResponse(BaseModel):
    """Response model for deleted question"""
    
    deleted_question_id: int = Field(..., description="ID of the deleted question")
    message: str = Field(..., description="Success message")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "deleted_question_id": 1,
                "message": "Question deleted successfully"
            }
        }
    }

# ===============================
# HANDLERS
# ===============================

async def delete_question_group_handler(form: DeleteQuestionGroupForm, db: DBSession) -> StandardResponse:
    """Delete a question group and all its associated questions"""
    try:
        # Check if question group exists
        group_query = select(SiteDataQuestionGroups).where(
            SiteDataQuestionGroups.id == form.question_group_id
        )
        group_result = await db.execute(group_query)
        group = group_result.scalar_one_or_none()
        
        if not group:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Question group with ID {form.question_group_id} not found",
                data=None
            )
        
        # Count associated questions before deletion
        questions_count_query = select(SiteDataQuestionRegistry).where(
            SiteDataQuestionRegistry.question_group_id == form.question_group_id
        )
        questions_count_result = await db.execute(questions_count_query)
        questions_count = len(questions_count_result.scalars().all())
        
        # Delete the question group (questions will be deleted automatically due to cascade)
        delete_stmt = delete(SiteDataQuestionGroups).where(
            SiteDataQuestionGroups.id == form.question_group_id
        )
        
        await db.execute(delete_stmt)
        await db.commit()
        
        response = DeletedQuestionGroupResponse(
            deleted_question_group_id=form.question_group_id,
            deleted_questions_count=questions_count,
            message=f"Question group and {questions_count} associated questions deleted successfully"
        )
        
        logger.info(f"Question group deleted successfully: ID {form.question_group_id}, questions deleted: {questions_count}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Question group deleted successfully",
            data=response.model_dump()
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting question group: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while deleting question group",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error deleting question group: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred while deleting question group",
            data=None
        )

async def delete_question_handler(form: DeleteQuestionForm, db: DBSession) -> StandardResponse:
    """Delete a question"""
    try:
        # Check if question exists
        question_query = select(SiteDataQuestionRegistry).where(
            SiteDataQuestionRegistry.id == form.question_id
        )
        question_result = await db.execute(question_query)
        question = question_result.scalar_one_or_none()
        
        if not question:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Question with ID {form.question_id} not found",
                data=None
            )
        
        # Delete the question
        delete_stmt = delete(SiteDataQuestionRegistry).where(
            SiteDataQuestionRegistry.id == form.question_id
        )
        
        await db.execute(delete_stmt)
        await db.commit()
        
        response = DeletedQuestionResponse(
            deleted_question_id=form.question_id,
            message="Question deleted successfully"
        )
        
        logger.info(f"Question deleted successfully: ID {form.question_id}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Question deleted successfully",
            data=response.model_dump()
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting question: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while deleting question",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error deleting question: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred while deleting question",
            data=None
        )

# Test handlers
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test question deletion
    question_form = DeleteQuestionForm(
        question_id=1
    )
    
    print("Testing question deletion...")
    result = test_handler(delete_question_handler, question_form, stage='dev')
    print(result)
    
    # Test question group deletion
    group_form = DeleteQuestionGroupForm(
        question_group_id=2
    )
    
    print("\nTesting question group deletion...")
    result = test_handler(delete_question_group_handler, group_form, stage='dev')
    print(result)