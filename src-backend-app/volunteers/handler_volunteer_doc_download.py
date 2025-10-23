import boto3
import logging
from typing import Optional
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from botocore.exceptions import ClientError, BotoCoreError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.config_settings import get_settings


logger = logging.getLogger(__name__)


class GetDocumentUrlForm(BaseModel):
    """Request parameters for getting document signed URL"""
    s3_key      : str = Field(..., description="S3 key of the document")
    user_id     : int = Field(None, description="User ID making the request")
    org_id      : int = Field(None, description="Organization ID")
    expires_in  : int = Field(default=3600, ge=60, le=604800, description="URL expiration time in seconds (default: 1 hour, max: 7 days)")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "s3_key": "org/kitsa/100/NCT02760030/20241001153110/report.pdf",
                "expires_in": 3600
            }
        }
    }


async def get_document_signed_url(form: GetDocumentUrlForm, db: DBSession) -> dict:
    """
    Generate a presigned URL for accessing a document in S3
    """
    try:
        # Get settings
        settings = get_settings()

        ssm = boto3.client('ssm', region_name=settings.ENV_REGION)
        bucket_name = ssm.get_parameter(Name=f'/{settings.PROJECT_NAME}/{settings.STAGE}/s3/portal/datastore/bucket_name').get('Parameter',{}).get('Value')

        if not bucket_name:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="S3 bucket name not configured"
            )
        
        # Validate that the key exists (optional but recommended)
        s3_client = boto3.client('s3', region_name=settings.ENV_REGION)
        
        try:
            s3_client.head_object(Bucket=bucket_name, Key=form.s3_key)
        except ClientError as e:
            if e.response['Error']['Code'] == '404':
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Document not found: {form.s3_key}"
                )
            else:
                logger.error(f"Error checking document existence: {e}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Error accessing document"
                )
        
        # Generate presigned URL
        presigned_url = s3_client.generate_presigned_url(
            'get_object',
            Params={
                'Bucket': bucket_name,
                'Key': form.s3_key
            },
            ExpiresIn=form.expires_in
        )
        
        return {
            's3_key': form.s3_key,
            'presigned_url': presigned_url,
            'expires_in': form.expires_in,
            'bucket': bucket_name
        }
        
    except HTTPException:
        raise
    except ClientError as e:
        error_code = e.response['Error']['Code']
        logger.error(f"AWS ClientError generating presigned URL: {error_code} - {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"AWS error: {error_code}"
        )
    except BotoCoreError as e:
        logger.error(f"BotoCoreError generating presigned URL: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error communicating with AWS"
        )
    except Exception as e:
        logger.error(f"Unexpected error generating presigned URL: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred generating document URL"
        )


async def handler(form: GetDocumentUrlForm, db: DBSession):
    """
    Generate a presigned URL for document access.
    Returns a temporary URL that can be used to download the document.
    """
    try:
        url_data = await get_document_signed_url(form, db)
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Document URL generated successfully",
            data=url_data
        )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in handler: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred generating document URL"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetDocumentUrlForm(
        user_id=47,
        org_id=1,
        s3_key="public/site_profile/KS-330BF644/1/496fb1fc-1740-47f2-9b4b-2efecc1b71e2/photo_medium.webp",
        expires_in=3600
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
