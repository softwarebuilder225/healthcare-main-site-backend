import logging
from typing import Optional

from fastapi            import APIRouter, status, Query, Request, Cookie
from pydantic           import BaseModel, EmailStr

from common.db.dependencies     import DBSession
from common.auth.dependencies   import CurrentUserContext, extract_session_info_from_request
from common.security            import with_rate_limit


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

# Import unified token status handler
from auth.token_status.handler_auth_check_and_refresh   import handler as auth_check_handler            , AuthCheckRequest

logger = logging.getLogger(__name__)

# Create router (only define it once)
auth_router = APIRouter()

# Pre-registration
@with_rate_limit(requests=3, window=3600)  # 3 registrations per hour to prevent spam
@auth_router.post("/pre-register", status_code=status.HTTP_201_CREATED)
async def pre_register(user_data: PreRegisterRequest, db: DBSession):
    return await pre_register_handler(user_data, db)

# Login
@with_rate_limit(requests=10, window=300)  # 10 login attempts per 5 minutes to prevent brute force
@auth_router.post("/login")
async def login(request: Request,
                login_data: LoginRequest,
                db: DBSession):

    device_fingerprint, ip_address, user_agent = extract_session_info_from_request(request)
    login_data.device_fingerprint = device_fingerprint
    login_data.ip_address = ip_address
    login_data.user_agent = user_agent

    return await login_handler(login_data, db)

# Email verification
@with_rate_limit(requests=10, window=300)  # 10 verification attempts per 5 minutes
@auth_router.post("/verify-email")
async def verify_email(
    request: Request,
    verification_data: VerifyEmailRequest,
    db: DBSession):

    device_fingerprint, ip_address, user_agent = extract_session_info_from_request(request)
    verification_data.device_fingerprint = device_fingerprint
    verification_data.ip_address = ip_address
    verification_data.user_agent = user_agent

    return await verify_email_handler(verification_data, db)

# Logout
@with_rate_limit(requests=20, window=60)  # 20 logouts per minute
@auth_router.post("/logout")
async def logout(request: Request, logout_data: LogoutRequest, db: DBSession, kitsa_access_token: Optional[str] = Cookie(None),):
    logout_data.access_token = kitsa_access_token
    return await logout_handler(request, logout_data, db)

# Refresh access token
@with_rate_limit(requests=30, window=60)  # 30 refresh requests per minute
@auth_router.post("/refresh")
async def refresh_token(
    request: Request,
    refresh_data: RefreshTokenRequest,
    db: DBSession
):
    """Refresh access token using refresh token. By default only generates new access token."""
    return await refresh_handler(request, refresh_data, db)


# Get current user - UPDATED VERSION using context-based dependency
@with_rate_limit(requests=60, window=60)  # 60 requests per minute for user info
@auth_router.get("/me")
async def get_me(user_context: CurrentUserContext, db: DBSession):
    user_id = user_context["user_id"]
    return await me_handler(user_id, db)

# OAuth authorization initialization - Called when the user clicks the Google/FB sign in; it creates the state token and returns the authorization URL
@with_rate_limit(requests=10, window=60)  # 10 OAuth initializations per minute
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
@with_rate_limit(requests=10, window=60)  # 10 OAuth callbacks per minute
@auth_router.get("/oauth/{provider}/callback")
async def oauth_callback(
    request: Request,
    db: DBSession,
    provider: str,
    code: str = Query(...),
    state: str = Query(...)
):
    """Process OAuth callback from provider - handles login and signup"""
    base_url = str(request.base_url)
    device_fingerprint, ip_address, user_agent = extract_session_info_from_request(request)
    
    callback_request = OAuthCallbackRequest(
        provider=provider,
        code=code,
        state=state,
        base_url=base_url, 
        device_fingerprint=device_fingerprint,
        ip_address=ip_address,
        user_agent=user_agent
    )
    return await oauth_callback_handler(callback_request, db)

# OAuth account linking - probably not used in the frontend yet
@with_rate_limit(requests=10, window=300)  # 10 account link attempts per 5 minutes
@auth_router.post("/oauth/link_account", status_code=status.HTTP_201_CREATED)
async def link_oauth_account(
    request: Request,
    account_data: OAuthLinkAccountRequest, 
    db: DBSession):

    device_fingerprint, ip_address, user_agent = extract_session_info_from_request(request)
    account_data.device_fingerprint = device_fingerprint
    account_data.ip_address = ip_address
    account_data.user_agent = user_agent

    return await oauth_link_account_handler(account_data, db)

