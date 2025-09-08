import jwt
import logging
from typing import Optional

from fastapi            import APIRouter, Depends, status, HTTPException, Query, Request, Cookie
from fastapi.security   import OAuth2PasswordBearer
from sqlalchemy.future  import select
from pydantic           import BaseModel, EmailStr
from passlib.context    import CryptContext

from common.db.dependencies     import DBSession
from common.auth.dependencies   import CurrentUserId, CurrentUserContext, OptionalUserContext, create_device_fingerprint_from_request


# Import handlers
from auth.pre_register.handler_auth_pre_register        import handler as pre_register_handler          , PreRegisterRequest
from auth.verify_email.handler_auth_verify_email        import handler as verify_email_handler          , VerifyEmailRequest
from auth.login.handler_auth_login                      import handler as login_handler                 , LoginRequest
from auth.logout.handler_auth_logout                    import handler as logout_handler                , LogoutRequest
from auth.refresh.handler_auth_refresh                  import handler as refresh_handler               , RefreshTokenRequest
from auth.oauth.handler_auth_oauth_init                 import handler as oauth_init_handler            , OAuthInitRequest
from auth.oauth.handler_auth_oauth_callback             import handler as oauth_callback_handler        , OAuthCallbackRequest
from auth.oauth.handler_auth_oauth_link_account         import handler as oauth_link_account_handler    , OAuthLinkAccountRequest
from auth.me.handler_auth_me                            import handler as me_handler
from auth.change_password.handler_auth_change_password  import handler as change_password_handler       , ChangePasswordRequest
from auth.set_password.handler_auth_set_password        import handler as set_password_handler          , SetPasswordRequest
from auth.forgot_password.handler_auth_forgot_password  import handler as forgot_password_handler       , ForgotPasswordRequest
from auth.forgot_password.handler_auth_reset_password   import handler as reset_password_handler        , ResetPasswordRequest
from auth.token_status.handler_token_status             import router as token_status_router

logger = logging.getLogger(__name__)

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# OAuth2 password bearer token for traditional login
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

class EmailVerificationRequest(BaseModel):
    email: EmailStr
    token: str

# Create router (only define it once)
auth_router = APIRouter()

# Pre-registration
@auth_router.post("/pre-register", status_code=status.HTTP_201_CREATED)
async def pre_register(user_data: PreRegisterRequest, db: DBSession):
    return await pre_register_handler(user_data, db)

# Login
@auth_router.post("/login")
async def login(request: Request,
                login_data: LoginRequest,
                db: DBSession):

    device_fingerprint            = create_device_fingerprint_from_request(request)
    login_data.device_fingerprint = device_fingerprint

    return await login_handler(login_data, db)

# Email verification
@auth_router.post("/verify-email")
async def verify_email(
    request: Request,
    verification_data: VerifyEmailRequest,
    db: DBSession):

    device_fingerprint                   = create_device_fingerprint_from_request(request)
    verification_data.device_fingerprint = device_fingerprint

    return await verify_email_handler(verification_data, db)

# Logout
@auth_router.post("/logout")
async def logout(request: Request, logout_data: LogoutRequest, db: DBSession, kitsa_access_token: Optional[str] = Cookie(None),):
    logout_data.access_token = kitsa_access_token
    return await logout_handler(request, logout_data, db)

# Refresh access token
@auth_router.post("/refresh")
async def refresh_token(
    request: Request,
    refresh_data: RefreshTokenRequest,
    db: DBSession
):
    """Refresh access token using refresh token. By default only generates new access token."""
    return await refresh_handler(request, refresh_data, db)


# Get current user - UPDATED VERSION using context-based dependency
@auth_router.get("/me")
async def get_me(user_context: CurrentUserContext, db: DBSession):
    user_id = user_context["user_id"]
    return await me_handler(user_id, db)

# OAuth authorization initialization - Called when the user clicks the Google/FB sign in; it creates the state token and returns the authorization URL
@auth_router.get("/oauth/{provider}")
async def oauth_authorize(
    db: DBSession,
    provider: str,
    redirect_uri: str = Query(..., description="Redirect URI after OAuth flow completes")
):
    """Initialize OAuth flow with the selected provider"""
    request = OAuthInitRequest(provider=provider, redirect_uri=redirect_uri)
    return await oauth_init_handler(request, db)

# OAuth callback Process - After the user has signed in with Google/FB, this endpoint is called to process the callback and handle login/signup
# The frontend als passes the (authorization) code and state token returned from Google/FB in this callback
@auth_router.get("/oauth/{provider}/callback")
async def oauth_callback(
    request: Request,  # Add the request parameter
    db: DBSession,
    provider: str,
    code: str = Query(...),
    state: str = Query(...)
):
    """Process OAuth callback from provider - handles login and signup"""
    base_url = str(request.base_url)
    device_fingerprint = create_device_fingerprint_from_request(request)
    
    callback_request = OAuthCallbackRequest(
        provider=provider,
        code=code,
        state=state,
        base_url=base_url, 
        device_fingerprint=device_fingerprint
    )
    return await oauth_callback_handler(callback_request, db)

# OAuth account linking - probably not used in the frontend yet
@auth_router.post("/oauth/link_account", status_code=status.HTTP_201_CREATED)
async def link_oauth_account(
    request: Request,
    account_data: OAuthLinkAccountRequest, 
    db: DBSession):

    device_fingerprint              = create_device_fingerprint_from_request(request)
    account_data.device_fingerprint = device_fingerprint

    return await oauth_link_account_handler(account_data, db)

# Change Password
@auth_router.post("/change-password")
async def change_password(
    password_data: ChangePasswordRequest, 
    user_context: CurrentUserContext, 
    db: DBSession
):
    """Change user password - requires authentication"""
    # User ID is obtained from the JWT token context
    user_id = user_context["user_id"]
    password_data.user_id = user_id
    return await change_password_handler(password_data, db)

# Set Password
@auth_router.post("/set-password")
async def set_password(
    password_data: SetPasswordRequest, 
    user_context: CurrentUserContext, 
    db: DBSession
):
    """Set password for users who don't have one (e.g., Google OAuth users) - requires authentication"""
    # User ID is obtained from the JWT token context
    user_id = user_context["user_id"]
    password_data.user_id = user_id
    return await set_password_handler(password_data, db)

# Forgot Password - Request a password reset token
@auth_router.post("/forgot-password")
async def forgot_password(
    forgot_data: ForgotPasswordRequest,
    db: DBSession
):
    """Request a password reset link to be sent to user's email"""
    return await forgot_password_handler(forgot_data, db)

# Reset Password - Use token to reset password
@auth_router.post("/reset-password")
async def reset_password(
    reset_data: ResetPasswordRequest,
    db: DBSession
):
    """Reset user password using a valid reset token"""
    return await reset_password_handler(reset_data, db)

# Include token status sub-router
auth_router.include_router(token_status_router, prefix="/token", tags=["token-management"])