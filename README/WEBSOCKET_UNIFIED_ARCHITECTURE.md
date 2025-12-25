# WebSocket Architecture - Unified Real-Time Communication

## Overview

**Objective**: Handle all real-time features (chat, notifications, IE processing, posts, etc.) through **ONE WebSocket connection per user**.

**Pattern**: Single WebSocket endpoint with action-based routing (industry standard used by Slack, Discord, LinkedIn, WhatsApp)

**Status**: 
- ✅ **Implemented**: IE criteria split/map processing
- 🔄 **Planned**: Chat, notifications, posts, presence

---

## Core Architecture

### Single WebSocket Endpoint

```
ws://server/ws
```

**One endpoint handles everything.** Messages are routed based on `action` field.

### Why This Matters

#### ❌ **Old Approach** (Multiple WebSocket Routes)
```
ws://server/manage/{trial_id}/ws          # IE processing
ws://server/chat/{conversation_id}/ws      # Chat
ws://server/notifications/ws               # Notifications
ws://server/posts/ws                       # Social posts
```

**Problems:**
- 100 users × 4 features = **400 connections** 🔥
- Each connection consumes server resources
- Complex connection management
- Difficult to maintain state across features

#### ✅ **New Approach** (Unified WebSocket)
```
ws://server/ws  # One connection for EVERYTHING
```

**Benefits:**
- 100 users × 1 connection = **100 connections** ✅
- Efficient resource usage
- Simple connection management
- Reconnection works seamlessly (deterministic connection IDs)
- Easy to add new features (just add new action handlers)

---

## Message Protocol

### Request Format (Client → Server)

```typescript
{
  "action": string,      // Which feature/handler to route to
  "trial_id"?: number,   // Context (varies by action)
  ...                    // Action-specific parameters
}
```

### Response Format (Server → Client)

```typescript
{
  "type": string,        // Message type (status, output, error, done, etc.)
  "action": string,      // Which action this response belongs to
  "message": string,     // Content
  ...                    // Action-specific fields
}
```

### Key Design Principles

1. **Action** = Which feature/handler (think "routing")
2. **Type** = What kind of message within that feature (think "event type")
3. **Context fields** = trial_id, conversation_id, etc. (think "parameters")

---

## Current Implementation

### Available Actions

#### 1. `manage_ie_split` - IE Criteria Splitting

Splits inclusion/exclusion criteria text into individual criteria using AI.

**Client Request:**
```json
{
  "action": "manage_ie_split",
  "trial_id": 123,
  "source_criteria": "Age >= 18 years. ECOG 0-1. Adequate organ function.",
  "confirm": true
}
```

**Server Responses:**
```json
// Progress update
{
  "type": "status",
  "action": "manage_ie_split",
  "message": "processing",
  "trial_id": 123
}

// Results streaming
{
  "type": "output",
  "action": "manage_ie_split",
  "message": "Split into 3 criteria",
  "trial_id": 123,
  "data": {
    "criteria": [
      {"id": 1, "text": "Age >= 18 years"},
      {"id": 2, "text": "ECOG 0-1"},
      {"id": 3, "text": "Adequate organ function"}
    ]
  }
}

// Completion
{
  "type": "done",
  "action": "manage_ie_split",
  "trial_id": 123
}
```

#### 2. `manage_ie_map` - IE Query Mapping

Maps IE criteria to database queries using AI.

**Client Request:**
```json
{
  "action": "manage_ie_map",
  "trial_id": 123,
  "criteria_id_list": {
    "inclusion": [1, 2, 3],
    "exclusion": [4, 5]
  },
  "generate_all": false,
  "batch_size": 10,
  "max_workers": 5
}
```

**Server Responses:**
```json
// Progress
{
  "type": "progress",
  "action": "manage_ie_map",
  "message": "Processing criteria 2 of 5",
  "trial_id": 123
}

// Results
{
  "type": "output",
  "action": "manage_ie_map",
  "message": "Query generated for criteria 2",
  "trial_id": 123,
  "data": {
    "criteria_id": 2,
    "query": "SELECT * FROM patients WHERE ecog_status IN (0, 1)"
  }
}

// Completion
{
  "type": "done",
  "action": "manage_ie_map",
  "trial_id": 123
}
```

