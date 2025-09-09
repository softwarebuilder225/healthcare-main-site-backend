import secrets
import logging
from fastapi import HTTPException, status
from pydantic import BaseModel
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, update
from typing import Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrganizationRoleType
from common.sqlalchemy_models.user.user import User
from common.auth.jwt_utils import create_token_pair

# Set up logging
logger = logging.getLogger(__name__)

async def _invalidate_old_sessions(db: DBSession, user_id: int, reason: str = "org_switch"):
    """
    Mark all active sessions for a user as inactive when switching organizations.
    This ensures proper session lifecycle management.
    """
    try:
        from common.sqlalchemy_models.user.auth_tokens import TokenSession
        from datetime import datetime, timezone
        
        # Mark all active sessions as inactive
        update_query = update(TokenSession).where(
            and_(
                TokenSession.user_id == user_id,
                TokenSession.is_active == "active"
            )
        ).values(
            is_active="inactive",
            revoked_at=datetime.now(timezone.utc),
            revoked_reason=reason,
            updated_at=datetime.now(timezone.utc)
        )
        
        result = await db.execute(update_query)
        sessions_invalidated = result.rowcount
        
        if sessions_invalidated > 0:
            logger.info(f"Invalidated {sessions_invalidated} active sessions for user {user_id} due to {reason}")
        
        return sessions_invalidated
        
    except Exception as e:
        logger.error(f"Failed to invalidate old sessions for user {user_id}: {str(e)}")
        return 0

# Define request model
class SetActiveOrgForm(BaseModel):
    """Set active organization request model"""
    org_id: Optional[int] = None  # Made optional to allow None
    user_id: int  # Added by system, not from request
    device_fingerprint: Optional[str] = None

