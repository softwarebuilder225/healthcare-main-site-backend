"""
WebSocket handler for subscribing to feed updates

PURPOSE:
- Subscribe to real-time post updates from followed users/orgs
- No polling needed - get instant notifications

USAGE:
Frontend sends:
{
    "action": "social_feed_subscribe",
    "request_id": "uuid"  // optional
}

Backend responds:
{
    "type": "feed_subscribed",
    "action": "social_feed_subscribe",
    "status": "subscribed",
    "request_id": "uuid"  // if provided
}

Future server pushes (when posts created/edited/deleted):
{
    "type": "post_created|post_edited|post_deleted",
    "action": "social_feed_push",
    "data": {...}  // Post data
}
"""
import logging
from typing import Optional
from pydantic import BaseModel, Field

from common.utils.utils_websocket import websocket_manager, Message

logger = logging.getLogger(__name__)


class FeedSubscribeForm(BaseModel):
    """Form for subscribing to feed updates"""
    action: str
    request_id: Optional[str] = Field(None, description="Optional request ID for tracking")
    
    class Config:
        extra = "ignore"


async def handler(
    form: FeedSubscribeForm,
    db_m,
    connection_id: str,
    user_id: int,
    org_id: Optional[int]
) -> None:
    """
    WebSocket handler for subscribing to feed updates
    
    Note: No database needed - subscription is implicit when user connects.
    
    Args:
        form: Validated subscription request form
        db_m: Website database session (available if needed in future)
        connection_id: WebSocket connection ID
        user_id: Current user ID
        org_id: Current organization ID
    
    NOTE: Subscription is implicit when user connects to WebSocket.
    This endpoint just confirms subscription and can be used to:
    - Test connection is alive
    - Confirm user wants real-time updates
    - Future: Set subscription preferences (e.g., notify for specific post types)
    
    REAL-TIME UPDATES:
    - When followed user/org creates post: Push to all followers
    - When followed user/org edits post: Push update to all followers  
    - When followed user/org deletes post: Push deletion to all followers
    - Implementation: See utils_push_to_followers.py
    """
    try:
        # Confirm subscription (connection already tracked by websocket_manager)
        response_data = {
            "type": "feed_subscribed",
            "action": "social_feed_subscribe",
            "status": "subscribed",
            "message": "You will receive real-time updates when followed users/orgs post"
        }
        
        if form.request_id:
            response_data["request_id"] = form.request_id
        
        await websocket_manager.send_message(connection_id, Message(**response_data))
        
        logger.info(f"User {user_id} subscribed to social feed updates")
    
    except Exception as e:
        logger.error(f"Error subscribing to feed: {str(e)}", exc_info=True)
        
        error_data = {
            "type": "error",
            "action": "social_feed_subscribe",
            "message": f"Failed to subscribe to feed: {str(e)}"
        }
        
        if form.request_id:
            error_data["request_id"] = form.request_id
        
        await websocket_manager.send_message(connection_id, Message(**error_data))
