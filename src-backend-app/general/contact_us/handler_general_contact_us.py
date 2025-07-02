import boto3
from botocore.exceptions import ClientError
import os
import logging
from pydantic import BaseModel, Field, EmailStr
from typing import Optional

# Import settings
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# Define Pydantic model for contact form data only
class ContactUsForm(BaseModel):
    # Required fields (no default, no Optional)
    name        : str 
    company     : str 
    role        : str 
    email       : EmailStr 
    message     : str
    
    # Optional fields (with default values or Optional)
    recipient: EmailStr = Field("contact@kitsa.com", description="Recipient email address")
    

    model_config = {
        "json_schema_extra": {
            "example": {
                "name": "John Doe",
                "company": "ABC Inc.",
                "role": "Provider",
                "email": "john.doe@example.com",
                "message": "Hello, I'm interested in your services.",
                "type": "Question",
                "recipient": "contact@kitsa.com"
            }
        }
    }

async def handler(request: ContactUsForm):
    try:
        # Get settings
        settings = get_settings()
        
        # Access fields directly - no need to check for existence since Pydantic validates
        name        = request.name
        company     = request.company
        role        = request.role
        email       = request.email
        message     = request.message
        recipient   = request.recipient
                
        logger.info(f"Processing contact form for {name} ({email})")
        
        # Prepare email content
        subject = f"Contact Form Submission from {settings.STAGE.upper()}"
        
        # Create email body with environment info
        email_body = f"""
        New contact form submission from the website ({settings.STAGE}):
        
        Name    : {name}
        Email   : {email}
        Company : {company}
        Role    : {role}
        
        Message:
        {message}
        """
        
        # Create HTML version of the email
        email_body_html = f"""
        <html>
        <head></head>
        <body>
            <h2>New contact form submission from the website ({settings.STAGE})</h2>
            <p><strong>Name:</strong> {name}</p>
            <p><strong>Email:</strong> {email}</p>
            <p><strong>Company:</strong> {company}</p>
            <p><strong>Role:</strong> {role}</p>
            <h3>Message:</h3>
            <p>{message}</p>
        </body>
        </html>
        """
        
        # Send email using AWS SES
        ses_client = boto3.client('ses', region_name= settings.ENV_REGION)
        
        response = ses_client.send_email(
            Source=recipient,
            Destination={
                'ToAddresses': [recipient]
            },
            Message={
                'Subject': {
                    'Data': subject
                },
                'Body': {
                    'Text': {
                        'Data': email_body
                    },
                    'Html': {
                        'Data': email_body_html
                    }
                }
            },
            ReplyToAddresses=[email]
        )
        
        logger.info(f"Email sent successfully, MessageId: {response.get('MessageId')}")
        
        # Return success response
        return {
            "statusCode": 200,
            "body": {
                "status": "success",
                "message": "Contact form submitted successfully",
                "messageId": response.get('MessageId')
            }
        }
        
    except ClientError as e:
        error_message = e.response['Error']['Message']
        logger.error(f"AWS SES error: {error_message}")
        return {
            "statusCode": 500,
            "body": {
                "status": "error",
                "message": f"Failed to send email: {error_message}"
            }
        }
    
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        return {
            "statusCode": 500,
            "body": {
                "status": "error",
                "message": f"An error occurred processing your request: {str(e)}"
            }
        }
    
if __name__ == "__main__":
    import asyncio

    request = ContactUsForm(
        name="John Doe",
        company="ABC Inc.",
        role="Provider",
        email="john.doe@example.com",
        message="Hello, I'm interested in your services.",
        recipient="rohit@kitsa.ai"
    )
    result = asyncio.run(handler(request))
    print(result)