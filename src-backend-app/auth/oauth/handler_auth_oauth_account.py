import secrets
import logging
from fastapi import HTTPException, status
from pydantic import BaseModel
from typing import Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.auth.jwt_utils import create_access_token
from common.auth.auth_service import (
    link_oauth_account,
    create_session
)

# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class OAuthAccountRequest(BaseModel):
    provider: str
    provider_account_id: str
    type: str
    refresh_token: Optional[str] = None
    access_token: str
    expires_at: Optional[int] = None
    token_type: Optional[str] = None
    user_id: int  # Existing user to link to

async def handler(account_data: OAuthAccountRequest, db: DBSession):
    """
    Link OAuth account to existing user
    """
    try:
        # Link OAuth account to user
        account = await link_oauth_account(
            db=db,
            user_id=account_data.user_id,
            provider=account_data.provider,
            provider_account_id=account_data.provider_account_id,
            type=account_data.type,
            refresh_token=account_data.refresh_token,
            access_token=account_data.access_token,
            expires_at=account_data.expires_at,
            token_type=account_data.token_type
        )
        
        # Create access token
        access_token, expires = create_access_token(
            data={"sub": str(account_data.user_id), "verified": True}
        )
        
        # Create session
        session_token = secrets.token_urlsafe(32)
        session = await create_session(
            db=db,
            user_id=account_data.user_id,
            session_token=session_token,
            expires=expires
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="OAuth account linked successfully",
            data={
                "access_token": access_token,
                "token_type": "bearer",
                "expires_at": int(expires.timestamp()),
                "session_token": session_token,
                "provider": account_data.provider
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

    request = OAuthAccountRequest(
        provider="google",
        provider_account_id="12345",
        type="oauth",
        access_token="access_token_value",
        user_id=1  # Replace with valid user ID
    )
    
    async def run_test():
        async with get_test_db() as session:
            return await handler(request, session)
    
    result = asyncio.run(run_test())
    print(result)