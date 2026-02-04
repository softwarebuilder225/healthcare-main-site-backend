# Social Feed Request Flow Documentation

## Overview
This document traces the complete request/response journey for posting content and real-time delivery to followers.

---

## Flow 1: User Login → WebSocket Connection

### 1.1 User Login (Authentication)
```
User submits credentials
  ↓
POST /auth/login
  ↓
[src-backend-app/auth/auth_routes.py]
Handler: login_user()
Core Logic: Validates credentials, generates JWT token
  ↓
Returns: JWT token stored in cookie (kitsa_access_token)
```

### 1.2 WebSocket Connection Establishment
```
Frontend initiates WebSocket connection
  ↓
ws://domain.com/ws (Cookie: kitsa_access_token)
  ↓
[src-backend-app/_websocket/websocket_routes.py:42-94]
Handler: websocket_endpoint(websocket, org_id)

CORE CONNECTION LOGIC:
Lines 54-62:
- Accepts WebSocket connection
- Validates JWT token from cookie (kitsa_access_token)
- Extracts user_id and org_id from token
- Generates connection_id: "ws-{org_id}-{user_id}-{uuid}"

Lines 67-73:
- Registers connection in websocket_manager
- Adds to active_connections dict
- Adds to user_connections dict with key "{org_id}-{user_id}"
  
Lines 76-92:
- Enters message loop
- Listens for JSON messages with "action" field
- Routes to appropriate handlers based on action type
```

**Key Connection Data Structures:**
```python
websocket_manager.active_connections: Dict[str, WebSocket]
  # "ws-1-123-uuid" → WebSocket object

websocket_manager.user_connections: Dict[str, Set[str]]
  # "1-123" → {"ws-1-123-uuid1", "ws-1-123-uuid2"}  (multi-tab support)
```

---

## Flow 2: User Posts Content → Followers Receive Update

### 2.1 User Creates Post

```
User submits new post
  ↓
POST /social/posts
  ↓
[src-backend-app/social/social_routes.py:289-317]
Handler: create_post()

CORE POST CREATION LOGIC:
Lines 297-303:
- Calls handler_social_posts_create.handler()
- Creates Post record in database
- Validates content, media, tags
- Sets visibility, post_type, timestamps

Lines 305-311:
- Background task for follower notification
- asyncio.create_task(notify_followers_post_created(...))
- Non-blocking: doesn't delay HTTP response
- Returns 201 Created immediately

Lines 313-317:
- Returns StandardResponse with post data
- Post includes: post_uq_id, content, author info, media, timestamps
```

### 2.2 Follower Notification System (Background Task)

```
Background task starts
  ↓
[src-backend-app/_websocket/social/utils_push_to_followers.py:183-192]
Function: notify_followers_post_created()
Calls: push_post_update_to_followers()

CORE NOTIFICATION LOGIC:
Lines 40-56 (Query Followers):
- SELECT * FROM social.follows WHERE following_user_id = {poster_id}
- Result: List of follower_user_ids (indexed query ~5-10ms)
- Example: [101, 102, 103, 104, 105]

Lines 103-124 (Build Push Message):
- Creates message_data dict with:
  - type: "post_created"
  - action: "social_feed_update"
  - data: full post object (content, author, media, etc.)
  - timestamp: ISO format

Lines 126-170 (Hybrid Push Strategy):
FOR EACH follower_id IN all_affected_user_ids:
  
  # Check online status
  user_key = f"{org_id}-{follower_id}"
  
  IF user_key IN websocket_manager.user_connections:
    # FOLLOWER IS ONLINE
    TRY:
      await websocket_manager.send_to_user(org_id, follower_id, message_data)
      stats["pushed"] += 1
      → Instant WebSocket delivery to all follower's tabs
    CATCH Exception:
      offline_user_ids.append(follower_id)
      → Push failed, will invalidate cache instead
  
  ELSE:
    # FOLLOWER IS OFFLINE
    offline_user_ids.append(follower_id)
    → Will invalidate cache for fresh data on next request

Lines 172-181 (Cache Invalidation for Offline):
FOR EACH user_id IN offline_user_ids:
  await invalidate_feed_for_user(user_id)
  # Deletes Redis keys matching: social/feed:user_id={user_id}:*

Lines 192-197 (Logging):
- Logs push statistics:
  "Post update pushed: type=post_created, pushed=23, cache_invalidated=77, total_followers=100"
```