---

## Implementation Details

### Backend Structure

```
src-backend-app/
├── _websocket/
│   ├── websocket_routes.py              # Main WebSocket endpoint
│   └── kitsa_admin_manage_ie/
│       ├── handler_ie_split_websocket.py   # IE split handler
│       └── handler_ie_map_websocket.py     # IE map handler
└── main.py                               # Registers websocket router
```

### WebSocket Route (`websocket_routes.py`)

```python
@websocket_router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    kitsa_access_token: Optional[str] = Cookie(None)
):
    # 1. Authenticate via cookie
    current_user = decode_token(kitsa_access_token)
    user_id = int(current_user['sub'])
    org_id = int(current_user.get('active_org_id'))
    
    # 2. Connect and get deterministic connection_id
    connection_id = await websocket_manager.connect(
        websocket, 
        kitsa_access_token,
        user_id=user_id,
        org_id=org_id
    )
    
    # 3. Listen for messages
    while True:
        client_message = json.loads(await websocket.receive_text())
        action = client_message.get('action')
        
        # 4. Route to handler based on action
        if action == 'manage_ie_split':
            from _websocket.kitsa_admin_manage_ie.handler_ie_split_websocket import handler
            await handler(client_message, connection_id, user_id, org_id)
        
        elif action == 'manage_ie_map':
            from _websocket.kitsa_admin_manage_ie.handler_ie_map_websocket import handler
            await handler(client_message, connection_id, user_id, org_id)
        
        else:
            # Unknown action
            await websocket_manager.send_message(
                connection_id,
                Message(type='error', message=f'Unknown action: {action}')
            )
```

### Handler Example (`handler_ie_split_websocket.py`)

```python
async def handler(
    client_message: dict,
    connection_id: str,
    user_id: int,
    org_id: Optional[int]
):
    # 1. Validate request
    trial_id = client_message.get('trial_id')
    if not trial_id:
        await websocket_manager.send_message(
            connection_id,
            Message(type='error', message='trial_id is required')
        )
        return
    
    # 2. Create form with validated data
    form = IESplitGenerateRequestForm(
        user_id=user_id,
        trial_id=trial_id,
        source_criteria=client_message.get('source_criteria'),
        confirm=client_message.get('confirm', True)
    )
    
    # 3. Process request (streams responses via connection_id)
    await handler_send_split_ws_message(form, connection_id)
```

### Key Design Features

1. **Modular Handlers**: Each action has its own handler file
2. **Validation**: Handlers validate their specific requirements
3. **Error Handling**: Consistent error messages with clear guidance
4. **Connection Management**: Centralized via `websocket_manager`
5. **Authentication**: Cookie-based JWT (no URL parameters needed)

---

## Frontend Implementation

### Single WebSocket Service

```typescript
// src/services/websocket.ts

class WebSocketService {
  private ws: WebSocket | null = null;
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 5;
  private messageHandlers: Map<string, Set<(data: any) => void>> = new Map();
  
  connect() {
    // Uses cookies for auth - no token in URL needed
    this.ws = new WebSocket('ws://localhost:8000/ws');
    
    this.ws.onopen = () => {
      console.log('✅ WebSocket connected');
      this.reconnectAttempts = 0;
    };
    
    this.ws.onmessage = (event) => {
      const message = JSON.parse(event.data);
      
      // Route by action first, then type
      const key = `${message.action}:${message.type}`;
      const handlers = this.messageHandlers.get(key);
      
      if (handlers) {
        handlers.forEach(handler => handler(message));
      }
    };
    
    this.ws.onclose = () => {
      console.log('🔌 WebSocket disconnected');
      this.reconnect();
    };
    
    this.ws.onerror = (error) => {
      console.error('❌ WebSocket error:', error);
    };
  }
  
  reconnect() {
    if (this.reconnectAttempts < this.maxReconnectAttempts) {
      this.reconnectAttempts++;
      const delay = 2000 * this.reconnectAttempts;
      console.log(`🔄 Reconnecting in ${delay}ms...`);
      setTimeout(() => this.connect(), delay);
    }
  }
  
  // Subscribe to specific action + type combinations
  on(action: string, type: string, handler: (data: any) => void) {
    const key = `${action}:${type}`;
    if (!this.messageHandlers.has(key)) {
      this.messageHandlers.set(key, new Set());
    }
    this.messageHandlers.get(key)!.add(handler);
    
    // Return unsubscribe function
    return () => this.off(action, type, handler);
  }
  
  off(action: string, type: string, handler: (data: any) => void) {
    const key = `${action}:${type}`;
    this.messageHandlers.get(key)?.delete(handler);
  }
  
  // Send method
  send(data: any) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(data));
    } else {
      console.error('WebSocket not connected');
    }
  }
  
  // Convenience methods for specific actions
  splitIECriteria(trialId: number, sourceCriteria: string) {
    this.send({
      action: 'manage_ie_split',
      trial_id: trialId,
      source_criteria: sourceCriteria,
      confirm: true
    });
  }
  
  mapIECriteria(trialId: number, criteriaIds: {inclusion: number[], exclusion: number[]}) {
    this.send({
      action: 'manage_ie_map',
      trial_id: trialId,
      criteria_id_list: criteriaIds,
      generate_all: false,
      batch_size: 10,
      max_workers: 5
    });
  }
}

export const websocketService = new WebSocketService();
```

