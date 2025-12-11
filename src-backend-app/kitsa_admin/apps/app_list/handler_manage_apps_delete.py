import logging
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.apps.app import AppList

logger = logging.getLogger(__name__)


class DeleteAppForm(BaseModel):
    """Form for deleting an app"""
    
    app_id: int = Field(..., description="App ID to delete")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "app_id": 1
            }
        }
    }


class DeletedAppResponse(BaseModel):
    """Response model for deleted app"""
    
    deleted_app_id: int = Field(..., description="ID of the deleted app")
    deleted_app_name: str = Field(..., description="Name of the deleted app")
    message: str = Field(..., description="Success message")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "deleted_app_id": 1,
                "deleted_app_name": "Epic MyChart",
                "message": "App deleted successfully"
            }
        }
    }


async def handler(form: DeleteAppForm, db: DBSession) -> StandardResponse:
    """Delete an app"""
    try:
        # Check if app exists
        app_query = select(AppList).where(
            AppList.id == form.app_id
        )
        app_result = await db.execute(app_query)
        app = app_result.scalar_one_or_none()
        
        if not app:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"App with ID {form.app_id} not found",
                data=None
            )
        
        # Store app info before deletion
        app_id = app.id
        app_name = app.name
        
        # Delete the app (org_app_access will be deleted automatically due to cascade)
        delete_stmt = delete(AppList).where(
            AppList.id == form.app_id
        )
        
        await db.execute(delete_stmt)
        await db.commit()
        
        response = DeletedAppResponse(
            deleted_app_id=app_id,
            deleted_app_name=app_name,
            message=f"App '{app_name}' deleted successfully"
        )
        
        logger.info(f"App deleted successfully: ID {app_id}, name '{app_name}'")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="App deleted successfully",
            data=response.model_dump()
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting app: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while deleting app",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error deleting app: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred while deleting app",
            data=None
        )


# Test handler
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = DeleteAppForm(
        app_id=1
    )
    
    print("Testing app deletion...")
    result = test_handler(handler, form, stage='dev')
    print(result)
