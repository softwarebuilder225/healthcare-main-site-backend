import logging
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, and_, delete

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Follow
from common.sqlalchemy_models.social.enums import EntityType

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class UnfollowRequest(BaseModel):
    """Request model for removing a follow relationship"""
    following_type: EntityType = Field(..., description="Type of entity being unfollowed (USER or ORG)")
    following_id: int = Field(..., description="ID of the entity being unfollowed")
    
    # Server-side fields (populated from user_context, not from request body)
    follower_type: EntityType = Field(default=None, description="Type of entity that is unfollowing (derived from user_context)")
    follower_id: int = Field(default=None, description="ID of the entity that is unfollowing (derived from user_context)")
    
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


async def handler(request: UnfollowRequest, db: DBSession):
    """
    Remove a follow relationship between two entities.
    
    Logic:
    - Find the follow relationship
    - Delete it if exists
    - Return success (idempotent - no error if not following)
    """
    try:
        # Delete the follow relationship if it exists
        delete_stmt = delete(Follow).where(
            and_(
                Follow.follower_user_id == (request.follower_id if request.follower_type == EntityType.USER else None),
                Follow.follower_org_id == (request.follower_id if request.follower_type == EntityType.ORG else None),
                Follow.following_user_id == (request.following_id if request.following_type == EntityType.USER else None),
                Follow.following_org_id == (request.following_id if request.following_type == EntityType.ORG else None)
            )
        )
        
        result = await db.execute(delete_stmt)
        await db.commit()
        
        if result.rowcount > 0:
            logger.info(f"Follow relationship removed: {request.follower_type.value}:{request.follower_id} -> {request.following_type.value}:{request.following_id}")
        else:
            logger.info(f"No follow relationship found to remove: {request.follower_type.value}:{request.follower_id} -> {request.following_type.value}:{request.following_id}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Successful",
            data=None
        )
        
    except Exception as e:
        logger.error(f"Error removing follow relationship: {str(e)}")
        await db.rollback()
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error removing follow relationship: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test case: User unfollowing an organization
    request = UnfollowRequest(
        follower_type=EntityType.USER,
        follower_id=1,
        following_type=EntityType.ORG,
        following_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