### Usage in React Components

```typescript
// IE Split Component
import { websocketService } from '@/services/websocket';

function IESplitComponent({ trialId }: { trialId: number }) {
  const [status, setStatus] = useState('');
  const [results, setResults] = useState<any[]>([]);
  
  useEffect(() => {
    // Subscribe to split responses
    const unsubStatus = websocketService.on('manage_ie_split', 'status', (data) => {
      setStatus(data.message);
    });
    
    const unsubOutput = websocketService.on('manage_ie_split', 'output', (data) => {
      setResults(prev => [...prev, data]);
    });
    
    const unsubDone = websocketService.on('manage_ie_split', 'done', (data) => {
      setStatus('Complete');
      console.log('Split complete:', data);
    });
    
    const unsubError = websocketService.on('manage_ie_split', 'error', (data) => {
      console.error('Error:', data.message);
      alert(data.message);
    });
    
    // Cleanup subscriptions
    return () => {
      unsubStatus();
      unsubOutput();
      unsubDone();
      unsubError();
    };
  }, []);
  
  const handleSplit = (sourceCriteria: string) => {
    setResults([]);
    setStatus('Processing...');
    websocketService.splitIECriteria(trialId, sourceCriteria);
  };
  
  return (
    <div>
      <div>Status: {status}</div>
      <textarea onChange={(e) => handleSplit(e.target.value)} />
      <div>
        {results.map((result, i) => (
          <div key={i}>{result.message}</div>
        ))}
      </div>
    </div>
  );
}

// IE Map Component
function IEMapComponent({ trialId }: { trialId: number }) {
  const [progress, setProgress] = useState('');
  const [mappings, setMappings] = useState<any[]>([]);
  
  useEffect(() => {
    // Subscribe to map responses
    websocketService.on('manage_ie_map', 'progress', (data) => {
      setProgress(data.message);
    });
    
    websocketService.on('manage_ie_map', 'output', (data) => {
      setMappings(prev => [...prev, data]);
    });
    
    websocketService.on('manage_ie_map', 'done', (data) => {
      setProgress('Mapping complete');
    });
  }, []);
  
  const handleMap = (criteriaIds: any) => {
    setMappings([]);
    websocketService.mapIECriteria(trialId, criteriaIds);
  };
  
  return (
    <div>
      <div>Progress: {progress}</div>
      {/* UI for selecting criteria and triggering mapping */}
    </div>
  );
}
```

---

## Connection Management

### Deterministic Connection IDs

```
Format: ws-{org_id}-{user_id}-{uuid}

Examples:
- ws-123-456-abc123def  # With org
- ws-456-xyz789def      # Without org
```

**Benefits:**
1. **Reconnection**: Same user reconnecting gets predictable tracking
2. **Multi-tab**: Each tab gets unique UUID, all tracked under same user
3. **Debugging**: Connection IDs are meaningful and traceable
4. **Broadcasting**: Easy to send to all user's tabs via `send_to_user()`

### Graceful Shutdown

Server can notify clients before restarting:

