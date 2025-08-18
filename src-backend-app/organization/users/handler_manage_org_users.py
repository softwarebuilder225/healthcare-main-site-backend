import logging

from fastapi                                import HTTPException, status
from pydantic                               import BaseModel, Field, EmailStr
from passlib.context                        import CryptContext

from sqlalchemy.future                      import select
from sqlalchemy.exc                         import SQLAlchemyError, IntegrityError
from sqlalchemy                             import and_, or_, update, delete

from common.db.dependencies                 import DBSession
from common.models.api_models               import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org      import Organization, OrganizationMember, OrgType, OrganizationRoleType
from common.sqlalchemy_models.user.user     import User
from common.utils.util_user_permissions     import check_org_admin_status
from common.auth.auth_service               import get_user_by_email, create_verification_token
from common.auth.email_service              import EmailService

# Add this near the top with other imports and setup
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# Set up logging
logger = logging.getLogger(__name__)

# Define request models
class AddUserToOrgForm(BaseModel):
    """Add user to organization request model"""
    org_id      : int = Field(..., description="Organization ID")
    name        : str = Field(..., description="User's full name")
    email       : EmailStr = Field(..., description="User's email address")
    role        : OrganizationRoleType = Field(OrganizationRoleType.MEMBER, description="Role in the organization")
    
    # Added by system, not from request
    user_id     : int = Field(None, description="ID of user adding the member - Added by system")
    
    model_config = {
        "use_enum_values": False,
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "email": "newuser@example.com",
                "role": "member"
            }
        }
    }

class UpdateUserRoleForm(BaseModel):
    """Update user role in organization request model"""
    role: OrganizationRoleType = Field(..., description="New role to assign to the user")
    
    # Added by system, not from request
    org_id          : int = Field(..., description="Organization ID - Added by system")
    target_user_id  : int = Field(..., description="ID of user whose role is being updated - Added by system")
    user_id         : int = Field(..., description="ID of user making the update - Added by system")
    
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
    org_id          : int = Field(..., description="Organization ID")
    target_user_id  : int = Field(..., description="ID of user to remove from organization")
    user_id         : int = Field(..., description="ID of user performing the removal - Added by system")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "target_user_id": 2
            }
        }
    }