**Key Cache Invalidation Function:**
```
[_common/common/cache/route_cache.py:393-410]
Function: invalidate_feed_for_user(user_id)

CORE INVALIDATION LOGIC:
- Pattern: f"social/feed:user_id={user_id}:*"
- Uses Redis SCAN to find all matching keys
- Deletes all variants (different page/limit combinations)
- Example keys deleted:
  - social/feed:user_id=102:hash=a1b2c3
  - social/feed:user_id=102:hash=d4e5f6
```

---

## Flow 3: Online Follower Receives Real-Time Update

### 3.1 WebSocket Message Delivery

```
WebSocket push from poster's background task
  ↓
[_common/common/utils/utils_websocket.py:350-370]
Function: websocket_manager.send_to_user(org_id, user_id, message)

CORE DELIVERY LOGIC:
Line 353-355:
- Constructs user_key: f"{org_id}-{user_id}"
- Looks up connection_ids from user_connections dict
- Gets all tabs/windows: {"ws-1-102-uuid1", "ws-1-102-uuid2"}

Lines 357-367:
FOR EACH connection_id IN connection_ids:
  websocket = active_connections.get(connection_id)
  IF websocket:
    await websocket.send_json(message)
    → Instantly delivered to follower's browser
  
→ Multi-tab support: All open tabs receive the message
```

**Message Structure Received:**
```json
{
  "type": "post_created",
  "action": "social_feed_update",
  "data": {
    "post_uq_id": "abc123",
    "author": {
      "entity_type": "USER",
      "entity_id": 50,
      "name": "Jane Doe",
      "profile_photo_url": "https://..."
    },
    "content": "Hello world!",
    "tags": ["announcement"],
    "created_at": "2026-02-02T10:30:00",
    "media": [...],
    "like_count": 0,
    "comment_count": 0
  },
  "timestamp": "2026-02-02T10:30:01.234Z"
}
```

### 3.2 Frontend Real-Time Update

```javascript
// Frontend WebSocket listener
ws.onmessage = (event) => {
  const message = JSON.parse(event.data);
  
  if (message.type === 'post_created') {
    // Prepend new post to feed (instant update)
    prependPostToFeed(message.data);
  }
  
  if (message.type === 'post_edited') {
    // Update existing post in feed
    updatePostInFeed(message.data);
  }
  
  if (message.type === 'post_deleted') {
    // Remove post from feed
    removePostFromFeed(message.data.post_uq_id);
  }
};
```

---

## Flow 4: Online Follower Loads Feed (Initial or Refresh)

### 4.1 WebSocket Feed Request

```
Follower requests feed via WebSocket
  ↓
Frontend sends:
{
  "action": "social_feed_get",
  "page": 0,
  "limit": 20
}
  ↓
[src-backend-app/_websocket/websocket_routes.py:85-87]
Handler: handle_social_feed_get()

CORE ROUTING LOGIC:
Line 86:
- asyncio.create_task(handle_social_feed_get(...))
- Non-blocking handler execution
- Wraps actual handler from _websocket/social/handler_feed_get.py
```

### 4.2 Feed Handler with Caching

```
[src-backend-app/_websocket/social/handler_feed_get.py:60-98]
Handler: handler()

CORE FEED RETRIEVAL LOGIC:
Lines 60-68:
- Creates FeedRequest(user_id, page, limit)
- Calls handler_feed_get(feed_request, db_session)
- NOTE: This is the SAME handler used by REST endpoint

Lines 70-84:
- Extracts data from StandardResponse
- Formats as WebSocket message:
  {
    "type": "feed_data",
    "action": "social_feed_get",
    "data": [array of posts],
    "pagination": {total_count, total_pages, current_page}
  }

Lines 86-91:
- await websocket_manager.send_message(connection_id, message)
- Delivers feed to specific WebSocket connection
```

### 4.3 Core Feed Handler (Shared by REST and WebSocket)