```json
{
  "type": "server_shutdown",
  "action": "system_shutdown",
  "message": "Server is restarting. Reconnecting automatically..."
}
```

Frontend auto-reconnects after brief delay.

---

## Adding New Features

### Backend

**1. Create handler file:**
```python
# _websocket/my_feature/handler_my_action.py

async def handler(client_message: dict, connection_id: str, user_id: int, org_id: Optional[int]):
    # Validate
    if not client_message.get('required_field'):
        await websocket_manager.send_message(
            connection_id,
            Message(type='error', message='required_field is required')
        )
        return
    
    # Process and stream responses
    await websocket_manager.send_message(
        connection_id,
        Message(type='status', message='processing', action='my_action')
    )
    
    # ... do work ...
    
    await websocket_manager.send_message(
        connection_id,
        Message(type='done', action='my_action')
    )
```

**2. Register in websocket_routes.py:**
```python
elif action == 'my_action':
    from _websocket.my_feature.handler_my_action import handler
    await handler(client_message, connection_id, user_id, org_id)
```

### Frontend

**1. Add method to WebSocketService:**
```typescript
myAction(param1: string, param2: number) {
  this.send({
    action: 'my_action',
    required_field: param1,
    optional_field: param2
  });
}
```

**2. Subscribe in component:**
```typescript
useEffect(() => {
  websocketService.on('my_action', 'status', handleStatus);
  websocketService.on('my_action', 'output', handleOutput);
  websocketService.on('my_action', 'done', handleDone);
}, []);
```

---

## Planned Features

### Chat with AI Agents (Multi-deliverable support)

```json
// Request
{
  "action": "chat_message",
  "conversation_id": 123,
  "deliverable_id": 15,
  "message": "What are the study endpoints?"
}

// Responses
{
  "type": "thinking_delta",
  "action": "chat_message",
  "conversation_id": 123,
  "deliverable_id": 15,
  "message": "Let me analyze..."
}

{
  "type": "tool_call",
  "action": "chat_message",
  "conversation_id": 123,
  "deliverable_id": 15,
  "message": "Searching knowledge base..."
}

{
  "type": "output",
  "action": "chat_message",
  "conversation_id": 123,
  "deliverable_id": 15,
  "message": "The primary endpoint is...",
  "metadata": {
    "follow_up_questions": ["What about secondary endpoints?"],
    "references_list": ["NCT123456"]
  }
}

{
  "type": "done",
  "action": "chat_message",
  "conversation_id": 123,
  "deliverable_id": 15
}
```

### Real-time Notifications

```json
{
  "action": "notification",
  "type": "new",
  "title": "New comment on your post",
  "message": "John Doe commented on your post",
  "action_url": "/posts/123",
  "priority": "normal"
}
```

### LinkedIn-style Posts

```json
// Create post
{
  "action": "post_create",
  "content": "Exciting news about our trial!",
  "attachments": ["image1.jpg"]
}

// Broadcast to org
{
  "type": "post_update",
  "action": "post_broadcast",
  "post_id": 456,
  "user": { "id": 123, "name": "Dr. Smith" },
  "content": "Exciting news..."
}
```

### Presence & Typing Indicators

```json
// User status
{
  "action": "presence_update",
  "status": "online" | "away" | "offline"
}

// Typing indicator
{
  "action": "typing_indicator",
  "conversation_id": 123
}
```

---

## Comparison with Agentic Platform

### Similarities

1. **Single WebSocket endpoint** (`/ws`)
2. **Cookie-based authentication** (no URL params)
3. **Deterministic connection IDs**
4. **Action-based routing**
5. **Modular handler structure**

### Differences

| Feature | Main Site Backend | Agentic Platform |
|---------|-------------------|------------------|
| Primary use case | IE processing, planned chat/social | Chat with AI agents |
| Actions | `manage_ie_split`, `manage_ie_map` | `my_trials_deliverables_send_chat`, `my_trials_deliverables_get_chat_status` |
| Context | `trial_id` | `conversation_id`, `deliverable_id` |
| Response types | `status`, `progress`, `output`, `done`, `error` | `thinking_delta`, `tool_call`, `output`, `done`, `error` |

