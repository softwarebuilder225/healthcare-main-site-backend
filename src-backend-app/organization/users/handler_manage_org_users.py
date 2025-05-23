import logging
import uuid
from fastapi import HTTPException, status
from pydantic import BaseModel, Field, EmailStr
from typing import Optional, Dict, Any
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from sqlalchemy import and_, or_, update, delete

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrgType, OrganizationRoleType
from common.sqlalchemy_models.user.user import User

# Set up logging
logger = logging.getLogger(__name__)

# Define request models
class AddUserToOrgForm(BaseModel):
    """Add user to organization request model"""
    email: EmailStr = Field(..., description="User's email address")
    role: OrganizationRoleType = Field(OrganizationRoleType.MEMBER, description="Role in the organization")
    
    # Added by system, not from request
    org_id: int = Field(None, description="Organization ID - Added by system")
    added_by_user_id: int = Field(None, description="ID of user adding the member - Added by system")
    
    model_config = {
        "use_enum_values": False,
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "email": "newuser@example.com",
                "role": "MEMBER"
            }
        }
    }


class UpdateUserRoleForm(BaseModel):
    """Update user role in organization request model"""
    role: OrganizationRoleType = Field(..., description="New role to assign to the user")
    
    # Added by system, not from request
    org_id: int = Field(None, description="Organization ID - Added by system")
    target_user_id: int = Field(None, description="ID of user whose role is being updated - Added by system")
    updated_by_user_id: int = Field(None, description="ID of user making the update - Added by system")
    
    model_config = {
        "use_enum_values": False,
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "role": "ADMIN"
            }
        }
    }


class RemoveUserFromOrgForm(BaseModel):
    """Remove user from organization request model"""
    org_id: int = Field(..., description="Organization ID")
    target_user_id: int = Field(..., description="ID of user to remove from organization")
    removed_by_user_id: int = Field(..., description="ID of user performing the removal - Added by system")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "org_id": 1,
                "target_user_id": 2
            }
        }
    }


async def check_permissions(user_id: int, org_id: int, db: DBSession, require_admin: bool = True):
    """
    Check if a user has permissions to manage organization users.
    Returns (has_permission, is_kitsa_admin, is_kitsa_superadmin).
    """
    has_permission = False
    is_kitsa_admin = False
    is_kitsa_superadmin = False
    
    # Case 1: Check if user is a Kitsa admin/superadmin
    kitsa_org_query = select(Organization).where(Organization.org_type == OrgType.KITSA)
    kitsa_result = await db.execute(kitsa_org_query)
    kitsa_org = kitsa_result.scalars().first()
    
    if kitsa_org:
        kitsa_admin_query = select(OrganizationMember).where(
            and_(
                OrganizationMember.org_id == kitsa_org.id,
                OrganizationMember.user_id == user_id
            )
        )
        kitsa_admin_result = await db.execute(kitsa_admin_query)
        kitsa_member = kitsa_admin_result.scalars().first()
        
        if kitsa_member:
            if kitsa_member.role == OrganizationRoleType.SUPERADMIN:
                has_permission = True
                is_kitsa_admin = True
                is_kitsa_superadmin = True
            elif kitsa_member.role == OrganizationRoleType.ADMIN:
                has_permission = True
                is_kitsa_admin = True
    
    # Case 2: Check if user is an admin of the specific organization
    if not has_permission and require_admin:
        org_admin_query = select(OrganizationMember).where(
            and_(
                OrganizationMember.org_id == org_id,
                OrganizationMember.user_id == user_id,
                OrganizationMember.role == OrganizationRoleType.ADMIN
            )
        )
        org_admin_result = await db.execute(org_admin_query)
        is_org_admin = org_admin_result.scalars().first()
        
        if is_org_admin:
            has_permission = True
    
    return has_permission, is_kitsa_admin, is_kitsa_superadmin


