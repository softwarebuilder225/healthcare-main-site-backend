import logging
from fastapi import HTTPException, status
from pydantic import BaseModel
from datetime import datetime, timezone

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.auth.auth_service import (
    verify_session
)

# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class VerifySessionRequest(BaseModel):
    session_token: str

async def handler(session_data: VerifySessionRequest, db: DBSession):
    """
    Verify if a session token is valid
    """
    try:
        # Verify session
        session = await verify_session(
            db=db,
            session_token=session_data.session_token
        )
        
        if not session:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session"
            )
            
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Valid session",
            data={
                "user_id": session.user_id,
                "expires": session.expires.isoformat() if session.expires else None,
                "valid": datetime.now(timezone.utc) < session.expires if session.expires else False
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
    from common.utils.utils_test import test_handler

    request = VerifySessionRequest(
        session_token="session_token_to_verify"  # Replace with actual session token
    )

    result = test_handler(handler, request, stage='dev')
    print(result)