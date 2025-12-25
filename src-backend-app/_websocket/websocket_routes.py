"""
WebSocket Routes

Central WebSocket endpoint for all real-time features.
"""
import json
import logging
from typing import Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Cookie

from common.utils.utils_websocket import websocket_manager, Message
from common.auth.jwt_utils import decode_token

logger = logging.getLogger(__name__)

websocket_router = APIRouter()

# Maximum message size (1MB) to prevent memory issues
MAX_MESSAGE_SIZE = 1024 * 1024  # 1MB


@websocket_router.websocket("")
async def websocket_endpoint(
    websocket: WebSocket,
    kitsa_access_token: Optional[str] = Cookie(None)
):
    """
    Global WebSocket endpoint for all real-time features.
    
    AUTHENTICATION:
    - Uses cookie-based JWT authentication (kitsa_access_token)
    - No URL parameters needed - all auth via cookies
    
    LIFECYCLE:
    1. Connect → Handshake sent
    2. Receive client messages
    3. Route to appropriate handler based on action
    4. Stream responses back to client
    5. Disconnect → Cleanup
    
    MESSAGE FORMAT (Client → Server):
    {
        "action": "manage_ie_split",  // Which handler to route to
        "trial_id": 123,
        "source_criteria": "...",
        ...
    }
    
    MESSAGE FORMAT (Server → Client):
    {
        "type": "status|thinking_delta|output|error|done",
        "action": "manage_ie_split",
        "message": "...",
        "trial_id": 123,
        ...
    }
    """
    connection_id = None
    
    try:
        # Validate authentication first
        if not kitsa_access_token:
            # Can't connect without auth
            await websocket.accept()
            await websocket.send_json({
                "type": "error",
                "message": "Authentication required. Please log in."
            })
            await websocket.close(code=1008, reason="Authentication required")
            return
        
        # Decode token to get user info
        current_user = decode_token(kitsa_access_token)
        if not current_user or not current_user.get('sub'):
            await websocket.accept()
            await websocket.send_json({
                "type": "error",
                "message": "Invalid or expired authentication token"
            })
            await websocket.close(code=1008, reason="Invalid token")
            return
        
        # Extract user_id and org_id from token
        user_id = int(current_user['sub'])
        org_id = current_user.get('active_org_id')
        if org_id:
            org_id = int(org_id)
        
        # Connect and send handshake (connect() extracts user_id/org_id from token internally)
        connection_id = await websocket_manager.connect(
            websocket,
            kitsa_access_token
        )
        
        logger.info(
            f"WebSocket connected: connection_id={connection_id}, "
            f"user_id={user_id}, org_id={org_id}"
        )
        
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
            
            # Parse JSON
            try:
                client_message = json.loads(data)
            except json.JSONDecodeError as e:
                await websocket_manager.send_message(
                    connection_id,
                    Message(
                        type='error',
                        message=f'Invalid JSON: {str(e)}'
                    )
                )
                continue
            
            # Validate action field
            action = client_message.get('action')
            if not isinstance(action, str):
                await websocket_manager.send_message(
                    connection_id,
                    Message(
                        type='error',
                        message=f"Invalid action field: {action}"
                    )
                )
                continue
            
            # Route to appropriate handler based on action
            try:
                if action == 'manage_ie_split':
                    from _websocket.kitsa_admin_manage_ie.handler_ie_split_websocket import handler
                    await handler(
                        client_message=client_message,
                        connection_id=connection_id,
                        user_id=user_id,
                        org_id=org_id
                    )
                
                elif action == 'manage_ie_map':
                    from _websocket.kitsa_admin_manage_ie.handler_ie_map_websocket import handler
                    await handler(
                        client_message=client_message,
                        connection_id=connection_id,
                        user_id=user_id,
                        org_id=org_id
                    )
                
                else:
                    await websocket_manager.send_message(
                        connection_id,
                        Message(
                            type='error',
                            message=f"Unknown action: {action}. Available actions: manage_ie_split, manage_ie_map"
                        )
                    )
            
            except Exception as e:
                logger.error(f"Error handling action '{action}': {str(e)}", exc_info=True)
                await websocket_manager.send_message(
                    connection_id,
                    Message(
                        type='error',
                        message=f"Error processing request: {str(e)}"
                    )
                )
    
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected: connection_id={connection_id}")
        if connection_id:
            websocket_manager.disconnect(connection_id)
    
    except Exception as e:
        logger.error(f"Unexpected WebSocket error: {str(e)}", exc_info=True)
        if connection_id:
            websocket_manager.disconnect(connection_id)
        try:
            await websocket.close(code=1011, reason="Internal server error")
        except:
            pass