async def handler_add_user(data: AddUserToOrgForm, db: DBSession):
    """
    Add a user to an organization. If the user doesn't exist, create them.
    Only organization admins, Kitsa admins, or Kitsa superadmins can add users.
    """
    try:
        user_id = data.added_by_user_id
        org_id = data.org_id
        
        # Check if organization exists
        org_query = select(Organization).where(Organization.id == org_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with ID {org_id} not found"
            )
        
        # Check user permissions
        has_permission, is_kitsa_admin, is_kitsa_superadmin = await check_permissions(user_id, org_id, db)
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to add users to this organization. Organization admin or Kitsa admin/superadmin role required."
            )
        
        # If adding user as SUPERADMIN, ensure current user is SUPERADMIN
        if data.role == OrganizationRoleType.SUPERADMIN and not is_kitsa_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only Kitsa superadmins can add users as superadmins"
            )
        
        # Find the user by email
        user_query = select(User).where(User.email == data.email)
        user_result = await db.execute(user_query)
        user = user_result.scalars().first()
        
        # If user doesn't exist, create a new user record
        if not user:
            # Only create user if Kitsa admin/superadmin
            if not is_kitsa_admin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only Kitsa admins or superadmins can create new users. User not found with the given email."
                )
                
            # Create new user
            user = User(
                email=data.email,
                is_email_verified=False
            )
            db.add(user)
            await db.flush()  # Flush to get the new user ID
        
        # Check if user is already a member of the organization
        existing_member_query = select(OrganizationMember).where(
            and_(
                OrganizationMember.org_id == org_id,
                OrganizationMember.user_id == user.id
            )
        )
        existing_member_result = await db.execute(existing_member_query)
        existing_member = existing_member_result.scalars().first()
        
        if existing_member:
            # User is already a member, update their role if it's changed
            if existing_member.role != data.role:
                existing_member.role = data.role
                await db.commit()
                
                return StandardResponse(
                    status=ResponseStatus.SUCCESS,
                    message="User's role updated in the organization",
                    data={
                        "user_id": user.id,
                        "email": user.email,
                        "org_id": org_id,
                        "role": data.role.value
                    }
                )
            else:
                return StandardResponse(
                    status=ResponseStatus.SUCCESS,
                    message="User is already a member of the organization with the same role",
                    data={
                        "user_id": user.id,
                        "email": user.email,
                        "org_id": org_id,
                        "role": data.role.value
                    }
                )
        
        # Add user to organization
        new_member = OrganizationMember(
            org_id=org_id,
            user_id=user.id,
            role=data.role
        )
        
        db.add(new_member)
        await db.commit()
        
        # Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="User added to organization successfully",
            data={
                "user_id": user.id,
                "email": user.email,
                "org_id": org_id,
                "role": data.role.value
            }
        )
        
    except IntegrityError as e:
        await db.rollback()
        logger.error(f"Integrity error adding user to organization: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this organization"
        )
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error adding user to organization: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while adding user to organization"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error adding user to organization: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while adding user to organization"
        )


