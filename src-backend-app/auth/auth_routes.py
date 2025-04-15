import jwt
import logging
from typing import Annotated

from fastapi            import APIRouter, Depends, status, HTTPException
from fastapi.security   import OAuth2PasswordBearer
from sqlalchemy.future  import select
from pydantic           import BaseModel, EmailStr
from passlib.context    import CryptContext

from common.db.dependencies     import DBSession
from common.auth.dependencies   import get_current_user_id, get_current_user

from common.auth.email_service import EmailService

# Import handlers
from auth.pre_register.handler_auth_pre_register    import handler as pre_register_handler, PreRegisterRequest
from auth.register.handler_auth_register            import handler as register_handler, RegisterRequest
from auth.login.handler_auth_login                  import handler as login_handler, LoginRequest
from auth.verify_email.handler_auth_verify_email    import handler as verify_email_handler, VerifyEmailRequest
from auth.logout.handler_auth_logout                import handler as logout_handler, LogoutRequest
from auth.oauth.handler_auth_oauth_account          import handler as oauth_account_handler, OAuthAccountRequest
from auth.me.handler_auth_me                        import handler as me_handler
from auth.session.handler_auth_session              import handler as verify_session_handler, VerifySessionRequest

logger = logging.getLogger(__name__)

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# OAuth2 password bearer token for traditional login
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

class EmailVerificationRequest(BaseModel):
    email: EmailStr
    token: str


async def require_verified_email(current_user = Depends(get_current_user)):
    """Dependency to ensure user has verified email"""
    if not current_user.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email verification required for this action",
        )
    return current_user

# Initialize the email service
email_service = EmailService()

# Create router (only define it once)
auth_router = APIRouter()

# Pre-registration
@auth_router.post("/pre-register", status_code=status.HTTP_201_CREATED)
async def pre_register(user_data: PreRegisterRequest, db: DBSession):
    return await pre_register_handler(user_data, db)

# Registration
@auth_router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(user_data: RegisterRequest, db: DBSession):
    return await register_handler(user_data, db)

# Login
@auth_router.post("/login")
async def login(login_data: LoginRequest, db: DBSession):
    return await login_handler(login_data, db)

# Email verification
@auth_router.post("/verify-email")
async def verify_email(verification_data: VerifyEmailRequest, db: DBSession):
    return await verify_email_handler(verification_data, db)

# Logout
@auth_router.post("/logout")
async def logout(logout_data: LogoutRequest, db: DBSession):
    return await logout_handler(logout_data, db)

# OAuth account linking
@auth_router.post("/oauth/account", status_code=status.HTTP_201_CREATED)
async def create_oauth_account(account_data: OAuthAccountRequest, db: DBSession):
    return await oauth_account_handler(account_data, db)

# Create a type alias for the user_id dependency
UserID = Annotated[int, Depends(get_current_user_id)]

# Get current user - FIXED VERSION
@auth_router.get("/me")
async def get_me(user_id: UserID, db: DBSession):
    return await me_handler(user_id, db)

# Verify session
@auth_router.post("/session/verify")
async def verify_session_route(session_data: VerifySessionRequest, db: DBSession):
    return await verify_session_handler(session_data, db)