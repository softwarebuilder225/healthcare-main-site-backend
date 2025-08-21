import logging
from fastapi import HTTPException, status
from pydantic import BaseModel, Field, EmailStr
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import func

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User


# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class CheckUserEmailForm(BaseModel):
    """Check if user email exists request model"""
    email: EmailStr = Field(..., description="Email address to check")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "email": "user@example.com"
            }
        }
    }


async def handler(email_data: CheckUserEmailForm, db: DBSession):
    """
    Check if a user email exists in the system.
    Returns user information if found, otherwise indicates user doesn't exist.
    """
    try:
        email = email_data.email.lower().strip()
        
        # Check if user exists with case-insensitive email search
        user_query = select(User).where(func.lower(User.email) == email)
        result = await db.execute(user_query)
        user = result.scalars().first()
        
        if user:
            # User exists - return user information
            response_data = {
                "email_exists": True,
                "user_id": user.id,
                "user_info": {
                    "name": user.name,
                    "email": user.email,
                    "is_email_verified": user.is_email_verified
                }
            }
            
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="User email found in system",
                data=response_data
            )
        else:
            # User doesn't exist
            response_data = {
                "email_exists": False,
                "user_id": None,
                "user_info": None
            }
            
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="User email not found in system",
                data=response_data
            )
        
    except SQLAlchemyError as dbe:
        logger.error(f"Database error checking user email: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while checking user email"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error checking user email: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while checking user email"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = CheckUserEmailForm(
        email="test@example.com"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
