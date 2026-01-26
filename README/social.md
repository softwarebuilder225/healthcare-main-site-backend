# Clinical Trial Network Feed Implementation Guide

## Implementation Status

### ✅ Foundation (Completed)
- User authentication and registration
- Organization management
- User profile management
- Organization profiles

---

## Phase 1: Following System ✅

**Status**: Complete - All endpoints implemented and operational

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
**Route**: `social_routes.py`  
**Body**: `{following_type: EntityType, following_id: int}`  
**Purpose**: Create follow relationship  
**Rate Limit**: 50 requests/minute  
**Cache Invalidation**: Clears follower's "following" list + following entity's "followers" list  

**Implemented Logic**:
- Follower automatically determined from user_context (active_org_id or user_id)
- Validates both follower and following entities exist (queries User/Organization tables)
- Prevents self-following
- Checks for existing follow relationship
- Creates follow record with proper NULL handling for user/org IDs
- Returns simple success message
- Proper error handling with database rollback

**Security**: Follower derived server-side from JWT token (user_context), not trusted from request body

**Models Used**:
- Request: `FollowCreateRequest` with EntityType enum validation
- Response: StandardResponse with success/error status

**Cache Strategy**:
- Pattern: `social/follow/list:entity_id={id}:list_type={type}:*`
- TTL: 5 minutes
- Invalidation: Precise - only clears the 2 affected lists (follower's "following" + following entity's "followers")

---

#### ✅ DELETE `/api/social/unfollow`
**Handler**: `handler_social_follow_delete.py`  
**Route**: `social_routes.py`  
**Body**: `{following_type: EntityType, following_id: int}`  
**Purpose**: Remove follow relationship  
**Rate Limit**: 50 requests/minute  
**Cache Invalidation**: Clears follower's "following" list + following entity's "followers" list  

