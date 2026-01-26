"""
Shared validation and utility functions for post creation and editing.
"""
import logging
from typing import List
from fastapi import HTTPException, status

logger = logging.getLogger(__name__)


def validate_tags(tags: List[str]) -> List[str]:
    """
    Validate tags list.
    
    Args:
        tags: List of tags
        
    Returns:
        List of validated tags
        
    Raises:
        HTTPException if validation fails
    """
    if not tags:
        return []
    
    if len(tags) > 20:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 20 tags allowed per post"
        )
    
    for tag in tags:
        if len(tag) > 50:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Tag '{tag}' exceeds maximum length of 50 characters"
            )
    
    return tags
