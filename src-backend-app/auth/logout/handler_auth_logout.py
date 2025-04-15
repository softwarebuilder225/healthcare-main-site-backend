import logging
from fastapi import HTTPException, status
from pydantic import BaseModel

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.auth.auth_service import (
    revoke_session
)

# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class LogoutRequest(BaseModel):
    session_token: str

async def handler(logout_data: LogoutRequest, db: DBSession):
    """
    Log out user by revoking session
    """
    try:
        # Revoke session
        success = await revoke_session(
            db=db,
            session_token=logout_data.session_token
        )
        
        if not success:
            # Don't expose that session wasn't found - just return success
            pass
            
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Logged out successfully",
            data=None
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

    request = LogoutRequest(
        session_token="session_token_to_revoke"  # Replace with actual session token
    )
    
    async def run_test():
        async with get_test_db() as session:
            return await handler(request, session)
    
    result = asyncio.run(run_test())
    print(result)