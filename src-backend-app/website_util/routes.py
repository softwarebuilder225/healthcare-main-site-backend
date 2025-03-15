# smart_match/routes.py
from fastapi import APIRouter, Depends
from .contact_us.handler_website_util_contact_us import handler_website_util_contact_us


# Create router with prefix and tag
router = APIRouter(prefix="/website_util", tags=["Website Utilities"])

# Contact US Route
@router.post("/contact_us")
async def handler_website_util_contact_us(event: dict):
    return await handler_website_util_contact_us()
