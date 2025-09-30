import secrets
import logging
from fastapi import HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.auth.jwt_utils import create_token_pair
from common.auth.auth_service import (
    link_oauth_account,
    get_user_by_id
)

# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class OAuthLinkAccountRequest(BaseModel):
    provider: str
    provider_account_id: str
    type: str
    refresh_token: Optional[str] = None
    access_token: str
    expires_at: Optional[int] = None
    token_type: Optional[str] = None
    device_fingerprint: Optional[str] = None
    user_id: int  # Existing user to link to
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None

async def handler(account_data: OAuthLinkAccountRequest, db: DBSession):
    """
    Link OAuth account to existing user
    """
    try:

        device_fingerprint = account_data.device_fingerprint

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
        
        # Create access and refresh tokens
        token_data = {
            "sub": str(account_data.user_id),
            # Note: User data will be fetched automatically by create_token_pair
        }
        
        
        access_token, refresh_token, access_expires, refresh_expires = await create_token_pair(
            data=token_data,
            db=db,
            device_fingerprint=device_fingerprint,
            ip_address=account_data.ip_address,
            user_agent=account_data.user_agent
        )
        
        response_data = {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_at": int(access_expires.timestamp()),
            "refresh_expires_at": int(refresh_expires.timestamp()),
            "provider": account_data.provider,
            "device_fingerprint": device_fingerprint
        }
        
        response = JSONResponse(
            content=StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="OAuth account linked successfully",
                data=response_data
            ).model_dump()
        )
        
        # Set auth cookies
        from common.auth.jwt_utils import set_auth_cookies
        set_auth_cookies(response, access_token, refresh_token, access_expires, refresh_expires)
        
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

    request = OAuthLinkAccountRequest(
        provider="google",
        provider_account_id="12345",
        type="oauth",
        access_token="access_token_value",
        user_id=1  # Replace with valid user ID
    )
        
    result = test_handler(handler, request, stage='dev')
    print(result)