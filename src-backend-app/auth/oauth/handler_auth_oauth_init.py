import secrets
import logging
from fastapi import HTTPException, status, Response
from pydantic import BaseModel
from typing import Dict

from common.db.dependencies         import DBSession
from common.models.api_models       import StandardResponse, ResponseStatus

# Set up logging
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
# Define request model
class OAuthInitRequest(BaseModel):
    provider: str
    redirect_uri: str

async def handler(request_data: OAuthInitRequest, db: DBSession):
    """
    Initialize OAuth flow by generating authorization URL
    """
    # Import these inside the function to avoid caching issues
    from common.auth.oauth_config import get_oauth_config, SUPPORTED_PROVIDERS
    from common.auth.auth_service import create_oauth_state
    
    try:
        provider = request_data.provider
        redirect_uri = request_data.redirect_uri
        
        if provider not in SUPPORTED_PROVIDERS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported OAuth provider: {provider}. Supported: {', '.join(SUPPORTED_PROVIDERS)}"
            )
        
        # Get OAuth configuration for the provider
        oauth_config = get_oauth_config(provider)
        if not oauth_config:
            logger.error(f"Missing OAuth configuration for provider: {provider}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"OAuth configuration issue for {provider}"
            )
        
        # Generate state token and store it
        state = secrets.token_urlsafe(32)
        logger.info(f"Creating OAuth state: {state}")
        
        try:
            oauth_state = await create_oauth_state(db, state, provider, redirect_uri)
            logger.info(f"OAuth state created: {oauth_state.id if hasattr(oauth_state, 'id') else 'no id'}")
            
            # Verify it was actually saved by trying to retrieve it
            from common.auth.auth_service import get_oauth_state
            verification = await get_oauth_state(db, state)
            logger.info(f"Verification check - found state: {verification is not None}")
            
        except Exception as e:
            logger.error(f"Error creating OAuth state: {str(e)}", exc_info=True)
            raise
        
        # Build authorization URL
        auth_url = oauth_config.get_authorization_url(state)
        
        # Return URL for redirection
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"OAuth authorization URL generated for {provider}",
            data={
                "authorization_url": auth_url
            }
        )
        
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
            
        logger.error(f"Error initializing OAuth flow: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred initializing the OAuth flow"
        )

if __name__ == "__main__":
    import os 
    os.environ['STAGE'] = 'dev'    

    from common.utils.utils_test import test_handler

    # Example test for Google OAuth init using request object
    request = OAuthInitRequest(
        provider="google",
        redirect_uri="http://kitsa-fastapi-website-prd.kitsa-website-prd.local:8000/auth/oauth/google/callback"
    )
    
    # Test with the request object
    result = test_handler(handler, request, stage='dev')
    print(result)