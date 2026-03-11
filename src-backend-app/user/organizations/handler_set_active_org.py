import secrets
import logging
from fastapi import HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, update, func
from sqlalchemy.dialects.postgresql import insert as sa_insert
from typing import Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrganizationRoleType, OrganizationContact, AdminActiveOrg
from common.sqlalchemy_models.user.user import User
from common.auth.jwt_utils import create_token_pair, set_auth_cookies
from common.utils.config_settings import get_settings
from common.utils.util_user_permissions import check_kitsa_admin_status

# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class SetActiveOrgForm(BaseModel):
    """Set active organization request model"""
    user_id: Optional[int] = None
    org_id: Optional[int] = None
    device_fingerprint: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None

async def handler(data: SetActiveOrgForm, db: DBSession):
    """
    Set a user's active organization.
    If org_id is None, deactivate the currently active organization.
    User can only set active organization to one they are a member of.
    """
    try:
        settings = get_settings()
        # Extract session information from form data
        device_fingerprint = data.device_fingerprint
        ip_address = data.ip_address
        user_agent = data.user_agent
        
        user_id = data.user_id
        org_id = data.org_id
        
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
            is_admin, is_superadmin = await check_kitsa_admin_status(user_id, db)

            if is_admin or is_superadmin:
                # Kitsa admin: upsert admin_active_org with org_id=NULL so that on the next
                # login the row still signals "admin" and get_user_active_org_data returns
                # no-org (rather than falling through to OrganizationMember and landing on
                # the Kitsa org).
                upsert_null_query = (
                    sa_insert(AdminActiveOrg)
                    .values(user_id=user_id, org_id=None)
                    .on_conflict_do_update(
                        index_elements=['user_id'],
                        set_={"org_id": None, "updated_at": func.now()}
                    )
                )
                await db.execute(upsert_null_query)
            else:
                # Regular user: deactivate their OrganizationMember.is_active flag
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
                # Issue new JWT token pair without active org info
                token_data = {
                    "sub": str(user_id),
                    "email": user.email,
                    "active_org_id": None,  # No active org
                    "role": None,  # No role when no active org
                    "org_type": None,  # No org type when no active org
                    "apps": []  # No apps when no active org
                }
                
                new_access_token, refresh_token, access_expires, refresh_expires = await create_token_pair(
                    data=token_data,
                    db=db,
                    device_fingerprint=device_fingerprint,
                    ip_address=ip_address,
                    user_agent=user_agent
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

            response = JSONResponse(
                content=StandardResponse(
                    status=ResponseStatus.SUCCESS,
                    message="Active organization deactivated successfully",
                    data={
                        "user_id": user_id,
                        "org_uq_id": "no-org",
                        "id": None,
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
                ).model_dump()
            )
            set_auth_cookies(response, new_access_token, refresh_token, access_expires, refresh_expires)
            return response

        # Check if organization exists and load contact info
        org_query = select(Organization, OrganizationContact).outerjoin(
            OrganizationContact,
            Organization.id == OrganizationContact.org_id
        ).where(Organization.id == org_id)
        org_result = await db.execute(org_query)
        result_row = org_result.first()
        
        if not result_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with ID {org_id} not found"
            )
        
        org, org_contact = result_row
        
        # Check if user is a member of the organization
        membership_query = select(OrganizationMember).where(
            and_(
                OrganizationMember.user_id == user_id,
                OrganizationMember.org_id == org_id
            )
        )
        membership_result = await db.execute(membership_query)
        membership = membership_result.scalars().first()

        # If not a member, allow Kitsa admin/superadmin to switch to any org
        is_admin_override = False
        if not membership:
            is_admin, is_superadmin = await check_kitsa_admin_status(user_id, db)
            if not (is_admin or is_superadmin):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"You are not a member of the organization with ID {org_id}"
                )
            is_admin_override = True

        if is_admin_override:
            # Upsert admin_active_org — never touch OrganizationMember for admin overrides
            upsert_query = (
                sa_insert(AdminActiveOrg)
                .values(user_id=user_id, org_id=org_id)
                .on_conflict_do_update(
                    index_elements=['user_id'],
                    set_={"org_id": org_id, "updated_at": func.now()}
                )
            )
            await db.execute(upsert_query)
            await db.commit()
        else:
            # Regular member: reset all memberships then activate the target one
            reset_query = update(OrganizationMember).where(
                OrganizationMember.user_id == user_id
            ).values(is_active=False)
            await db.execute(reset_query)

            set_active_query = update(OrganizationMember).where(
                and_(
                    OrganizationMember.user_id == user_id,
                    OrganizationMember.org_id == org_id
                )
            ).values(is_active=True)
            await db.execute(set_active_query)
            await db.commit()

        # Create new tokens with updated org context
        if is_admin_override:
            token_data = {
                "sub": str(user_id),
                "email": user.email,
                "active_org_id": org_id,
                "role": OrganizationRoleType.ADMIN.value,
                "org_type": org.org_type.value,
                "apps": []
            }
        else:
            # Let create_token_pair fetch the org data automatically for regular membership
            token_data = {
                "sub": str(user_id),
                "email": user.email
            }

        new_access_token, refresh_token, access_expires, refresh_expires = await create_token_pair(
            data=token_data,
            db=db,
            device_fingerprint=device_fingerprint,
            ip_address=ip_address,
            user_agent=user_agent
        )

        # Determine role for the response
        role_value = OrganizationRoleType.ADMIN.value if is_admin_override else membership.role.value
        
        response = JSONResponse(
                content=StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Active organization set successfully",
                data={
                    "user_id": user_id,
                    "org_uq_id": org.org_uq_id,
                    "profile_id": org.profile_id,
                    "id": org_id,
                    "name": org.name,
                    "org_type": org.org_type.value,
                    "description": org.description,
                    "website": org_contact.website_url if org_contact else None,
                    "logo_url": (
                        settings.s3_key_to_datastore_url(org.profile_photo_thumbnail_url)
                        if getattr(org, 'profile_photo_thumbnail_url', None) else org.logo_url
                    ),
                    "address": {
                        "address1": org.address1,
                        "address2": org.address2,
                        "city": org.city,
                        "state": org.state,
                        "postal_code": org.postal_code,
                        "country": org.country
                    },
                    "contact": {
                        "phone": org_contact.phone if org_contact else None,
                        "email": org_contact.email if org_contact else None
                    },
                    "role": role_value,
                    # Return new token so frontend can update it immediately
                    "access_token": new_access_token,
                    "refresh_token": refresh_token,
                    "expires_at": int(access_expires.timestamp()),
                    "refresh_expires_at": int(refresh_expires.timestamp()),
                    "device_fingerprint": device_fingerprint
                }
            ).model_dump()
        )
        set_auth_cookies(response, new_access_token, refresh_token, access_expires, refresh_expires)

        return response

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
    
    # # Test deactivating active organization
    # profile_data_deactivate = SetActiveOrgForm(
    #     user_id=1,
    #     org_id=None  # Deactivate active organization
    # )
    # result = test_handler(handler, profile_data_deactivate, stage='dev')
    # print("Deactivate result:", result)
    
    # Test setting active organization
    profile_data_activate = SetActiveOrgForm(
        user_id=1,
        org_id=5  # Example organization ID
    )
    result = test_handler(handler, profile_data_activate, stage='dev')
    print("Activate result:", result)