async def handler_update_user_role(data: UpdateUserRoleForm, db: DBSession):
    """
    Update a user's role within an organization.
    Only organization admins, Kitsa admins, or Kitsa superadmins can update roles.
    """
    try:
        user_id = data.updated_by_user_id
        target_user_id = data.target_user_id
        org_id = data.org_id
        
        # Check if organization exists
        org_query = select(Organization).where(Organization.id == org_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with ID {org_id} not found"
            )
        
        # Check if target user exists
        target_user_query = select(User).where(User.id == target_user_id)
        target_user_result = await db.execute(target_user_query)
        target_user = target_user_result.scalars().first()
        
        if not target_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {target_user_id} not found"
            )
        
        # Check target user membership
        target_member_query = select(OrganizationMember).where(
            and_(
                OrganizationMember.org_id == org_id,
                OrganizationMember.user_id == target_user_id
            )
        )
        target_member_result = await db.execute(target_member_query)
        target_member = target_member_result.scalars().first()
        
        if not target_member:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {target_user_id} is not a member of this organization"
            )
        
        # Check permissions
        has_permission, is_kitsa_admin, is_kitsa_superadmin = await check_permissions(user_id, org_id, db)
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to update user roles in this organization"
            )
        
        # Special cases:
        
        # Case 1: If trying to update a SUPERADMIN, only another SUPERADMIN can do it
        if target_member.role == OrganizationRoleType.SUPERADMIN and not is_kitsa_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only superadmins can update the role of a superadmin"
            )
        
        # Case 2: If trying to make someone a SUPERADMIN, only a SUPERADMIN can do it
        if data.role == OrganizationRoleType.SUPERADMIN and not is_kitsa_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only superadmins can assign the superadmin role"
            )
        
        # Case 3: Special handling for Kitsa organization
        if org.org_type == OrgType.KITSA:
            # If the target user is a superadmin, only another superadmin can update their role
            if target_member.role == OrganizationRoleType.SUPERADMIN and not is_kitsa_superadmin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only superadmins can update the role of a superadmin in Kitsa organization"
                )
                
            # If updating to superadmin in Kitsa org, must be a superadmin
            if data.role == OrganizationRoleType.SUPERADMIN and not is_kitsa_superadmin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only superadmins can assign the superadmin role in Kitsa organization"
                )
        
        # Update the user's role
        if target_member.role == data.role:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No change to user's role",
                data={
                    "user_id": target_user_id,
                    "org_id": org_id,
                    "role": data.role.value
                }
            )
        
        # Update role
        target_member.role = data.role
        await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="User role updated successfully",
            data={
                "user_id": target_user_id,
                "org_id": org_id,
                "role": data.role.value
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating user role: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating user role"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating user role: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while updating user role"
        )


async def handler_remove_user(data: RemoveUserFromOrgForm, db: DBSession):
    """
    Remove a user from an organization.
    Only organization admins, Kitsa admins, or Kitsa superadmins can remove users.
    """
    try:
        user_id = data.removed_by_user_id
        target_user_id = data.target_user_id
        org_id = data.org_id
        
        # Check if organization exists
        org_query = select(Organization).where(Organization.id == org_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with ID {org_id} not found"
            )
        
        # Check if target user exists
        target_user_query = select(User).where(User.id == target_user_id)
        target_user_result = await db.execute(target_user_query)
        target_user = target_user_result.scalars().first()
        
        if not target_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {target_user_id} not found"
            )
        
        # Check target user membership
        target_member_query = select(OrganizationMember).where(
            and_(
                OrganizationMember.org_id == org_id,
                OrganizationMember.user_id == target_user_id
            )
        )
        target_member_result = await db.execute(target_member_query)
        target_member = target_member_result.scalars().first()
        
        if not target_member:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {target_user_id} is not a member of this organization"
            )
        
        # Check permissions
        has_permission, is_kitsa_admin, is_kitsa_superadmin = await check_permissions(user_id, org_id, db)
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to remove users from this organization"
            )
        
        # Special case: If target is a superadmin, only another superadmin can remove them
        if target_member.role == OrganizationRoleType.SUPERADMIN and not is_kitsa_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only superadmins can remove superadmins from an organization"
            )
        
        # Special case: Can't remove yourself from Kitsa organization
        if org.org_type == OrgType.KITSA and user_id == target_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot remove yourself from the Kitsa organization"
            )
        
        # Delete the membership
        delete_stmt = delete(OrganizationMember).where(
            and_(
                OrganizationMember.org_id == org_id,
                OrganizationMember.user_id == target_user_id
            )
        )
        await db.execute(delete_stmt)
        await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="User removed from organization successfully",
            data={
                "user_id": target_user_id,
                "org_id": org_id
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error removing user from organization: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while removing user from organization"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error removing user from organization: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while removing user from organization"
        )