```
[src-backend-app/social/posts/feed/handler_social_posts_feed_get.py]
Handler: handler(request, db)

CACHE CHECK (via @with_cache decorator on REST route):
Cache Key: social/feed:user_id={user_id}:hash={md5(page,limit)}
Example: social/feed:user_id=102:hash=a1b2c3d4

IF Cache Hit:
  → Returns cached data from Redis (~2ms)
  → Skip database queries entirely
  
IF Cache Miss:
  → Execute full feed query (below)

CORE FEED QUERY LOGIC:
Lines 108-120:
- Query follower relationships:
  SELECT * FROM social.follows WHERE follower_user_id = {user_id}
- Extract followed_users and followed_orgs lists

Lines 149-160:
- Build feed query with conditions:
  WHERE (
    Post.user_id = {user_id}  -- User's own posts
    OR (Post.user_id IN followed_users AND organization_id IS NULL)  -- Personal posts
    OR Post.organization_id IN followed_orgs  -- Org posts
  )
  AND Post.is_deleted = False
  AND Post.visibility = 'public'
  ORDER BY Post.created_at DESC

Lines 162-173:
- Count total posts for pagination
- Apply offset/limit for current page
- Execute query (~50-100ms with indexes)

Lines 175-195:
- Fetch media for each post (PostMedia table)
- Group media by post_id
- Build media_counts and media_by_post dicts

Lines 197-207:
- Query user's likes for these posts:
  SELECT post_id FROM social.likes 
  WHERE user_id = {user_id} AND post_id IN (post_ids)
- Creates user_liked_post_ids set for quick lookup

Lines 211-270:
- For each post, fetch author details:
  - If organization_id: Fetch Organization details
  - If user_id: Fetch User details
- Build PostAuthorInfo with name, photo, username/slug

Lines 246-260:
- Determine is_following_author flag:
  - True if author in followed_users/followed_orgs
  - False for user's own posts

Lines 262-295:
- Build FeedPostResponse for each post:
  - Post content, metadata
  - Author info
  - Media array with URLs
  - Engagement counts
  - user_liked flag
  - is_following_author flag

Lines 297-310:
- Return StandardResponse with:
  - data: Array of FeedPostResponse objects
  - pagination: total_count, current_page, total_pages

→ If called via REST: Data gets cached in Redis (TTL=180s)
→ If called via WebSocket: Uses cached data if available
```

---

## Flow 5: Offline Follower Loads Feed (Cache Invalidated)

### 5.1 Follower Opens App (After Being Offline)

```
Follower opens app/webpage
  ↓
Establishes WebSocket connection (Flow 1.2)
  ↓
Sends: {"action": "social_feed_get", "page": 0, "limit": 20}
  ↓
[src-backend-app/_websocket/social/handler_feed_get.py:60-68]
Calls: handler_feed_get(feed_request, db_session)
```

### 5.2 Cache Check and Refresh

```
[Via @with_cache decorator on REST endpoint]
Cache Key: social/feed:user_id=102:hash=a1b2c3d4

Cache Status: MISS (invalidated when offline)
  ↓
Execute full feed query (Flow 4.3)
  ↓
Query returns fresh data including:
- New post from poster (created while follower was offline)
- All other recent posts from followed users/orgs
  ↓
Store result in Redis (TTL=180s)
  ↓
Return feed data to WebSocket
  ↓
Follower sees all posts including the new one
```

**Why This Works:**
1. When offline, follower's cache was invalidated by `invalidate_feed_for_user(102)`
2. Cache deleted pattern: `social/feed:user_id=102:*`
3. On reconnect, cache miss triggers fresh query
4. Fresh query includes all new posts since last seen
5. Result cached for 3 minutes (next request will be instant)

---

## Flow 6: Post Edit/Delete (Similar Pattern)

### 6.1 User Edits Post

```
PUT /social/posts/{post_uq_id}
  ↓
[src-backend-app/social/social_routes.py:393-423]
Handler: edit_post()

Lines 399-405:
- Calls handler_social_posts_edit.handler()
- Updates Post record in database
- Sets is_edited=True, edited_at=now()

Lines 407-417:
- asyncio.create_task(notify_followers_post_edited(...))
- Calls push_post_update_to_followers(update_type="post_edited")
- Same hybrid logic: push to online, invalidate cache for offline
```

