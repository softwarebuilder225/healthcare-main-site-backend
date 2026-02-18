# WebSocket + Redis Pub/Sub Architecture

## Overview

This document describes the distributed WebSocket architecture using Redis Pub/Sub for multi-container coordination.

## Problem Statement

In a multi-container deployment behind a load balancer:
- User opens Tab 1 → connects to Container A
- User opens Tab 2 → connects to Container B
- When sending a message to the user, only the container that receives the API call knows about it
- Without coordination, messages only reach connections on that specific container

**Result:** Users with tabs on different containers miss messages ❌

## Solution: Redis Pub/Sub

Redis Pub/Sub acts as a message broker that coordinates all containers:
1. Each container maintains local WebSocket connections
2. When sending a message, publish to a Redis channel
3. ALL containers receive the message via their Pub/Sub listener
4. Each container checks if it has the target user's connection
5. Containers with matching connections send via WebSocket

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                   Browser (Next.js)                          │
│  Tab 1              Tab 2              Tab 3                 │
└────┬─────────────────┬──────────────────┬───────────────────┘
     │ WebSocket       │ WebSocket        │ WebSocket
     ↓                 ↓                  ↓
┌─────────────┐  ┌─────────────┐  ┌─────────────┐
│ Container A │  │ Container B │  │ Container C │
│             │  │             │  │             │
│ Local WS:   │  │ Local WS:   │  │ Local WS:   │
│ - Tab 1     │  │ - Tab 2     │  │ - Tab 3     │
│             │  │             │  │             │
│ Pub/Sub     │  │ Pub/Sub     │  │ Pub/Sub     │
│ Listener    │  │ Listener    │  │ Listener    │
└──────┬──────┘  └──────┬──────┘  └──────┬──────┘
       │                │                │
       └────────────────┼────────────────┘
                        ↓
            ┌───────────────────────┐
            │   Redis Pub/Sub       │
            │                       │
            │  Channels:            │
            │  - ws:user:{user_key} │
            │  - ws:broadcast       │
            └───────────────────────┘
```

## How It Works

### 1. Application Startup

On app startup, each container subscribes to Redis Pub/Sub:

```python
# In main.py lifespan
await websocket_manager.start_pubsub_listener()
```

This starts a background task listening to:
- `ws:user:*` - Pattern for user-specific messages
- `ws:broadcast` - Global broadcast channel

### 2. WebSocket Connection

When a user opens a tab:

```python
# Container receives WebSocket connection
connection_id = await websocket_manager.connect(websocket, token)
# Connection stored LOCALLY in this container only
# Format: ws-{org_id}-{user_id}-{random_suffix}
```

**Local storage only** - no cross-container tracking needed!

### 3. Sending Messages to Users

When you want to send a message to a user:

```python
# From ANY container
await websocket_manager.send_to_user(
    org_id=123,
    user_id=456,
    message={"type": "notification", "data": {...}}
)
```

**What happens:**
1. Message is published to Redis channel `ws:user:123-456`
2. Redis broadcasts to ALL containers
3. Container A receives → checks local connections → sends to Tab 1 ✅
4. Container B receives → checks local connections → sends to Tab 2 ✅
5. Container C receives → checks local connections → sends to Tab 3 ✅

**All tabs receive the message!** 🎉

### 4. Broadcasting to All Users

```python
await websocket_manager.broadcast(
    message=Message(type="announcement", message="Maintenance in 5 min")
)
```

**What happens:**
1. Message published to `ws:broadcast` channel
2. ALL containers receive
3. Each container sends to all its local connections
4. Every connected user across all containers gets the message

### 5. Connection Cleanup

When a user closes a tab:

```python
websocket_manager.disconnect(connection_id)
# Connection removed from LOCAL container only
# No cross-container cleanup needed
```

## Code Examples

### Sending to Specific User

```python
# Example: Notify user about a new message
await websocket_manager.send_to_user(
    org_id=None,  # Use None for personal accounts
    user_id=789,
    message={
        "type": "new_message",
        "data": {
            "message_id": "msg-123",
            "from": "Alice",
            "preview": "Hey, how are you?"
        }
    }
)
```

### Broadcasting to Followers

```python
# Example: New social media post
from _websocket.social.utils_push_to_followers import (
    push_post_update_to_followers
)

await push_post_update_to_followers(
    db=db,
    user_id=poster_id,
    org_id=org_id,
    update_type="post_created",
    post_data={
        "post_uq_id": "post-xyz",
        "content": "New post!",
        "author": {...}
    }
)
```

This automatically:
- Queries the database for followers
- Publishes WebSocket message to ALL followers via Redis
- Invalidates cache for consistency

### Sending to Specific Connection

```python
# Example: Response to a specific tab
await websocket_manager.send_message(
    connection_id="ws-123-456-abc123",
    message=Message(
        type="response",
        action="social_feed_get",
        data=[...feed items...]
    )
)
```

## Redis Channels

| Channel Pattern | Purpose | Example |
|----------------|---------|---------|
| `ws:user:{org_id}-{user_id}` | Send to all tabs of specific user | `ws:user:123-456` |
| `ws:user:None-{user_id}` | Send to user without org context | `ws:user:None-789` |
| `ws:broadcast` | Send to all connections globally | `ws:broadcast` |

## Configuration

### Redis Client

Uses existing Redis configuration from:
```python
from common.cache.redis_config import get_redis_client
```

### Startup Configuration

In `main.py`:
```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await websocket_manager.start_pubsub_listener()
    yield
    # Shutdown
    await websocket_manager.graceful_shutdown()
