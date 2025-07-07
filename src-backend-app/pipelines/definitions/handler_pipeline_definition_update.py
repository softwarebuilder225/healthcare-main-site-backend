import logging
from typing import Optional
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.future import select

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import (
    KitsaOperationsPipelineDefinition, KitsaOperationsPipelineStageDefinition
)
from common.sqlalchemy_models.user.user import User


# Set up logging
logger = logging.getLogger(__name__)


class StageDefinitionForm(BaseModel):
    stage_id: str = Field(..., min_length=2, max_length=255)
    stage_name: str = Field(..., min_length=2, max_length=255)
    stage_description: Optional[str] = None
    display_order: Optional[int] = None  # Will be set in handler
    stage_run_config: dict = Field(...)


# Define request model
class UpdatePipelineDefintionForm(BaseModel):
    """Organization creation request model"""
    pipeline_name   : str = Field(..., min_length=2, max_length=255, description="Human readable pipeline name")
    resource_config : dict = Field(..., description="Configuration for the pipeline resources")

    model_config = {
        "use_enum_values": False,
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "pipeline_name": "Refresh Ctgov AACT Data",
                "resource_config": {
                    "cpu": 2048,
                    "memory": 4096
                },
                "stages": [
                    {
                        "stage_id": "stage-1",
                        "stage_name": "first demo stage",
                        "stage_description": "never mind this",
                        "stage_run_config": {
                            "first": "1",
                            "second": 2
                        }
                    }
                ]
            }
        }
    }


async def handler(pipeline_id: str, form: UpdatePipelineDefintionForm, db: DBSession, user_id: Optional[int] = None) -> StandardResponse:
    """
    Update an existing pipeline definition in the Kitsa Operations database.
    """
    try:
        # Fetch the existing pipeline definition
        logger.debug(f"Fetching pipeline definition with pipeline_id={pipeline_id}...")
        result = await db.execute(
            select(KitsaOperationsPipelineDefinition).where(KitsaOperationsPipelineDefinition.pipeline_id == pipeline_id)
        )
        pipeline_definition = result.scalar_one_or_none()
        if not pipeline_definition:
            logger.warning(f"Pipeline Definition not found: {pipeline_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pipeline Definition not found"
            )

        # Update pipeline fields
        pipeline_definition.pipeline_name = form.pipeline_name
        pipeline_definition.resource_config = form.resource_config
        pipeline_definition.updated_by = user_id

        # --- Stage update logic ---
        # Fetch existing stages
        existing_stages = {s.stage_id: s for s in pipeline_definition.stage_definitions}

        # Prepare new/updated stages
        new_stage_ids = set()
        updated_stages = []
        for idx, stage_form in enumerate(form.stages, start=1):
            new_stage_ids.add(stage_form.stage_id)
            if stage_form.stage_id in existing_stages:
                # Update existing stage
                stage = existing_stages[stage_form.stage_id]
                stage.stage_name = stage_form.stage_name
                stage.stage_description = stage_form.stage_description
                stage.display_order = idx
                stage.stage_run_config = stage_form.stage_run_config
                updated_stages.append(stage)
            else:
                # Create new stage
                stage = KitsaOperationsPipelineStageDefinition(
                    pipeline_id=pipeline_id,
                    stage_id=stage_form.stage_id,
                    stage_name=stage_form.stage_name,
                    stage_description=stage_form.stage_description,
                    display_order=idx,
                    stage_run_config=stage_form.stage_run_config,
                    details={},
                    tags=[],
                    notes=None
                )
                db.add(stage)
                updated_stages.append(stage)

        # Remove stages not in the new list
        for stage_id, stage in existing_stages.items():
            if stage_id not in new_stage_ids:
                await db.delete(stage)

        # Reassign display_order to be sequential
        for idx, stage in enumerate(sorted(updated_stages, key=lambda s: s.display_order), start=1):
            stage.display_order = idx

        await db.commit()
        await db.refresh(pipeline_definition)

        # Return the updated pipeline definition details
        logger.info(f"Pipeline Definition updated successfully: {pipeline_definition.pipeline_id}")

        # Fetch updated stages for response
        result = await db.execute(
            select(KitsaOperationsPipelineStageDefinition).where(
                KitsaOperationsPipelineStageDefinition.pipeline_id == pipeline_id
            ).order_by(KitsaOperationsPipelineStageDefinition.display_order)
        )
        stages = result.scalars().all()

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Pipeline Definition updated successfully",
            data={
                "id": pipeline_definition.id,
                "pipeline_id": pipeline_definition.pipeline_id,
                "pipeline_name": pipeline_definition.pipeline_name,
                "resource_config": pipeline_definition.resource_config,
                "created_at": str(pipeline_definition.created_at),
                "updated_at": str(pipeline_definition.updated_at),
                "stages": [
                    {
                        "id": s.id,
                        "stage_id": s.stage_id,
                        "stage_name": s.stage_name,
                        "stage_description": s.stage_description,
                        "display_order": s.display_order,
                        "stage_run_config": s.stage_run_config
                    } for s in stages
                ]
            }
        )

    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating pipeline definition: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating pipeline definition"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating pipeline definition: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while updating pipeline definition"
        )
