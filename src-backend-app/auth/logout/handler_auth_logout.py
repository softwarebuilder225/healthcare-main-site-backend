import logging
from fastapi import HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.auth.auth_service import (
    revoke_session
)

# Set up logging
logger = logging.getLogger(__name__)


async def handler(user_id: int, db: DBSession):
    """
    Log out user by revoking session
    """
    try:
        # NOTE: Do we still need to Revoke session?
        # success = await revoke_session(
        #     db=db,
        #     session_token=logout_data.session_token
        # )
        
        # if not success:
        #     # Don't expose that session wasn't found - just return success
        #     pass

        # TODO: We may need to do something with the user_id
            
        response = JSONResponse({"success": True, "message": "Logged out successfully"})
        response.delete_cookie(
            key="kitsa_access_token",
            path="/",
            samesite="lax"
        )
        response.delete_cookie(
            key="kitsa_refresh_token", 
            path="/",
            samesite="lax"
        )
        return response

    except Exception as e:
        if isinstance(e, HTTPException):
            raise
            
        logger.error(f"Unexpected error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing your request"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = LogoutRequest(
        session_token="session_token_to_revoke"  # Replace with actual session token
    )
        
    result = test_handler(handler, request, stage='dev')
    print(result)