async def handler(data: SetActiveOrgForm, db: DBSession):
    """
    Set a user's active organization.
    If org_id is None, deactivate the currently active organization.
    User can only set active organization to one they are a member of.
    """
    try:
        user_id             = data.user_id
        org_id              = data.org_id
        device_fingerprint  = data.device_fingerprint
        
        # Check if user exists
        user_query = select(User).where(User.id == user_id)
        user_result = await db.execute(user_query)
        user = user_result.scalars().first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {user_id} not found"
            )
        
        # Handle case where org_id is None - deactivate currently active organization
        if org_id is None:
            # Find currently active organization membership and deactivate it if found
            active_membership_query = select(OrganizationMember).where(
                and_(
                    OrganizationMember.user_id == user_id,
                    OrganizationMember.is_active == True
                )
            )
            active_membership_result = await db.execute(active_membership_query)
            active_membership = active_membership_result.scalars().first()
            
            if active_membership:
                deactivate_query = update(OrganizationMember).where(
                    and_(
                        OrganizationMember.user_id == user_id,
                        OrganizationMember.is_active == True
                    )
                ).values(is_active=False)
                
                await db.execute(deactivate_query)

            try:
                # Invalidate all old sessions before creating new tokens
                await _invalidate_old_sessions(db, user_id, "org_deactivation")
                
                # Issue new JWT token pair without active org info
                # Note: We use create_token_pair here (not just refresh_access_token) because
                # the user's organization context is changing, which affects their permissions.
                # This is a legitimate case for full token pair regeneration.
                token_data = {
                    "sub": str(user_id),
                    "email": user.email,
                    "active_org_id": None,  # No active org
                    "role": None,  # No role when no active org
                    "org_type": None  # No org type when no active org
                }
                
                
                new_access_token, refresh_token, access_expires, refresh_expires = await create_token_pair(
                    data=token_data,
                    db=db,
                    device_fingerprint=device_fingerprint
                )
                await db.commit() 
            except Exception as e:
                logger.error(f"Failed to create tokens during org deactivation: {str(e)}")
                await db.rollback()
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="Failed to deactivate active organization",
                    data={"error": str(e)}
                )

            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Active organization deactivated successfully",
                data={
                    "user_id": user_id,
                    "org_uq_id": "no-org",
                    "org_id": None,
                    "org_name": "No Organization",
                    "org_type": "no-org",
                    "role": "viewer", # Default role when no org is active
                    # Return new token so frontend can update it immediately
                    "access_token": new_access_token,
                    "refresh_token": refresh_token,
                    "expires_at": int(access_expires.timestamp()),
                    "refresh_expires_at": int(refresh_expires.timestamp()),
                    "device_fingerprint": device_fingerprint
                }
            )

        # Check if organization exists
        org_query = select(Organization).where(Organization.id == org_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with ID {org_id} not found"
            )
        
        # Check if user is a member of the organization
        membership_query = select(OrganizationMember).where(
            and_(
                OrganizationMember.user_id == user_id,
                OrganizationMember.org_id == org_id
            )
        )
        membership_result = await db.execute(membership_query)
        membership = membership_result.scalars().first()
        
        if not membership:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"You are not a member of the organization with ID {org_id}"
            )
        
        # Reset is_active flag for all user's organization memberships
        reset_query = update(OrganizationMember).where(
            OrganizationMember.user_id == user_id
        ).values(is_active=False)
        
        await db.execute(reset_query)
        
        # Set the new active organization
        set_active_query = update(OrganizationMember).where(
            and_(
                OrganizationMember.user_id == user_id,
                OrganizationMember.org_id == org_id
            )
        ).values(is_active=True)
        
        await db.execute(set_active_query)
        await db.commit()
        
        # Only invalidate current session tokens, not all user sessions
        # This prevents logging out other devices when switching organizations
        # We need the current request context to get the current token
        # For now, we'll create new tokens without invalidating old ones
        # In a production scenario, you'd want to get the current token JTI from request context
        
        # Issue new JWT token pair with updated org info
        # Note: We use create_token_pair here (not just refresh_access_token) because
        # the user's organization context is changing, which affects their permissions.
        # This is a legitimate case for full token pair regeneration.
        token_data = {
            "sub": str(user_id),
            "email": user.email,
            "active_org_id": org.id,
            "role": membership.role,
            "org_type": org.org_type
        }
        
        new_access_token, refresh_token, access_expires, refresh_expires = await create_token_pair(
            data=token_data,
            db=db,
            device_fingerprint=device_fingerprint
        )
        
        # Get user's role in the organization for the response
        role = membership.role
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Active organization set successfully",
            data={
                "user_id": user_id,
                "org_uq_id": org.org_uq_id,
                "org_id": org_id,
                "name": org.name,
                "org_type": org.org_type.value,
                "description": org.description,
                "website": org.website,
                "logo_url": org.logo_url,
                "address": {
                    "address1": org.address1,
                    "address2": org.address2,
                    "city": org.city,
                    "state": org.state,
                    "postal_code": org.postal_code,
                    "country": org.country
                },
                "contact": {
                    "phone": org.phone,
                    "email": org.email
                },
                "role": role.value,
                # Return new token so frontend can update it immediately
                "access_token": new_access_token,
                "refresh_token": refresh_token,
                "expires_at": int(access_expires.timestamp()),
                "refresh_expires_at": int(refresh_expires.timestamp()),
                "device_fingerprint": device_fingerprint
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error setting active organization: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while setting active organization"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error setting active organization: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while setting active organization"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test deactivating active organization
    profile_data_deactivate = SetActiveOrgForm(
        user_id=1,
        org_id=None  # Deactivate active organization
    )
    result = test_handler(handler, profile_data_deactivate, stage='dev')
    print("Deactivate result:", result)
    
    # Test setting active organization
    profile_data_activate = SetActiveOrgForm(
        user_id=1,
        org_id=1  # Example organization ID
    )
    result = test_handler(handler, profile_data_activate, stage='dev')
    print("Activate result:", result)