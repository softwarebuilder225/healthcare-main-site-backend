"""
Unified WebSocket Routes for Real-time Features

This module provides a single WebSocket endpoint for all real-time functionality.
"""
import json
import asyncio
import logging
from typing import Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Cookie

from common.utils.utils_websocket import websocket_manager, Message
from common.auth.jwt_utils import decode_token
from common.db.multi_db_session import get_multi_db_session

logger = logging.getLogger(__name__)

websocket_router = APIRouter()

# Maximum message size (1MB) to prevent memory issues
MAX_MESSAGE_SIZE = 1024 * 1024  # 1MB


@websocket_router.websocket("")
async def websocket_endpoint(
    websocket: WebSocket,
    kitsa_access_token: Optional[str] = Cookie(None),
):
    """
    Unified WebSocket endpoint for all real-time features.
    
    Connection ID format: ws-{org_id}-{user_id}-{uuid} or ws-{user_id}-{uuid}
    - Supports multiple tabs per user
    - Messages broadcast to all user's tabs
    
    Actions Supported:
    - manage_ie_split: AI-powered IE criteria splitting
    - manage_ie_map: AI-powered IE criteria mapping
    - social_feed_get: Get personalized feed (with caching)
    - social_feed_subscribe: Subscribe to real-time post updates
    
    Client sends: {"action": "social_feed_get", "page": 0, "limit": 20}
    Server streams: {"type": "feed_data", "action": "social_feed_get", "data": [...]}
    """
    connection_id = None
    current_user = None

    effective_token = kitsa_access_token

    try:
        # Connect and get deterministic connection_id
        connection_id = await websocket_manager.connect(websocket, effective_token)

        # Validate token
        if not effective_token:
            await websocket_manager.send_message(
                connection_id,
                Message(type='error', message='Authentication required')
            )
            websocket_manager.disconnect(connection_id)
            return

        try:
            current_user = decode_token(effective_token)
        except Exception as token_err:
            # Covers old HS256 tokens (no kid), expired tokens, signature failures, etc.
            logger.warning(f"WebSocket token invalid for connection {connection_id}: {token_err}")
            await websocket_manager.send_message(
                connection_id,
                Message(type='error', message='Invalid or expired token - please log in again')
            )
            websocket_manager.disconnect(connection_id)
            return
        if not current_user or not current_user.get('sub'):
            await websocket_manager.send_message(
                connection_id,
                Message(type='error', message='Invalid token')
            )
            websocket_manager.disconnect(connection_id)
            return
        
        user_id = int(current_user['sub'])  # Convert to int for DB comparison
        org_id = int(current_user.get('active_org_id')) if current_user.get('active_org_id') else None
        
        logger.info(f"WebSocket connected: connection_id={connection_id}, user_id={user_id}, org_id={org_id}")
        
        # Listen for messages
        while True:
            # Receive raw text data
            data = await websocket.receive_text()
            
            # Check message size
            if len(data) > MAX_MESSAGE_SIZE:
                await websocket_manager.send_message(
                    connection_id,
                    Message(
                        type='error',
                        message=f'Message too large. Maximum size is {MAX_MESSAGE_SIZE / 1024}KB'
                    )
                )
                continue
            
            try:
                client_message = json.loads(data)
            except json.JSONDecodeError as e:
                await websocket_manager.send_message(
                    connection_id,
                    Message(type='error', message=f'Invalid JSON: {str(e)}')
                )
                logger.warning(f"Invalid JSON from connection {connection_id}: {e}")
                continue
            
            action = client_message.get('action')
            
            # Route to appropriate handler based on action (similar to REST API routing)
            if action == 'manage_ie_split':
                asyncio.create_task(
                    handle_manage_ie_split(client_message, connection_id, user_id, org_id)
                )
            elif action == 'manage_ie_map':
                asyncio.create_task(
                    handle_manage_ie_map(client_message, connection_id, user_id, org_id)
                )
            elif action == 'social_feed_get':
                asyncio.create_task(
                    handle_social_feed_get(client_message, connection_id, user_id, org_id)
                )
            elif action == 'social_feed_subscribe':
                asyncio.create_task(
                    handle_social_feed_subscribe(client_message, connection_id, user_id, org_id)
                )
            else:
                await websocket_manager.send_message(
                    connection_id,
                    Message(type='error', message=f'Unknown action: {action}')
                )
    
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected: connection_id={connection_id}")
        if connection_id:
            websocket_manager.disconnect(connection_id)
    
    except Exception as e:
        logger.error(f"WebSocket error for connection_id={connection_id}: {e}", exc_info=True)
        if connection_id:
            websocket_manager.disconnect(connection_id)
            try:
                await websocket.close()
            except:
                pass