async def handler_add_user(data: AddUserToOrgForm, db: DBSession):
    """
    Add a user to an organization. If the user doesn't exist, create them automatically.
    Only organization admins can add users.
    """
    try:
        user_id     = data.user_id
        org_id      = data.org_id
        fullname    = data.name
        user_email  = data.email.lower()

        # Check if organization exists
        org_query = select(Organization).where(Organization.id == org_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with ID {org_id} not found"
            )
        # SECURITY RULE: No one can create Kitsa superadmins
        if org.org_type == OrgType.KITSA and data.role == OrganizationRoleType.SUPERADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot create Kitsa superadmin users. This role is restricted and cannot be assigned by anyone."
            )
        # SECURITY RULE: For any Kitsa organization operations, no one can assign superadmin role
        if data.role == OrganizationRoleType.SUPERADMIN and org.org_type == OrgType.KITSA:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot assign Kitsa superadmin role. This role is permanently restricted."
            )        
        # Check permissions
        is_admin, is_superadmin = await check_org_admin_status(user_id, org_id, db)
        if not (is_admin or is_superadmin):
            raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You don't have permission to add users to this organization"
           )

        # Find the user by email using standardized function
        user = await get_user_by_email(db, email=user_email)
        
        # If user doesn't exist, send verification email to create this user
        if not user:
            try:
                email_service = EmailService()
                token = await create_verification_token(db, user_email, {"name": fullname, "org_id": org.id, "role": data.role.value, "created_by": user_id})
                email_service.send_verification_email(user_email, token.token, True)
                logger.info(f"Verification email sent to {user_email}")
                return StandardResponse(
                    status=ResponseStatus.SUCCESS,
                    message="Verification email sent. Please verify your email to complete registration.",
                    data={
                        "email": user_email,
                        "expires_in": "24 hours"  # Or calculate from token settings
                    }
                )

            except Exception as e:
                logger.error(f"Failed to send verification email to user {user_email}: {e}")
                return StandardResponse(
                    status=ResponseStatus.SUCCESS,
                    message="Registration initiated, but there was an issue sending the verification email. Please contact support.",
                    data={
                        "email": user_email,
                        "expires_in": "24 hours",
                        "email_status": "delivery_failed"
                    }
                )
        
        # For existing users, check if they have verified their email
        if not user.is_email_verified:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"User {data.email} has not completed email verification. They must verify their email before being added to organizations."
            )
        
        # Check if user is already a member
        existing_member_query = select(OrganizationMember).where(
            and_(
                OrganizationMember.org_id == org_id,
                OrganizationMember.user_id == user.id
            )
        )
        existing_member_result = await db.execute(existing_member_query)
        existing_member = existing_member_result.scalars().first()
        
        if existing_member:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="User is already a member of this organization",
                data={
                    "user_id": user.id,
                    "email": user.email,
                    "org_id": org_id,
                    "role": data.role.value
                }
            )
        
        # Add user to organization
        new_member = OrganizationMember(
            org_id  = org_id,
            user_id = user.id,
            role    = data.role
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
        user_id         = data.user_id
        org_id          = data.org_id
        target_user_id  = data.target_user_id

        # Check if organization exists
        org_query   = select(Organization).where(Organization.id == org_id)
        org_result  = await db.execute(org_query)
        org         = org_result.scalars().first()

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
        is_admin, is_superadmin = await check_org_admin_status(user_id, org_id, db)

        if not (is_admin or is_superadmin):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to update user roles in this organization"
            )

        # SECURITY RULE: NO ONE can modify superadmin roles (including themselves)
        if target_member.role == OrganizationRoleType.SUPERADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot modify superadmin roles. This role is protected and cannot be changed by anyone, including other superadmins."
            )
        
        # SECURITY RULE: NO ONE can assign superadmin role (including existing superadmins)
        if data.role == OrganizationRoleType.SUPERADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot assign superadmin role. This role is permanently restricted and cannot be assigned by anyone."
            )
        
        # SECURITY RULE: Org admin cannot update other org admins
        if target_member.role == OrganizationRoleType.ADMIN and is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Org admins cannot update other org admins."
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
        user_id         = data.user_id
        target_user_id  = data.target_user_id
        org_id          = data.org_id
        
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
                detail="User is not a member of this organization"
            )
        
        # SECURITY RULE: No one can delete Kitsa superadmins
        if org.org_type == OrgType.KITSA and target_member.role == OrganizationRoleType.SUPERADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot remove Kitsa superadmin users. This role is protected."
            )
        
        # Check permissions
        is_admin, is_superadmin = await check_org_admin_status(user_id, org_id, db)
        if not (is_admin or is_superadmin):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to remove users from this organization"
            )
        # ADDITIONAL RULE: Org superadmins cannot remove other org superadmins
        if target_member.role == OrganizationRoleType.SUPERADMIN and is_superadmin and user_id != target_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Superadmins cannot remove other superadmins from the organization"
            )
        
        # Prevent self-removal for superadmins (optional but recommended)
        if target_member.role == OrganizationRoleType.SUPERADMIN and user_id == target_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Superadmins cannot remove themselves from the organization"
            )

        # SECURITY RULE: Org admin cannot remove other org admins
        if target_member.role == OrganizationRoleType.ADMIN and is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Org admins cannot remove other org admins."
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

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    add_user_request = AddUserToOrgForm(
        org_id=1,
        user_id=5,
        email='rohit.banga@gmail.com',
        role='superadmin'
    )
    
    # result = test_handler(handler_add_user, add_user_request, stage='dev')
    # print(result)

    update_role_request = UpdateUserRoleForm(
        org_id=1,
        target_user_id=1,
        user_id=5,
        role='admin'
    )
    
    # result = test_handler(handler_update_user_role, update_role_request, stage='dev')
    # print(result)

    remove_user_request = RemoveUserFromOrgForm(
        org_id=1,
        target_user_id=1,
        user_id=1
    )
    result = test_handler(handler_remove_user, remove_user_request, stage='dev')
    print(result)