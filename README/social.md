# Clinical Trial Network Feed Implementation Guide

## Implementation Status

### ✅ Foundation (Completed)
- User authentication and registration
- Organization management
- User profile management
- Organization profiles

---

## Phase 1: Following System

### Database Schema (Implemented)
**Table**: `social.follows`  
**SQLAlchemy Model**: `Follow` in `social_media.py`

**Fields**:
- `id`: BigInteger (Primary Key)
- `follower_user_id`: BigInteger (FK to users.users.id) - NULL if follower is org
- `follower_org_id`: BigInteger (FK to users.organizations.id) - NULL if follower is user
- `following_user_id`: BigInteger (FK to users.users.id) - NULL if following is org
- `following_org_id`: BigInteger (FK to users.organizations.id) - NULL if following is user
- `created_at`: DateTime (auto)
- `updated_at`: DateTime (auto)

**Constraints**:
- Unique constraint on (follower_user_id, follower_org_id, following_user_id, following_org_id)
- Exactly one follower ID must be set (user OR org)
- Exactly one following ID must be set (user OR org)

### 1.1 Follow Management

#### ✅ POST `/api/social/follow`
**Handler**: `handler_social_follow_create.py`  
**Body**: `{follower_type: EntityType, follower_id: int, following_type: EntityType, following_id: int}`  
**Purpose**: Create follow relationship  

**Implemented Logic**:
- Validates both follower and following entities exist (queries User/Organization tables)
- Prevents self-following
- Checks for existing follow relationship
- Creates follow record with proper NULL handling for user/org IDs
- Returns complete relationship details including entity names
- Proper error handling with database rollback

**Models Used**:
- Request: `FollowCreateRequest` with EntityType enum validation
- Response: `FollowResponse` with id, types, ids, names, created_at

**Note**: Currently does NOT increment follower_count (denormalized counter) - to be added if needed  
**Note**: Cache invalidation handled at route level, not in handler  
**Note**: Notifications to be implemented separately

#### DELETE `/api/social/unfollow`
**Handler**: `handler_social_unfollow.py` (To Implement)  
**Body**: `{follower_type, follower_id, following_type, following_id}`  
**Purpose**: Remove follow relationship  

**Logic**:
- Verify follow relationship exists
- Delete follow record
- Return success confirmation

#### GET `/api/social/following`
**Handler**: `handler_social_list_following.py` (To Implement)  
**Query Params**: `follower_type, follower_id, entity_type (all/user/organization), page, limit`  
**Purpose**: Get list of entities that follower is following  

**Logic**:
- Query follows table where follower matches
- Filter by following entity type if specified
- Join with users/organizations for entity details
- Return paginated list with StandardResponse + PaginationMeta

**Response Structure**:
```python
{
  "status": "success",
  "message": "...",
  "data": {
    "items": [
      {
        "follow_id": int,
        "entity_type": "USER" | "ORGANIZATION",
        "entity_id": int,
        "entity_name": str,
        "entity_profile_id": str,
        "entity_profile_photo_url": str | None,
        "followed_at": str (ISO format)
      }
    ]
  },
  "pagination": {
    "page": int,
    "limit": int,
    "total": int,
    "total_pages": int
  }
}
```

#### GET `/api/social/followers`
**Handler**: `handler_social_list_followers.py` (To Implement)  
**Query Params**: `following_type, following_id, entity_type (all/user/organization), page, limit`  
**Purpose**: Get list of entities following the specified entity  

**Logic**:
- Query follows where following matches
- Filter by follower entity type if specified
- Join with follower entity details
- Return paginated list

**Response Structure**: Same as `/following` endpoint

---

## Phase 2: Content Creation

### Database Schema (Implemented)

**Table**: `social.posts`  
**SQLAlchemy Model**: `Post` in `social_media.py`

**Fields**:
- `id`: BigInteger (Primary Key)
- `user_id`: BigInteger (FK to users.users.id) - always set (who posted)
- `organization_id`: BigInteger (FK to users.organizations.id) - NULL = personal post, NOT NULL = org post
- `parent_post_id`: BigInteger (FK to social.posts.id) - for reposts
- `content`: Text
- `post_type`: Enum (UPDATE, REPOST, ARTICLE, etc.)
- `visibility`: Enum (PUBLIC, PRIVATE, FOLLOWERS_ONLY)
- `tags`: Array of Strings
- `post_metadata`: JSONB
- `like_count`: Integer (denormalized)
- `comment_count`: Integer (denormalized)
- `repost_count`: Integer (denormalized)
- `view_count`: Integer (denormalized)
- `is_edited`: Boolean
- `edited_at`: DateTime
- `is_deleted`: Boolean
- `deleted_at`: DateTime
- `created_at`: DateTime (auto)
- `updated_at`: DateTime (auto)

