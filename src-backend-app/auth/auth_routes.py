# app/auth/auth_routes.py
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from typing import List, Optional
from pydantic import BaseModel, EmailStr
from datetime import datetime, timedelta
import secrets
import jwt
from passlib.context import CryptContext

# Import the new database dependency
from common.db.dependencies import DBSession
from auth.auth_service import (
    create_user, 
    get_user_by_email, 
    authenticate_user,
    link_oauth_account,
    create_session,
    get_session,
    verify_session,
    revoke_session,
    create_verification_token,
    verify_email
)

# Create router
auth_router = APIRouter()

# JWT Configuration
SECRET_KEY = "your-secret-key"  # Should be in env variables
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 1 week

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# OAuth2 password bearer token for traditional login
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

# Pydantic models for request/response
class UserCreate(BaseModel):
    email: EmailStr
    password: str
    name: Optional[str] = None

class UserResponse(BaseModel):
    id: int
    email: str
    name: Optional[str] = None
    email_verified: Optional[datetime] = None
    image: Optional[str] = None

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    expires_at: int
    user: UserResponse

class OAuthAccountCreate(BaseModel):
    user_id: Optional[int] = None
    email: EmailStr
    name: Optional[str] = None
    image: Optional[str] = None
    type: str  # oauth
    provider: str  # google, github, etc.
    provider_account_id: str
    refresh_token: Optional[str] = None
    access_token: Optional[str] = None
    expires_at: Optional[int] = None
    token_type: Optional[str] = None
    scope: Optional[str] = None
    id_token: Optional[str] = None
    session_state: Optional[str] = None

class SessionCreate(BaseModel):
    user_id: int
    expires: datetime
    session_token: str = None

class SessionResponse(BaseModel):
    id: int
    user_id: int
    expires: datetime
    session_token: str

class EmailVerificationRequest(BaseModel):
    email: EmailStr
    token: str

# Helper function to create access token
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt, expire

# Helper to get current user from token
async def get_current_user(token: str = Depends(oauth2_scheme), db: DBSession = None):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: int = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception
    
    # Verify session is valid
    session = await verify_session(db, token)
    if not session:
        raise credentials_exception
    
    user = session.user
    if user is None:
        raise credentials_exception
    return user

# User registration endpoint
@auth_router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_user(user_data: UserCreate, db: DBSession):
    db_user = await get_user_by_email(db, email=user_data.email)
    if db_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    # Hash the password
    hashed_password = pwd_context.hash(user_data.password)
    
    # Create new user
    return await create_user(
        db=db, 
        email=user_data.email, 
        password=hashed_password,
        name=user_data.name
    )

# Login endpoint for email/password authentication
@auth_router.post("/login", response_model=TokenResponse)
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: DBSession = None):
    user = await authenticate_user(db, form_data.username, form_data.password, pwd_context)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Create access token
    access_token, expires = create_access_token(data={"sub": str(user.id)})
    
    # Create session
    session_token = secrets.token_urlsafe(32)
    session = await create_session(
        db=db,
        user_id=user.id,
        session_token=session_token,
        expires=expires
    )
    
    # Return token and user info
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_at": int(expires.timestamp()),
        "user": {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "email_verified": user.email_verified,
            "image": user.image
        }
    }

# OAuth account linking endpoint
@auth_router.post("/oauth/account", status_code=status.HTTP_201_CREATED)
async def create_oauth_account(account_data: OAuthAccountCreate, db: DBSession):
    # Check if user exists by email
    user = await get_user_by_email(db, email=account_data.email)
    
    # If user doesn't exist, create a new one
    if not user:
        user = await create_user(
            db=db,
            email=account_data.email,
            name=account_data.name,
            image=account_data.image,
            email_verified=datetime.utcnow()  # OAuth accounts are considered verified
        )
    
    # Link OAuth account to user
    account = await link_oauth_account(
        db=db,
        user_id=user.id,
        provider=account_data.provider,
        provider_account_id=account_data.provider_account_id,
        type=account_data.type,
        refresh_token=account_data.refresh_token,
        access_token=account_data.access_token,
        expires_at=account_data.expires_at,
        token_type=account_data.token_type,
        scope=account_data.scope,
        id_token=account_data.id_token,
        session_state=account_data.session_state
    )
    
    # Create access token
    access_token, expires = create_access_token(data={"sub": str(user.id)})
    
    # Create session
    session_token = secrets.token_urlsafe(32)
    session = await create_session(
        db=db,
        user_id=user.id,
        session_token=session_token,
        expires=expires
    )
    
    # Return token and user info
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_at": int(expires.timestamp()),
        "user": {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "email_verified": user.email_verified,
            "image": user.image
        }
    }

# Get session information
@auth_router.get("/session/{session_token}", response_model=SessionResponse)
async def get_session_info(session_token: str, db: DBSession):
    session = await get_session(db, session_token)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found"
        )
    return session

# Logout endpoint
@auth_router.post("/logout")
async def logout(session_token: str, db: DBSession):
    success = await revoke_session(db, session_token)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found"
        )
    return {"detail": "Successfully logged out"}

# Get current user profile
@auth_router.get("/me", response_model=UserResponse)
async def read_users_me(current_user = Depends(get_current_user)):
    return current_user

# Send email verification
@auth_router.post("/verify-email/send")
async def send_verification_email(email: EmailStr, db: DBSession):
    user = await get_user_by_email(db, email)
    if not user:
        # Don't reveal if user exists or not for security
        return {"detail": "Verification email sent if user exists"}
    
    # Create verification token
    token = await create_verification_token(db, email)
    
    # In a real application, you would send an email here
    # For now, just return the token (in production, remove this and use proper email sending)
    return {"detail": "Verification email sent", "token": token.token}

# Verify email with token
@auth_router.post("/verify-email")
async def verify_email_with_token(verification_data: EmailVerificationRequest, db: DBSession):
    success = await verify_email(db, verification_data.email, verification_data.token)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification token"
        )
    return {"detail": "Email successfully verified"}