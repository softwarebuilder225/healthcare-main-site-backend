import logging
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Follow
from common.sqlalchemy_models.social.enums import EntityType
from common.utils.utils_user_details import _check_users_exist, _check_orgs_exist

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class FollowCreateRequest(BaseModel):
    """Request model for creating a follow relationship"""
    following_type: EntityType = Field(..., description="Type of entity being followed (USER or ORG)")
    following_id: int = Field(..., description="ID of the entity being followed")
    
    # Server-side fields (populated from user_context, not from request body)
    follower_type: EntityType = Field(default=None, description="Type of entity that is following (derived from user_context)")
    follower_id: int = Field(default=None, description="ID of the entity that is following (derived from user_context)")
    
    @field_validator('following_type')
    @classmethod
    def validate_entity_type(cls, v):
        if v not in [EntityType.USER, EntityType.ORG]:
            raise ValueError("Entity type must be USER or ORG")
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "following_type": "ORG",
                "following_id": 456
            }
        }
    }


async def handler(request: FollowCreateRequest, db: DBSession):
    """
    Create a follow relationship between two entities.
    
    Logic:
    - Check not following self (no DB needed)
    - Check not already following (lightweight query)
    - Validate both entities exist (optimized query)
    - Create follow record
    - Return created relationship with details
    """
    try:
        # Check 1 - if user is trying to follow themselves
        if (request.follower_type == request.following_type and 
            request.follower_id == request.following_id):
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Cannot follow yourself",
                data=None
            )
        
        # Check 2 - if already following
        existing_follow_query = select(Follow).where(
            and_(
                Follow.follower_user_id == (request.follower_id if request.follower_type == EntityType.USER else None),
                Follow.follower_org_id == (request.follower_id if request.follower_type == EntityType.ORG else None),
                Follow.following_user_id == (request.following_id if request.following_type == EntityType.USER else None),
                Follow.following_org_id == (request.following_id if request.following_type == EntityType.ORG else None)
            )
        )
        existing_result = await db.execute(existing_follow_query)
        existing_follow = existing_result.scalar_one_or_none()
        
        if existing_follow:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Already following this entity",
                data=None
            )
        
        # Validate entities exist
        # Optimization: If both are same type, check existence in single query
        if request.follower_type == request.following_type:
            if request.follower_type == EntityType.USER:
                existing_user_ids = await _check_users_exist(db, [request.follower_id, request.following_id])
                
                if request.follower_id not in existing_user_ids:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Follower user with ID {request.follower_id} not found",
                        data=None
                    )
                if request.following_id not in existing_user_ids:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Following user with ID {request.following_id} not found",
                        data=None
                    )
            
            else:  # Both ORGANIZATION
                existing_org_ids = await _check_orgs_exist(db, [request.follower_id, request.following_id])
                
                if request.follower_id not in existing_org_ids:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Follower organization with ID {request.follower_id} not found",
                        data=None
                    )
                if request.following_id not in existing_org_ids:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Following organization with ID {request.following_id} not found",
                        data=None
                    )
        
        else:
            # Different types - check existence separately
            if request.follower_type == EntityType.USER:
                existing_user_ids = await _check_users_exist(db, [request.follower_id])
                
                if request.follower_id not in existing_user_ids:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Follower user with ID {request.follower_id} not found",
                        data=None
                    )
            else:  # ORGANIZATION
                existing_org_ids = await _check_orgs_exist(db, [request.follower_id])
                
                if request.follower_id not in existing_org_ids:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Follower organization with ID {request.follower_id} not found",
                        data=None
                    )
            
            if request.following_type == EntityType.USER:
                existing_user_ids = await _check_users_exist(db, [request.following_id])
                
                if request.following_id not in existing_user_ids:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Following user with ID {request.following_id} not found",
                        data=None
                    )
            else:  # ORGANIZATION
                existing_org_ids = await _check_orgs_exist(db, [request.following_id])
                
                if request.following_id not in existing_org_ids:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Following organization with ID {request.following_id} not found",
                        data=None
                    )
        
        # Create follow record
        new_follow = Follow(
            follower_user_id=request.follower_id if request.follower_type == EntityType.USER else None,
            follower_org_id=request.follower_id if request.follower_type == EntityType.ORG else None,
            following_user_id=request.following_id if request.following_type == EntityType.USER else None,
            following_org_id=request.following_id if request.following_type == EntityType.ORG else None
        )
        
        db.add(new_follow)
        await db.commit()
        
        logger.info(f"Follow relationship created: {request.follower_type.value}:{request.follower_id} -> {request.following_type.value}:{request.following_id}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Successful",
            data=None
        )
        
    except Exception as e:
        logger.error(f"Error creating follow relationship: {str(e)}")
        await db.rollback()
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error creating follow relationship: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test case: User following an organization
    request = FollowCreateRequest(
        follower_type=EntityType.USER,
        follower_id=1,
        following_type=EntityType.ORG,
        following_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
