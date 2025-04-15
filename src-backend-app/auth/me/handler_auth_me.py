import logging
from fastapi import HTTPException, status

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.auth.auth_service import (
    get_user_by_id
)

# Set up logging
logger = logging.getLogger(__name__)

async def handler(user_id: int, db: DBSession):
    """
    Get user profile for authenticated user
    """
    try:
        # Get user by ID
        user = await get_user_by_id(db=db, user_id=user_id)
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
            
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="User profile retrieved successfully",
            data={
                "id": user.id,
                "email": user.email,
                "name": user.name,
                "image": user.image,
                "is_email_verified": user.is_email_verified
            }
        )
        
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
            
        logger.error(f"Unexpected error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing your request"
        )

if __name__ == "__main__":
    import asyncio
    import os
    os.environ["STAGE"] = "dev"
    from common.utils.utils_test import get_test_db

    # User ID to test with
    user_id = 1  # Replace with valid user ID
    
    async def run_test():
        async with get_test_db() as session:
            return await handler(user_id, session)
    
    result = asyncio.run(run_test())
    print(result)