### 6.2 User Deletes Post

```
DELETE /social/posts/{post_uq_id}
  ↓
[src-backend-app/social/social_routes.py:485-511]
Handler: delete_post()

Lines 492-498:
- Calls handler_social_posts_delete.handler()
- Sets is_deleted=True (soft delete)

Lines 500-505:
- asyncio.create_task(notify_followers_post_deleted(...))
- Pushes message with type="post_deleted", data={post_uq_id}
- Online followers remove post from feed instantly
- Offline followers get cache invalidated (fresh query excludes deleted posts)
```

---

## Summary: Complete Journey

### **POSTER SIDE:**
1. **Login** → JWT token in cookie
2. **Connect** → WebSocket establishes via `/ws`
3. **Create Post** → POST `/social/posts`
   - Handler saves to DB
   - Background task queries followers (~5-10ms)
   - Push to online followers via WebSocket (~1-2ms each)
   - Invalidate cache for offline followers (~1-2ms each)
4. **Post Created** → Returns 201 immediately (non-blocking)

### **ONLINE FOLLOWER SIDE:**
1. **Login** → JWT token in cookie
2. **Connect** → WebSocket establishes via `/ws`
3. **Load Feed** → Send `{"action": "social_feed_get"}`
   - Cache hit: Returns data from Redis (~2ms)
   - Cache miss: Query DB + cache result (~50-100ms)
4. **Receive Push** → Poster creates content
   - WebSocket delivers message instantly
   - Frontend prepends post to feed (no refresh needed)
   - **LATENCY: ~1-3ms from post creation to delivery**

### **OFFLINE FOLLOWER SIDE:**
1. **Poster Creates Content** → Follower offline
   - Cache invalidated: `social/feed:user_id={follower_id}:*`
2. **Follower Reconnects** → Opens app later
   - Login → Connect WebSocket
   - Load Feed → Cache miss (was invalidated)
   - Fresh query includes new posts
   - Result cached for 3 minutes
3. **Subsequent Requests** → Cache hit (fast)

---

## Key Performance Metrics

| Operation | Latency | Notes |
|-----------|---------|-------|
| Follower query | 5-10ms | Indexed on social.follows |
| WebSocket push (per user) | 1-2ms | Direct memory operation |
| Cache invalidation (per user) | 1-2ms | Redis DELETE |
| Feed query (cache hit) | ~2ms | Redis GET |
| Feed query (cache miss) | 50-100ms | PostgreSQL with indexes |
| Total push for 100 followers | 200-300ms | Async, non-blocking |

---

## Code File Reference Map

| Component | File Path |
|-----------|-----------|
| WebSocket Connection | `src-backend-app/_websocket/websocket_routes.py` |
| WebSocket Manager | `_common/common/utils/utils_websocket.py` |
| Post Creation API | `src-backend-app/social/social_routes.py` (create_post) |
| Post Edit API | `src-backend-app/social/social_routes.py` (edit_post) |
| Post Delete API | `src-backend-app/social/social_routes.py` (delete_post) |
| Feed GET API (REST) | `src-backend-app/social/social_routes.py` (get_feed) |
| Feed GET Handler (WebSocket) | `src-backend-app/_websocket/social/handler_feed_get.py` |
| Core Feed Query Logic | `src-backend-app/social/posts/feed/handler_social_posts_feed_get.py` |
| Push Notification System | `src-backend-app/_websocket/social/utils_push_to_followers.py` |
| Cache Decorator | `_common/common/cache/route_cache.py` (@with_cache) |
| Cache Invalidation | `_common/common/cache/route_cache.py` (invalidate_feed_for_user) |

---

## Architecture Highlights

✅ **Unified Handler** - REST and WebSocket share same feed query logic  
✅ **Shared Cache** - Single Redis cache serves both protocols  
✅ **Hybrid Push** - Online = real-time push, Offline = cache invalidation  
✅ **Non-Blocking** - Background tasks don't delay HTTP responses  
✅ **Multi-Tab Support** - All user's tabs receive updates simultaneously  
✅ **Efficient Invalidation** - Only affects offline users, not everyone  
✅ **Fast Follower Query** - Indexed lookup ~5-10ms for hundreds of followers