# ============================================================================
# ACTION HANDLERS (Structured like REST API handlers)
# ============================================================================

async def handle_manage_ie_split(
    message: dict,
    connection_id: str,
    user_id: int,
    org_id: Optional[int]
):
    """
    Handle manage_ie_split action.
    
    Expected action:
    {
        "action": "manage_ie_split",
        "trial_id": 123,
        "source_criteria": "...",
        ...
    }
    
    Streams: status, thinking_delta, output, done messages
    """
    try:
        from _websocket.kitsa_admin_manage_ie.handler_ie_split_websocket import handler
        
        # Get database session and pass to handler (explicit control)
        async with get_multi_db_session("website") as db_m:
            await handler(
                client_message=message,
                db_m=db_m,
                connection_id=connection_id,
                user_id=user_id,
                org_id=org_id
            )
        
    except Exception as e:
        logger.error(f"Error handling manage_ie_split: {e}", exc_info=True)
        await websocket_manager.send_message(
            connection_id,
            Message(type='error', message=f'Failed to process IE split: {str(e)}')
        )


async def handle_manage_ie_map(
    message: dict,
    connection_id: str,
    user_id: int,
    org_id: Optional[int]
):
    """
    Handle manage_ie_map action.
    
    Expected action:
    {
        "action": "manage_ie_map",
        "trial_id": 123,
        ...
    }
    
    Streams: status, thinking_delta, output, done messages
    """
    try:
        from _websocket.kitsa_admin_manage_ie.handler_ie_map_websocket import handler
        
        # Get database session and pass to handler (explicit control)
        async with get_multi_db_session("website") as db_m:
            await handler(
                client_message=message,
                db_m=db_m,
                connection_id=connection_id,
                user_id=user_id,
                org_id=org_id
            )
        
    except Exception as e:
        logger.error(f"Error handling manage_ie_map: {e}", exc_info=True)
        await websocket_manager.send_message(
            connection_id,
            Message(type='error', message=f'Failed to process IE map: {str(e)}')
        )


async def handle_social_feed_get(
    message: dict,
    connection_id: str,
    user_id: int,
    org_id: Optional[int]
):
    """
    Handle social_feed_get action.
    
    Expected action:
    {
        "action": "social_feed_get",
        "page": 0,
        "limit": 20,
        "request_id": "uuid"  // optional
    }
    
    Response: feed_data with posts array and pagination
    """
    try:
        from _websocket.social.handler_feed_get import handler, FeedGetForm
        from pydantic import ValidationError
        
        # Parse and validate client message into Pydantic form
        form = FeedGetForm(**message)
        
        # Get database session (feed handler needs it for queries)
        async with get_multi_db_session("website") as db_m:
            # Call handler with validated form and database session
            await handler(form, db_m, connection_id, user_id, org_id)
        
    except ValidationError as e:
        # Pydantic validation failed
        logger.warning(f"Validation error  for social_feed_get: {e}")
        await websocket_manager.send_message(
            connection_id,
            Message(type='error', action='social_feed_get', message=f'Invalid request: {str(e)}')
        )
        
    except Exception as e:
        # Handler execution failed
        logger.error(f"Error handling social_feed_get: {e}", exc_info=True)
        await websocket_manager.send_message(
            connection_id,
            Message(type='error', action='social_feed_get', message=f'Failed to get feed: {str(e)}')
        )


async def handle_social_feed_subscribe(
    message: dict,
    connection_id: str,
    user_id: int,
    org_id: Optional[int]
):
    """
    Handle social_feed_subscribe action.
    
    Expected action:
    {
        "action": "social_feed_subscribe",
        "request_id": "uuid"  // optional
    }
    
    Response:
    {
        "type": "feed_subscribed",
        "action": "social_feed_subscribe",
        "status": "subscribed"
    }
    """
    try:
        from _websocket.social.handler_feed_subscribe import handler, FeedSubscribeForm
        from pydantic import ValidationError
        
        # Parse and validate client message into Pydantic form
        form = FeedSubscribeForm(**message)
        
        # Call handler with validated form
        await handler(form, connection_id, user_id, org_id)
        
    except ValidationError as e:
        # Pydantic validation failed
        logger.warning(f"Validation error for social_feed_subscribe: {e}")
        await websocket_manager.send_message(
            connection_id,
            Message(type='error', action='social_feed_subscribe', message=f'Invalid request: {str(e)}')
        )
        
    except Exception as e:
        # Handler execution failed
        logger.error(f"Error handling social_feed_subscribe: {e}", exc_info=True)
        await websocket_manager.send_message(
            connection_id,
            Message(type='error', action='social_feed_subscribe', message=f'Failed to subscribe: {str(e)}')
        )
