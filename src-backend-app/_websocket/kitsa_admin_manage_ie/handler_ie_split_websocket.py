"""
WebSocket Handler for IE Split Generation

Handles real-time IE criteria split generation with streaming progress.
"""
import logging
from typing import Optional

from common.utils.utils_websocket import websocket_manager, Message

logger = logging.getLogger(__name__)


async def handler(
    client_message: dict,
    db_m,
    connection_id: str,
    user_id: int,
    org_id: Optional[int]
):
    """
    Handle IE split generation via WebSocket.
    
    Uses passed db_m session which is then passed to internal handler.
    This ensures explicit control over database session management from the route level.
    
    Args:
        client_message: Client request data
        db_m: Website database session (passed to internal handler)
        connection_id: WebSocket connection ID
        user_id: Current user ID
        org_id: Current organization ID
    
    Client sends:
    {
        "action": "manage_ie_split",
        "trial_id": 123,
        "source_criteria": "inclusion_criteria_text...",
        "confirm": true
    }
    
    Server streams:
    - type: "status" - Processing status
    - type: "progress" - Progress updates
    - type: "output" - Split results
    - type: "done" - Completion signal
    - type: "error" - Error messages
    """
    from kitsa_admin.ie.split.generate.handler_kitsa_admin_ie_split_generate import (
        IESplitGenerateRequestForm,
        handler_send_split_ws_message
    )
    
    # Validate required fields
    trial_id = client_message.get('trial_id')
    source_criteria = client_message.get('source_criteria')
    
    if not trial_id:
        await websocket_manager.send_message(
            connection_id,
            Message(
                type='error',
                message='trial_id is required for IE split generation'
            )
        )
        return
    
    if not source_criteria:
        await websocket_manager.send_message(
            connection_id,
            Message(
                type='error',
                message='source_criteria is required for IE split generation'
            )
        )
        return
    
    # Create form
    form = IESplitGenerateRequestForm(
        user_id=user_id,
        trial_id=trial_id,
        source_criteria=source_criteria,
        confirm=client_message.get('confirm', True)
    )
    
    # Process the request (handler will stream messages via connection_id)
    await handler_send_split_ws_message(form, connection_id, db_m)
