# app/auth/auth_service.py
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_
from sqlalchemy.future import select
import secrets
from datetime import datetime, timedelta
from typing import Optional

from common.models.user import User, Account, Session as UserSession, VerificationToken


async def get_user_by_email(db: AsyncSession, email: str) -> Optional[User]:
    """Retrieve a user by email address asynchronously"""
    result = await db.execute(select(User).filter(User.email == email))
    return result.scalars().first()


async def get_user_by_id(db: AsyncSession, user_id: int) -> Optional[User]:
    """Retrieve a user by ID asynchronously"""
    result = await db.execute(select(User).filter(User.id == user_id))
    return result.scalars().first()


async def create_user(
    db: AsyncSession, 
    email: str, 
    password: Optional[str] = None, 
    name: Optional[str] = None,
    image: Optional[str] = None,
    email_verified: Optional[datetime] = None
) -> User:
    """Create a new user asynchronously"""
    db_user = User(
        email=email,
        password=password,
        name=name,
        image=image,
        email_verified=email_verified
    )
    db.add(db_user)
    await db.commit()
    await db.refresh(db_user)
    return db_user


async def authenticate_user(db: AsyncSession, email: str, password: str, pwd_context) -> Optional[User]:
    """Verify email/password combination asynchronously"""
    user = await get_user_by_email(db, email)
    if not user or not user.password:
        return None
    if not pwd_context.verify(password, user.password):
        return None
    return user


async def get_user_accounts(db: AsyncSession, user_id: int):
    """Get all OAuth accounts linked to a user asynchronously"""
    result = await db.execute(select(Account).filter(Account.user_id == user_id))
    return result.scalars().all()


async def get_account_by_provider(db: AsyncSession, user_id: int, provider: str):
    """Get specific OAuth account by provider asynchronously"""
    result = await db.execute(
        select(Account).filter(
            and_(Account.user_id == user_id, Account.provider == provider)
        )
    )
    return result.scalars().first()


async def link_oauth_account(
    db: AsyncSession,
    user_id: int,
    provider: str,
    provider_account_id: str,
    type: str,
    refresh_token: Optional[str] = None,
    access_token: Optional[str] = None,
    expires_at: Optional[int] = None,
    token_type: Optional[str] = None,
    scope: Optional[str] = None,
    id_token: Optional[str] = None,
    session_state: Optional[str] = None
) -> Account:
    """Link an OAuth account to a user asynchronously"""
    # Check if account already exists
    result = await db.execute(
        select(Account).filter(
            and_(
                Account.provider == provider,
                Account.provider_account_id == provider_account_id
            )
        )
    )
    existing_account = result.scalars().first()
    
    if existing_account:
        # Update existing account
        existing_account.user_id = user_id
        existing_account.refresh_token = refresh_token
        existing_account.access_token = access_token
        existing_account.expires_at = expires_at
        existing_account.token_type = token_type
        existing_account.scope = scope
        existing_account.id_token = id_token
        existing_account.session_state = session_state
        existing_account.updated_at = datetime.utcnow()
        
        await db.commit()
        await db.refresh(existing_account)
        return existing_account
    
    # Create new account
    new_account = Account(
        user_id=user_id,
        type=type,
        provider=provider,
        provider_account_id=provider_account_id,
        refresh_token=refresh_token,
        access_token=access_token,
        expires_at=expires_at,
        token_type=token_type,
        scope=scope,
        id_token=id_token,
        session_state=session_state
    )
    
    db.add(new_account)
    await db.commit()
    await db.refresh(new_account)
    return new_account


async def create_session(
    db: AsyncSession,
    user_id: int,
    session_token: str,
    expires: datetime
) -> UserSession:
    """Create a new session for a user asynchronously"""
    db_session = UserSession(
        user_id=user_id,
        session_token=session_token,
        expires=expires
    )
    db.add(db_session)
    await db.commit()
    await db.refresh(db_session)
    return db_session


async def get_session(db: AsyncSession, session_token: str) -> Optional[UserSession]:
    """Get a session by token asynchronously"""
    result = await db.execute(
        select(UserSession).filter(
            and_(
                UserSession.session_token == session_token,
                UserSession.expires > datetime.utcnow()
            )
        )
    )
    return result.scalars().first()


async def verify_session(db: AsyncSession, session_token: str) -> Optional[UserSession]:
    """Verify a session is valid asynchronously"""
    session = await get_session(db, session_token)
    if not session or session.expires < datetime.utcnow():
        return None
    return session


async def revoke_session(db: AsyncSession, session_token: str) -> bool:
    """Revoke/delete a session asynchronously"""
    result = await db.execute(
        select(UserSession).filter(UserSession.session_token == session_token)
    )
    session = result.scalars().first()
    if not session:
        return False
    
    await db.delete(session)
    await db.commit()
    return True


async def create_verification_token(db: AsyncSession, email: str) -> VerificationToken:
    """Create a new email verification token asynchronously"""
    # Delete any existing tokens for this email
    result = await db.execute(
        select(VerificationToken).filter(VerificationToken.identifier == email)
    )
    existing_tokens = result.scalars().all()
    for token in existing_tokens:
        await db.delete(token)
    
    # Create new token
    token = secrets.token_urlsafe(32)
    expires = datetime.utcnow() + timedelta(hours=24)
    
    db_token = VerificationToken(
        identifier=email,
        token=token,
        expires=expires
    )
    
    db.add(db_token)
    await db.commit()
    await db.refresh(db_token)
    return db_token


async def verify_email(db: AsyncSession, email: str, token: str) -> bool:
    """Verify an email with a token asynchronously"""
    # Find the verification token
    result = await db.execute(
        select(VerificationToken).filter(
            and_(
                VerificationToken.identifier == email,
                VerificationToken.token == token,
                VerificationToken.expires > datetime.utcnow()
            )
        )
    )
    verification = result.scalars().first()
    
    if not verification:
        return False
    
    # Update user's email_verified status
    user = await get_user_by_email(db, email)
    if not user:
        return False
    
    user.email_verified = datetime.utcnow()
    await db.commit()
    
    # Delete the verification token
    await db.delete(verification)
    await db.commit()
    
    return True