"""
WebSocket Handler for IE Query Mapping

Handles real-time IE criteria query mapping with streaming progress.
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
    Handle IE query mapping generation via WebSocket.
    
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
    
    Server streams:
    - type: "status" - Processing status
    - type: "progress" - Progress updates
    - type: "output" - Mapping results
    - type: "done" - Completion signal
    - type: "error" - Error messages
    """
    from kitsa_admin.ie.criteria_query_map.generate.handler_kitsa_admin_ie_cqm_generate import (
        IECQMGenerateRequestForm,
        handler_send_map_ws_message
    )
    
    # Validate required fields
    trial_id = client_message.get('trial_id')
    
    if not trial_id:
        await websocket_manager.send_message(
            connection_id,
            Message(
                type='error',
                message='trial_id is required for IE query mapping'
            )
        )
        return
    
    # Create form
    form = IECQMGenerateRequestForm(
        user_id=user_id,
        trial_id=trial_id,
        criteria_id_list=client_message.get('criteria_id_list'),
        generate_all=client_message.get('generate_all', False),
        batch_size=client_message.get('batch_size', 10),
        max_workers=client_message.get('max_workers', 5)
    )
    
    # Process the request (handler will stream messages via connection_id)
    await handler_send_map_ws_message(form, connection_id, db_m)