# Change Password
@with_rate_limit(requests=5, window=300)  # 5 password changes per 5 minutes
@auth_router.post("/change-password")
async def change_password(
    request: Request,
    password_data: ChangePasswordRequest, 
    user_context: CurrentUserContext, 
    db: DBSession
):
    """Change user password - requires authentication"""
    user_id = user_context["user_id"]
    password_data.user_id = user_id
    
    # Extract device info from request
    device_fingerprint, ip_address, user_agent = extract_session_info_from_request(request)
    password_data.device_fingerprint = device_fingerprint
    password_data.ip_address = ip_address
    password_data.user_agent = user_agent
    
    return await change_password_handler(password_data, db)

# Set Password
@with_rate_limit(requests=5, window=300)  # 5 password set attempts per 5 minutes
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
@with_rate_limit(requests=3, window=3600)  # 3 reset requests per hour to prevent abuse
@auth_router.post("/forgot-password")
async def forgot_password(
    forgot_data: ForgotPasswordRequest,
    db: DBSession
):
    """Request a password reset link to be sent to user's email"""
    return await forgot_password_handler(forgot_data, db)

# Reset Password - Use token to reset password
@with_rate_limit(requests=3, window=3600)  # 3 password resets per hour
@auth_router.post("/reset-password")
async def reset_password(
    reset_data: ResetPasswordRequest,
    db: DBSession
):
    """Reset user password using a valid reset token"""
    return await reset_password_handler(reset_data, db)

# Unified Auth Check and Refresh - Single endpoint to handle all auth checking
@with_rate_limit(requests=60, window=60)  # 60 auth checks per minute
@auth_router.get("/auth-status")
async def check_auth_and_refresh(
    request: Request,
    db: DBSession,
    force_refresh: bool = Query(False, description="Force token refresh even if not needed")
):
    """
    Check authentication status and automatically refresh tokens if needed.
    
    This single endpoint handles:
    - Checking if user is authenticated
    - Validating token expiry (without DB calls when possible)
    - Automatically refreshing tokens when they're about to expire
    - Returning comprehensive auth status
    
    Query Parameters:
    - force_refresh: Set to true to force refresh even if token is still valid
    
    Response:
    - authenticated: boolean indicating if user is authenticated
    - needs_login: boolean indicating if user should be redirected to login
    - user_context: user information (if authenticated)
    - expires_in: seconds until token expires
    - refresh_performed: boolean indicating if token was refreshed
    - action: recommended action ("continue", "redirect_to_login")
    """
    auth_data = AuthCheckRequest(
        request=request,
        force_refresh=force_refresh
    )
    return await auth_check_handler(auth_data, db)


# ──────────────────────────────────────────────────────────────────────
# JWKS endpoint – public, no authentication required
# ──────────────────────────────────────────────────────────────────────

@auth_router.get("/.well-known/jwks.json", include_in_schema=True)
async def jwks_json(request: Request):
    """
    Return the JSON Web Key Set (JWKS) for this server's JWT signing keys.

    The response contains the RSA public keys for the current and previous
    KMS signing keys so that external consumers (mobile apps, third-party
    integrations) can verify tokens without calling back to this server.

    Keys are cached in-process for up to 1 hour; the Cache-Control header
    instructs downstream caches (CloudFront, proxies, browsers) to hold the
    response for 5 minutes before re-validating.
    """
    from fastapi.responses import JSONResponse
    from common.auth.secrets import get_kms_key_arns, build_jwk_from_key_arn
    from common.utils.config_settings import get_settings
    from common.auth.jwt_utils import get_project_and_stage

    project_name, stage = get_project_and_stage()

    try:
        arns  = get_kms_key_arns(project_name, stage)
        keys  = []

        for role in ("current", "previous"):
            arn = (arns or {}).get(role, "")
            if not arn:
                continue
            try:
                keys.append(build_jwk_from_key_arn(arn))
            except Exception as e:
                logger.warning(f"Could not build JWK for {role} key ({arn}): {e}")

        if not keys:
            return JSONResponse(
                status_code=503,
                content={"detail": "JWKS keys are temporarily unavailable"},
            )

        return JSONResponse(
            content={"keys": keys},
            headers={"Cache-Control": "public, max-age=300"},
        )

    except Exception as e:
        logger.error(f"Error serving JWKS: {e}")
        return JSONResponse(
            status_code=503,
            content={"detail": "JWKS keys are temporarily unavailable"},
        )