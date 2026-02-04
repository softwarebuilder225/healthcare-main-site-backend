"""
WebSocket handler for getting user feed

PURPOSE:
- Get personalized feed via WebSocket
- Uses same caching as REST endpoint
- Supports pagination

USAGE:
Frontend sends:
{
    "action": "social_feed_get",
    "page": 0,
    "limit": 20,
    "request_id": "uuid"  // optional
}

Backend responds:
{
    "type": "feed_data",
    "action": "social_feed_get",
    "data": [...],  // Array of posts
    "pagination": {...},
    "request_id": "uuid"  // if provided
}
"""
import logging
from typing import Optional
from pydantic import BaseModel, Field

from common.utils.utils_websocket import get_websocket_db_session, websocket_manager, Message
from social.posts.feed.handler_social_posts_feed_get import handler as handler_feed_get, FeedRequest

logger = logging.getLogger(__name__)


class FeedGetForm(BaseModel):
    """Form for getting feed via WebSocket"""
    action: str
    page: int = Field(0, ge=0, description="Page number (0-based)")
    limit: int = Field(20, ge=1, le=100, description="Posts per page")
    request_id: Optional[str] = Field(None, description="Optional request ID for tracking")
    
    class Config:
        extra = "ignore"


async def handler(
    form: FeedGetForm,
    connection_id: str,
    user_id: int,
    org_id: Optional[int]
) -> None:
    """
    WebSocket handler for getting user feed
    
    FLOW:
    1. Call existing feed handler (reuses REST logic and caching)
    2. Send feed data via WebSocket
    3. Handles errors gracefully
    
    CACHING:
    - Uses same cache as REST endpoint (3 minute TTL)
    - Cache key: social/feed:user_id={user_id}:hash=...
    - Shared cache between REST and WebSocket
    """
    try:
        async with get_websocket_db_session(connection_id, send_error_on_exception=False) as db_session:
            # Create request for existing handler
            feed_request = FeedRequest(
                user_id=user_id,
                page=form.page,
                limit=form.limit
            )
            
            # Call existing handler (uses caching)
            result = await handler_feed_get(feed_request, db_session)
            
            # Extract data from StandardResponse
            feed_data = []
            pagination = {}
            
            if hasattr(result, 'data'):
                feed_data = result.data if result.data else []
            if hasattr(result, 'pagination'):
                pagination = result.pagination
            
            # Send response via WebSocket
            response_data = {
                "type": "feed_data",
                "action": "social_feed_get",
                "data": feed_data,
                "pagination": pagination
            }
            
            # Add request_id if provided
            if form.request_id:
                response_data["request_id"] = form.request_id
            
            await websocket_manager.send_message(connection_id, Message(**response_data))
            
            logger.info(
                f"Sent feed data to user {user_id}: "
                f"{len(feed_data)} posts, page {form.page}"
            )
    
    except Exception as e:
        logger.error(f"Error getting feed: {str(e)}", exc_info=True)
        
        error_data = {
            "type": "error",
            "action": "social_feed_get",
            "message": f"Failed to get feed: {str(e)}"
        }
        
        if form.request_id:
            error_data["request_id"] = form.request_id
        
        await websocket_manager.send_message(connection_id, Message(**error_data))