**Both architectures are compatible** - same underlying WebSocket infrastructure with different action handlers.

---

## Benefits Summary

### ✅ Efficiency
- **One connection per user** instead of multiple
- 100 users = 100 connections (not 400+)
- Lower server resource usage

### ✅ Scalability
- Easy to add new features (just add action handlers)
- No need for new WebSocket routes
- Handlers are independent and testable

### ✅ Maintainability
- Clear message protocol
- Consistent error handling
- Centralized connection management

### ✅ User Experience
- Fast real-time updates
- Works across page navigation
- Auto-reconnection built-in
- Multi-tab support

### ✅ Industry Standard
- Pattern used by Slack, Discord, LinkedIn, WhatsApp
- Well-understood architecture
- Easy for new developers to grasp

---

## Migration Guide

### From Old Multi-Endpoint Pattern

**Old code:**
```typescript
const ws1 = new WebSocket(`ws://server/manage/${trialId}/ws`);
const ws2 = new WebSocket(`ws://server/chat/${conversationId}/ws`);
const ws3 = new WebSocket(`ws://server/notifications/ws`);
```

**New code:**
```typescript
const ws = new WebSocket('ws://server/ws');  // One connection

// Send different actions
ws.send(JSON.stringify({ action: 'manage_ie_split', trial_id: trialId, ... }));
ws.send(JSON.stringify({ action: 'chat_message', conversation_id: conversationId, ... }));
ws.send(JSON.stringify({ action: 'notification_read', notification_id: 123 }));
```

### Backward Compatibility

During migration:
1. **Keep old endpoints** running (deprecated but functional)
2. **Add new `/ws` endpoint** with unified architecture
3. **Gradually migrate** features to new endpoint
4. **Eventually remove** old endpoints after full migration

---

## Best Practices

### 1. Always Include Context
```json
{
  "action": "my_action",
  "trial_id": 123,          // Include context
  "user_specific_data": ""  // So responses can be routed
}
```

### 2. Handle All Response Types
```typescript
websocketService.on('my_action', 'status', handleStatus);
websocketService.on('my_action', 'output', handleOutput);
websocketService.on('my_action', 'error', handleError);   // Don't forget!
websocketService.on('my_action', 'done', handleDone);
```

### 3. Validate Before Processing
```python
if not client_message.get('required_field'):
    await websocket_manager.send_message(
        connection_id,
        Message(type='error', message='Clear error message')
    )
    return
```

### 4. Always Send 'done' Message
```python
# Even on error, send done to signal completion
await websocket_manager.send_message(
    connection_id,
    Message(type='done', action='my_action')
)
```

### 5. Use Descriptive Action Names
```json
// ✅ Good
{ "action": "manage_ie_split" }
{ "action": "chat_send_message" }

// ❌ Bad
{ "action": "split" }
{ "action": "msg" }
```

---

## Troubleshooting

### Connection Issues

**Problem**: WebSocket won't connect

**Solutions:**
1. Check authentication cookie is present
2. Verify WebSocket URL (no trailing slash)
3. Check CORS settings for WebSocket upgrade
4. Check server logs for authentication errors

### Message Not Received

**Problem**: Sent message but no response

**Solutions:**
1. Check `action` field is spelled correctly
2. Verify all required fields are included
3. Check server logs for validation errors
4. Ensure handler is registered in `websocket_routes.py`

### Multi-tab Issues

**Problem**: Messages received in some tabs but not others

**Solution:**
- This is expected! `send_to_user()` broadcasts to ALL tabs
- If only one tab receives, check connection management
- Verify connection IDs in server logs

### Reconnection Not Working

**Problem**: Doesn't reconnect after disconnect

**Solutions:**
1. Check `WebSocketService.reconnect()` logic
2. Verify exponential backoff is not hitting max attempts
3. Check cookie is still valid (not expired)
4. Look for JavaScript errors preventing reconnection

---

## Summary

This unified WebSocket architecture provides:

- **One connection per user** for all real-time features
- **Action-based routing** for clean separation of concerns
- **Scalable design** that's easy to extend
- **Industry-standard pattern** used by major platforms
- **Backward compatible** migration path

The architecture is **production-ready** for IE processing and **designed to scale** to chat, notifications, social features, and more.