**Relationships**:
- `media`: List[PostMedia]
- `likes`: List[Like]
- `comments`: List[Comment]

**Table**: `social.post_media`  
**SQLAlchemy Model**: `PostMedia` in `social_media.py`

**Fields**:
- `id`: BigInteger (Primary Key)
- `post_id`: BigInteger (FK to social.posts.id)
- `media_type`: String (image, video, document, pdf, protocol, icf, publication)
- `filename`: String
- `media_original_url`: String
- `media_thumbnail_url`: String
- `media_medium_url`: String
- `title`: String
- `description`: Text
- `alt_text`: String
- `media_order`: Integer
- `file_size`: BigInteger
- `mime_type`: String
- `width`: Integer
- `height`: Integer
- `duration`: Integer (for videos)

### 2.1 Post Management

#### POST `/api/social/posts/create`
**Handler**: (To Implement)  
**Body**: `{user_id, organization_id?, content, post_type, visibility, tags?, parent_post_id?, media[]?}`  
**Purpose**: Create new post  

**Logic**:
- Validate user exists
- If organization_id provided, validate org exists and user has permission
- Process and create post record
- Handle media attachments if provided
- Return created post with details

#### PUT `/api/social/posts/{post_id}`
**Handler**: (To Implement)  
**Purpose**: Edit existing post  

**Logic**:
- Verify ownership (user_id matches or user is org admin)
- Update content, set is_edited = true, edited_at = now()
- Return updated post

#### DELETE `/api/social/posts/{post_id}`
**Handler**: (To Implement)  
**Purpose**: Soft delete post  

**Logic**:
- Verify ownership or admin rights
- Set is_deleted = true, deleted_at = now()
- Don't actually delete (maintain audit trail)
- Return success

### 2.2 Media Upload

#### POST `/api/social/media/upload`
**Handler**: (To Implement)  
**Purpose**: Upload images/documents for posts  

**Logic**:
- Validate file type and size
- Upload to S3 with unique key
- Generate thumbnail/medium sizes for images
- Return URLs for inclusion in post media

---

## Phase 3: Feed System

### 3.1 Core Feed API

#### GET `/api/social/feed`
**Handler**: (To Implement)  
**Query Params**: `user_id, page, limit (default 20)`  
**Purpose**: Get user's personalized feed  

**Logic**:
```python
# Get list of followed users/orgs from social.follows table
# Query posts WHERE:
#   - (user_id IN followed_users AND organization_id IS NULL) OR
#   - (organization_id IN followed_orgs) OR
#   - (user_id = requesting_user)
# Filter is_deleted = false
# JOIN with User/Organization for poster details
# Add user_liked flag (check if user has liked each post)
# Order by created_at DESC
# Apply pagination (page, limit)
# Return with PaginationMeta
```

#### GET `/api/social/feed/organization/{org_id}`
**Handler**: (To Implement)  
**Purpose**: Get organization-specific feed  

**Logic**:
- Get posts where organization_id = org_id
- Filter is_deleted = false
- Return paginated list

---

## Phase 4: Engagement APIs

### Database Schema (Implemented)

**Table**: `social.likes`  
**SQLAlchemy Model**: `Like` in `social_media.py`

**Fields**:
- `id`: BigInteger (Primary Key)
- `user_id`: BigInteger (FK to users.users.id)
- `post_id`: BigInteger (FK to social.posts.id)
- `created_at`: DateTime (auto)
- `updated_at`: DateTime (auto)

**Constraints**:
- Unique constraint on (user_id, post_id)

**Table**: `social.comments`  
**SQLAlchemy Model**: `Comment` in `social_media.py`

**Fields**:
- `id`: BigInteger (Primary Key)
- `post_id`: BigInteger (FK to social.posts.id)
- `user_id`: BigInteger (FK to users.users.id)
- `parent_comment_id`: BigInteger (FK to social.comments.id) - for threading
- `content`: Text
- `like_count`: Integer (denormalized)
- `reply_count`: Integer (denormalized)
- `status`: Enum (ACTIVE, HIDDEN, FLAGGED)
- `is_edited`: Boolean
- `edited_at`: DateTime
- `is_deleted`: Boolean
- `deleted_at`: DateTime
- `comment_metadata`: JSONB
- `created_at`: DateTime (auto)
- `updated_at`: DateTime (auto)