```

## Performance Characteristics

| Aspect | Performance |
|--------|-------------|
| **Latency** | ~1-5ms (Redis Pub/Sub is fast) |
| **Scalability** | Horizontal - add more containers without code changes |
| **Message size** | Limited to 1MB per message (configurable) |
| **Throughput** | 100K+ messages/sec (Redis capability) |
| **Reliability** | Fire-and-forget (if no subscribers, message lost) |

## Benefits

✅ **Simple** - No service discovery, no container-to-container HTTP calls  
✅ **Fast** - Redis Pub/Sub has minimal latency  
✅ **Scalable** - Works with 2 containers or 200 containers  
✅ **Resilient** - If container dies, others handle messages  
✅ **Industry Standard** - Used by Slack, Discord, etc.

## Tradeoffs

❌ **Ephemeral** - Messages not persisted (but that's fine for WebSocket)  
❌ **No delivery guarantee** - If user offline, they miss real-time update (we handle this with cache invalidation)  
❌ **Redis dependency** - Requires Redis to be available (but you already use Redis for caching)

## Monitoring

### Check Active Connections (per container)

```python
# Get connection count on this container
count = websocket_manager.get_connection_count()

# Check if specific user online on this container
is_online = websocket_manager.is_user_online(org_id=123, user_id=456)
```

**Note:** These methods only check the local container. In multi-container setup, user may be online in other containers.

### Logs

Key log messages:
```
INFO: WebSocket Redis Pub/Sub listener started
INFO: New WebSocket connection: ws-123-456-abc123 (user=456, org=123, local_connections=5)
DEBUG: Published message to Redis channel: ws:user:123-456
DEBUG: Sent message to 2 local connection(s) for user 123-456
INFO: WebSocket disconnected: ws-123-456-abc123 (local_connections=4)
```

## Troubleshooting

### Issue: Messages not reaching users

**Diagnosis:**
```bash
# Check if Redis Pub/Sub is working
redis-cli
> PUBSUB CHANNELS ws:*
# Should show active channels
```

**Fix:** Ensure `start_pubsub_listener()` was called on app startup

### Issue: Duplicate messages

**Cause:** Each container sends to its local connections. If same user has multiple tabs on same container, they'll get multiple messages.

**Expected behavior:** This is correct! Each tab should receive the message.

### Issue: High Redis CPU usage

**Diagnosis:** Too many messages being published

**Solutions:**
- Batch messages when possible
- Debounce rapid-fire updates
- Use cache invalidation instead of real-time push for non-critical updates

## Testing

### Local Testing with Multiple Containers

```bash
# Terminal 1 - Start container on port 8000
uvicorn main:app --host 0.0.0.0 --port 8000 --reload

# Terminal 2 - Start container on port 8001
uvicorn main:app --host 0.0.0.0 --port 8001 --reload
```

Connect WebSocket clients to both ports and verify messages reach both.

### Load Testing

```python
# Send to 1000 users simultaneously
import asyncio

async def load_test():
    tasks = []
    for user_id in range(1, 1001):
        task = websocket_manager.send_to_user(
            org_id=1,
            user_id=user_id,
            message={"type": "test", "data": "load test"}
        )
        tasks.append(task)
    
    await asyncio.gather(*tasks)
    print(f"Sent to 1000 users")

await load_test()
```

## Migration Notes

### Changes from Old System

**Before (local-only):**
```python
# Only worked on single container
if user_key in self.user_connections:
    for conn_id in self.user_connections[user_key]:
        await self.active_connections[conn_id].send_json(message)
```

**After (distributed):**
```python
# Works across all containers
await redis.publish(f"ws:user:{user_key}", json.dumps(message))
# All containers receive and handle
```

### Removed Code

- `self.user_connections` dict - No longer needed
- Local connection checking before send - Redis handles distribution
- Manual online/offline tracking - Implicit via Pub/Sub

## Future Enhancements

Potential improvements (not currently implemented):

1. **Presence Tracking** - Track online users across all containers using Redis Sets
2. **Message Acknowledgment** - Confirm delivery with response channels
3. **Message History** - Store recent messages in Redis for reconnection replay
4. **Rate Limiting per User** - Prevent spam using Redis counters
5. **Metrics** - Track message counts, latency, etc. using Redis streams

## References

- [Redis Pub/Sub Documentation](https://redis.io/docs/manual/pubsub/)
- [FastAPI WebSockets](https://fastapi.tiangolo.com/advanced/websockets/)
- [WebSocket Protocol RFC 6455](https://tools.ietf.org/html/rfc6455)

---

**Last Updated:** February 18, 2026  
**Author:** Kitsa Engineering Team
