from fastapi import APIRouter
from pydantic import BaseModel
from typing import Dict, Any


from website_util.contact_us.handler_website_util_contact_us import handler as handler_website_util_contact_us, ContactUsForm


# Create router with prefix and tag
website_util_router = APIRouter()

class APIEvent(BaseModel):
    context: Dict[str, Any]
    body: Dict[str, Any]

# Contact US Route
@website_util_router.post(
        "/contact_us",
       summary = "Contact Us form for the website"
        )
async def main(
    request: ContactUsForm
    ):
    """
    Submit a contact form request
    
    - **name**: Full name (required)
    - **company**: Valid email address (required)
    - **role**: The message content (required)
    - **email**: Category of inquiry (required)
    - **message**: Category of inquiry (required)
    - **recipient**: Category of inquiry (optional) - By Default mails are sent to contact@kitsa.com
    """
    return await handler_website_util_contact_us(request)