**Relationships**:
- `replies`: Self-referential (nested comments)

### 4.1 Likes

#### POST `/api/social/posts/{post_id}/like`
**Handler**: (To Implement)  
**Purpose**: Like a post  

**Logic**:
- Check not already liked (unique constraint)
- Create like record
- Increment post's like_count
- Return updated like_count

#### DELETE `/api/social/posts/{post_id}/unlike`
**Handler**: (To Implement)  
**Purpose**: Remove like  

**Logic**:
- Verify like exists
- Delete like record
- Decrement like_count
- Return updated count

#### GET `/api/social/posts/{post_id}/likes`
**Handler**: (To Implement)  
**Purpose**: Get list of users who liked  

**Logic**:
- Query likes table
- Join with users for details
- Paginate results
- Include timestamp of like

### 4.2 Comments

#### POST `/api/social/posts/{post_id}/comments`
**Handler**: (To Implement)  
**Body**: `{content, parent_comment_id?}`  
**Purpose**: Add comment to post  

**Logic**:
- Validate post exists and not deleted
- Create comment record
- Increment post's comment_count
- Return comment with author details

#### GET `/api/social/posts/{post_id}/comments`
**Handler**: (To Implement)  
**Query Params**: `sort (newest/oldest), page, limit`  
**Purpose**: Get post's comments  

**Logic**:
- Query comments for post (parent_comment_id IS NULL for top-level)
- Include nested replies
- Join with users for commenter details
- Apply sorting and pagination
- Return hierarchical comment structure

---

## Phase 5: Search & Discovery

### 5.1 Search APIs

#### GET `/api/social/search/posts`
**Handler**: (To Implement)  
**Query Params**: `q (search term), filters, page, limit`  
**Purpose**: Full-text search on posts  

**Logic**:
- Use PostgreSQL full-text search on content
- Apply filters (date range, post_type)
- Join with poster details
- Return ranked results

#### GET `/api/social/search/users`
**Handler**: (To Implement)  
**Purpose**: Find users  

**Logic**:
- Search across username, first_name, last_name
- Return with follow status

#### GET `/api/social/search/organizations`
**Handler**: (To Implement)  
**Purpose**: Find organizations  

**Logic**:
- Search by name, location
- Filter by org_type
- Return with follow status

---

## Phase 6: Notifications

### 6.1 Notification System

#### GET `/api/social/notifications`
**Handler**: (To Implement)  
**Purpose**: Get user's notifications  

**Logic**:
- Fetch notifications for user
- Include new followers, likes, comments, mentions
- Mark as read after fetching
- Return paginated list

---

## Implementation Guidelines

### Standard Patterns to Follow

All handlers should follow this structure (based on existing code):

```python
import logging
from pydantic import BaseModel, Field
from sqlalchemy import select
from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

logger = logging.getLogger(__name__)

class RequestModel(BaseModel):
    """Request model with field descriptions"""
    field_name: type = Field(..., description="...")
    
    model_config = {
        "json_schema_extra": {
            "example": {...}
        }
    }

class ResponseModel(BaseModel):
    """Response model"""
    field_name: type

async def handler(request: RequestModel, db: DBSession):
    """
    Handler description
    
    Logic:
    - Step 1
    - Step 2
    """
    try:
        # Implementation
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Success message",
            data=response.model_dump()
        )
    except Exception as e:
        logger.error(f"Error: {str(e)}")
        await db.rollback()
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error: {str(e)}",
            data=None
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    request = RequestModel(...)
    result = test_handler(handler, request, stage='dev')
    print(result)
```

### Route Patterns

Routes should be added to `social_routes.py`:

```python
@with_rate_limit(requests=50, window=60)
@social_router.post("/endpoint")
@with_cache_invalidation(keys=["cache/key/*"], invalidation_keys=["param"])
async def route_name(
    request: Request,
    db: DBSession = Depends(get_async_db),
    user_context: CurrentUserContext = Depends(get_current_user_context)
):
    request_data = RequestModel(...)
    return await handler(request_data, db)
```

### Cache Strategy

- Route-level cache decorators for GET endpoints
- Cache invalidation decorators for POST/PUT/DELETE
- Cache keys follow pattern: `social/{feature}/{identifier}`

### Error Handling

- All handlers return `StandardResponse`
- Include rollback on errors
- Log errors with context
- User-friendly error messages