**Logic**:
- Follower automatically determined from user_context (active_org_id or user_id)
- Idempotent operation (returns success even if relationship doesn't exist)
- Delete follow record
- Return success confirmation

**Security**: Follower derived server-side from JWT token (user_context)

**Cache Strategy**: Same as follow endpoint (precise invalidation)

---

#### ✅ GET `/api/social/follow/list`
**Handler**: `handler_social_follow_list.py`  
**Route**: `social_routes.py`  
**Query Params**: `entity_type (USER/ORG), entity_id (int), list_type (followers/following), page (int, 0-based), limit (int, max 100)`  
**Purpose**: Get paginated list of followers or following  
**Rate Limit**: 100 requests/minute  
**Cache**: 5 minutes TTL  

**Logic**:
- Query follows table where entity matches
- Page-based pagination (0-indexed)
- Join with users/organizations for entity details
- Return paginated list with StandardResponse + pagination metadata

**Response Structure**:
```python
{
  "status": "success",
  "message": "...",
  "data": [
    {
      "follow_id": int,
      "entity_type": "USER" | "ORG",
      "entity_id": int,
      "entity_name": str,
      "profile_id": str,  # username for users, slug for orgs
      "profile_photo_url": str | None,
      "followed_at": str (ISO format)
    }
  ],
  "pagination": {
    "page": int,
    "limit": int,
    "total": int,
    "total_pages": int
  }
}
```

**Cache Strategy**:
- Key: `social/follow/list:entity_id={id}:list_type={type}:hash={params}`
- Invalidation keys: `entity_id`, `list_type`
- TTL: 300 seconds (5 minutes)

---

### Phase 1 Summary

**Endpoints**: 3/3 complete  
**Rate Limiting**: All endpoints protected  
**Cache Strategy**: Precise invalidation with 5-minute TTL  
**Security**: Server-side follower derivation from JWT  
**Testing**: Ready for integration testing  

---

## Phase 2: Content Creation

**Status**: ✅ Complete - Post creation with media upload implemented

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

#### ✅ POST `/api/social/posts/create`
**Handler**: `handler_social_posts_write.py`  
**Route**: `social_routes.py`  
**Body**: `{content: str, post_type: str, visibility: str, tags?: str (comma-separated), parent_post_id?: int, media?: {id: {file, media_type, title?, description?, alt_text?, media_order?}}}`  
**Purpose**: Create new post with optional media attachments (multipart/form-data)  
**Rate Limit**: 30 requests/minute  
**Cache Invalidation**: Clears feed cache for poster and their followers  

**Implemented Logic**:
- Poster automatically determined from user_context (active_org_id or user_id)
- user_id always set (tracks who created the post)
- organization_id set if posting as organization
- Validates user exists (handled by authentication)
- If organization_id provided, validates org exists and user has permission
- If parent_post_id provided (repost), validates parent post exists and is not deleted
- Parses comma-separated tags (max 20 tags, each max 50 characters)
- Validates and converts string enums to PostType and VisibilityType
- **Handles media uploads inline**:
  - Accepts multipart form data with media files
  - Validates media files (images validated, max 10 files per post)
  - Uploads to S3 using utility functions from `upload_media.py`
  - Creates multiple image sizes (original, thumbnail, medium) for images
  - Stores other media types (video, document, pdf, protocol, icf, publication) as-is
  - Generates CloudFront URLs for all media
  - Cleans up S3 uploads if post creation fails
- Creates post record with proper enum handling
- Creates media attachment records with full metadata
- Returns complete post details with engagement counts and media count

**Security**: Poster identity derived server-side from JWT token (user_context), not trusted from request body

**Models Used**:
- Request: `PostCreateRequest` with string-based post_type/visibility (converted to enums)
- Request: `PostMediaInfo` for multipart media file handling
- Response: `PostResponse` with complete post details including media_count

**Cache Strategy**:
- Pattern: `social/feed:entity_type={type}:entity_id={id}:*` and `social/posts/list:entity_type={type}:entity_id={id}:*`
- Invalidation: Clears poster's own feed + follower feeds (when implemented)
- TTL: 2-5 minutes for feeds

**Media Upload Integration**:
- **No separate upload endpoint needed** - media uploaded directly with post creation
- Types supported: image, video, document, pdf, protocol, icf, publication
- Image processing: Generates original, thumbnail (85% quality), and medium (90% quality) sizes
- S3 structure: `public/social/posts/org/{org_id}/user/{user_id}/` or `public/social/posts/user/{user_id}/`
- Metadata stored: filename, title, description, alt_text, file_size, mime_type, dimensions, media_order
- Error handling: Automatic S3 cleanup on failure (via `cleanup_uploaded_media()`)
- Uses utility functions from `upload_media.py`:
  - `upload_post_media()` - handles S3 upload and returns URLs
  - `cleanup_uploaded_media()` - removes S3 objects on error
  - `get_post_media_prefix()` - generates S3 prefix based on user/org

**Validation**:
- Content: 1-10,000 characters
- Tags: Max 20 tags, each max 50 characters, comma-separated string
- Media: Max 10 files per post
- Post type: Validated against PostType enum values
- Visibility: Validated against VisibilityType enum values
- Parent post: Must exist and not be deleted

**Multipart Form Data Format**:
```
content: "Post content text"
post_type: "create"
visibility: "public"
tags: "tag1,tag2,tag3"
parent_post_id: 123 (optional)
media[1][file]: <file upload>
media[1][media_type]: "image"
media[1][title]: "Optional title"
media[1][description]: "Optional description"
media[1][alt_text]: "Optional alt text"
media[1][media_order]: 0
media[2][file]: <file upload>
media[2][media_type]: "document"
...
```

---

#### ✅ PUT `/api/social/posts/edit`
**Handler**: `handler_social_posts_edit.py`  
**Route**: `social_routes.py`  
**Body**: `{post_id: int, content?: str, tags?: str, delete_media_ids?: str, add_media?: {id: {file, media_type, title?, description?, alt_text?, media_order?}}}`  
**Purpose**: Edit existing post with media management (multipart/form-data)  
**Rate Limit**: 30 requests/minute  
**Cache Invalidation**: Clears feed cache, post list cache, and post detail cache  

**Implemented Logic**:
- Loads existing post by post_id
- Verifies ownership (user_id matches OR organization_id matches)
- Updates content and/or tags if provided (optional fields)
- **Media Management**:
  - Add new media files (validates max 10 total)
  - Delete media by IDs (removes from DB and S3)
  - Automatic S3 cleanup on errors
- Sets is_edited = true, edited_at = now() if any changes made
- Returns updated post with current media count
- Cannot change post_type or visibility (would need delete + recreate)

**Security**: Ownership verified server-side from JWT token (user_context)

**Models Used**:
- Request: `PostEditRequest` with optional fields
- Request: `PostMediaInfoEdit` for multipart media file handling
- Response: `PostEditResponse` with complete post details including edited_at

**Multipart Form Data Format**:
```
post_id: 123
content: "Updated content" (optional)
tags: "updated,research" (optional)
delete_media_ids: "5,6,7" (optional)
add_media[1][file]: <file upload> (optional)
add_media[1][media_type]: "image"
add_media[1][title]: "New image"
...
```

**Shared Utilities**:
- Uses `parse_and_validate_tags()` from `post_validation.py`
- Uses `upload_post_media()` and `cleanup_uploaded_media()` from `upload_media.py`
- Reuses S3 cleanup logic with `delete_s3_objects()`

---

#### DELETE `/api/social/posts/{post_id}`
**Handler**: (To Implement)  
**Purpose**: Soft delete post  

**Logic**:
- Verify ownership or admin rights
- Set is_deleted = true, deleted_at = now()
- Don't actually delete (maintain audit trail)
- Return success

---

### Phase 2 Summary

**Endpoints**: 2/2 complete (create + edit with integrated media upload)  
**Rate Limiting**: All endpoints protected  
**Cache Strategy**: Precise invalidation with 2-5 minute TTL  
**Security**: Server-side poster/editor derivation from JWT  
**Media Upload**: Fully integrated - add/delete media in both create and edit  
**S3 Cleanup**: Automatic cleanup on errors and when deleting media  
**Shared Code**: Common validation logic extracted to `post_validation.py`  
**Testing**: Ready for integration testing  

---

### Phase 2 Cache Strategy

**Post Creation**:
- **Write Operations** (create/edit/delete): Invalidate feed caches
- **Invalidation Scope**: Poster's entity + their followers (when feed system implemented)
- **Pattern**: `social/feed:*`, `social/posts/list:*`
- **Rate Limit**: 30 posts/minute (prevents spam)

**Read Operations** (when implemented):
- **Individual Posts**: `social/posts/{post_id}:*` - 5 minute TTL
- **Post Lists**: `social/posts/list:entity_type={type}:entity_id={id}:*` - 2-3 minute TTL
- **Feeds**: `social/feed:user_id={id}:*` - 2-3 minute TTL (frequent updates expected)

**Media Uploads**:
- **Integrated with post creation** - no separate caching needed
- **S3 URLs**: Direct S3 URLs with CloudFront CDN caching
- **Validation**: File type, size limits (max 10 files per post)
- **Image processing**: Multiple sizes generated (original, thumbnail, medium)

**Cache Invalidation Strategy**:
- **Post Create**: Clear poster's feed, followers' feeds, poster's post list
- **Post Edit**: Clear post detail cache, poster's feed, followers' feeds
- **Post Delete**: Clear post detail cache, poster's feed, followers' feeds, poster's post list
- **Like/Comment**: Update denormalized counters, clear post detail cache (short TTL acceptable)

**Performance Considerations**:
- Feed generation is expensive (joins with follows, users, orgs, media)
- Shorter TTL (2-3 min) for feeds to show recent content
- Longer TTL (5 min) for individual posts (less frequent updates)
- Consider Redis pub/sub for real-time feed updates in future

---

## Phase 3: Feed System

### 3.1 Core Feed API

#### ✅ GET `/api/social/feed`
**Handler**: `handler_social_posts_feed_get.py`  
**Route**: `social_routes.py`  
**Query Params**: `page (default 0), limit (default 20, max 100)`  
**Purpose**: Get user's personalized feed  
**Rate Limit**: 100 requests/minute  
**Cache**: 3 minutes TTL per user  

**Implemented Logic**:
- Gets list of followed users/orgs from social.follows table
- Queries posts WHERE:
  - Author is a followed user (organization_id IS NULL AND user_id IN followed_users) OR
  - Author is a followed org (organization_id IN followed_orgs) OR
  - Author is the requesting user themselves
- Filters: is_deleted = false, visibility = public
- Joins with User/Organization for author details (name, username/slug, profile photo)
- Adds engagement flags:
  - user_liked: Whether requesting user has liked the post
  - is_following_author: Whether requesting user follows the author
- Gets media count for each post from post_media table
- Orders by created_at DESC (newest first)
- Applies pagination (page, limit)
- Returns with PaginationMeta (total posts, total pages)

**Security**: User ID automatically derived from JWT token (user_context)

**Models Used**:
- Request: `FeedRequest` with user_id, page, limit
- Response: `FeedPostResponse` with author details, engagement flags, media_count
- Includes: `PostAuthorInfo` (entity_type, entity_id, name, username_or_slug, profile_photo_url)

**Cache Strategy**:
- Pattern: `social/feed:user_id={id}:*`
- TTL: 3 minutes (short TTL for fresh content)
- Invalidation: When user creates/edits their own posts
- Note: We don't invalidate followers' feeds on post creation (too expensive for large follower counts)
  - Followers see new posts when their cache expires naturally

**Performance**:
- Feed generation includes: follows lookup + posts query + user/org joins + media counts + likes lookup
- Cached to avoid expensive joins on every request
- Pagination limits result set size
- Empty feed handling for users with no follows

**Response Example**:
```json
{
  "status": "SUCCESS",
  "message": "Feed retrieved successfully",
  "data": [
    {
      "post_uq_id": "abc123xyz",
      "post_id": 456,
      "author": {
        "entity_type": "USER",
        "entity_id": 789,
        "name": "John Doe",
        "username_or_slug": "johndoe",
        "profile_photo_url": "https://cdn.example.com/photos/johndoe.jpg"
      },
      "content": "Excited to announce our new trial!",
      "post_type": "trial_announcement",
      "visibility": "public",
      "tags": ["oncology", "phase3"],
      "like_count": 42,
      "comment_count": 15,
      "repost_count": 5,
      "view_count": 230,
      "is_edited": false,
      "edited_at": null,
      "created_at": "2024-01-15T10:30:00",
      "media_count": 2,
      "user_liked": true,
      "is_following_author": true
    }
  ],
  "pagination": {
    "page": 0,
    "limit": 20,
    "total": 156,
    "total_pages": 8
  }
}
```

---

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
