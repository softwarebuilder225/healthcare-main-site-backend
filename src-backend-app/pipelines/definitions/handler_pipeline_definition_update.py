import logging
from typing import List, Optional
from collections import defaultdict
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.future import select

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import (
    PipelineDefinition, PipelineStageDefinition, PipelineParameter, PipelineStageParameterAssociation, ParameterType,
)
from common.sqlalchemy_models.user.user import User

from common.models.pipeline_models import PipelineParameterForm, StageDefinitionForm, UpdatePipelineParameterForm


logger = logging.getLogger(__name__)


# Define request model
class UpdatePipelineDefintionForm(BaseModel):
    """Organization creation request model"""
    pipeline_name   : str = Field(..., min_length=2, max_length=255, description="Human readable pipeline name")
    ecs_params      : str = Field(..., min_length=2, max_length=255, description="SSM Parameter name for task definitions")
    resource_config : dict = Field(..., description="Configuration for the pipeline resources")
    parameters      : Optional[List[PipelineParameterForm]] = Field(
        default_factory=list,
        description="List of pipeline parameters"
    )

    stages          : List[StageDefinitionForm] = Field(...)

    model_config = {
        "use_enum_values": False,
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "pipeline_name": "Refresh Ctgov AACT Data",
                "ecs_params": "/kitsa/dev/ehr_etl_pipeline/pipeline/tasks",
                "resource_config": {
                    "cpu": 2048,
                    "memory": 4096
                },
                "parameters": [
                    {
                        "name": "ehr",
                        "param_type": "select",
                        "default": "sevocity",
                        "choices": ["modmed, sevocity"]
                    }
                ],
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


class UpdatePipelineDefinitionRequest(BaseModel):
    """Request wrapper for updating pipeline definition"""
    pipeline_id: str = Field(..., description="The unique identifier of the pipeline definition to update")
    form: UpdatePipelineDefintionForm = Field(..., description="The update form data")
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")


async def handler(pipeline_id: str, form: UpdatePipelineDefintionForm, db: DBSession, user_id: Optional[int] = None) -> StandardResponse:
    """
    Update an existing pipeline definition in the Kitsa Operations database.
    """
    try:
        # Fetch the existing pipeline definition
        logger.debug(f"Fetching pipeline definition with pipeline_id={pipeline_id}...")
        result = await db.execute(
            select(PipelineDefinition)
            .where(PipelineDefinition.pipeline_id == pipeline_id)
        )
        pipeline_definition = result.scalar_one_or_none()
        if not pipeline_definition:
            logger.warning(f"Pipeline Definition not found: {pipeline_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pipeline Definition not found"
            )

        # Fetch existing stages separately
        stages_result = await db.execute(
            select(PipelineStageDefinition)
            .where(PipelineStageDefinition.pipeline_id == pipeline_id)
        )
        existing_stage_list = stages_result.scalars().all()
        
        # Fetch existing parameters separately
        params_result = await db.execute(
            select(PipelineParameter)
            .where(PipelineParameter.pipeline_id == pipeline_id)
        )
        existing_param_list = params_result.scalars().all()

        # Update pipeline fields
        pipeline_definition.pipeline_name = form.pipeline_name
        pipeline_definition.ecs_params = form.ecs_params
        pipeline_definition.resource_config = form.resource_config
        pipeline_definition.updated_by = user_id

        # --- Stage update logic ---
        # Build existing stages map
        existing_stages = {s.stage_id: s for s in existing_stage_list}
        stage_id_to_db_id = {}  # Map stage_id to database id for parameter associations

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
                stage_id_to_db_id[stage_form.stage_id] = stage.id
            else:
                # Create new stage
                stage = PipelineStageDefinition(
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
                # We'll need to flush to get the ID for new stages
                await db.flush()
                stage_id_to_db_id[stage_form.stage_id] = stage.id

        # Remove stages not in the new list
        for stage_id, stage in existing_stages.items():
            if stage_id not in new_stage_ids:
                await db.delete(stage)

        # Reassign display_order to be sequential
        for idx, stage in enumerate(sorted(updated_stages, key=lambda s: s.display_order), start=1):
            stage.display_order = idx

        # --- Parameter update logic ---
        # Build existing parameters map
        existing_parameters = {p.id: p for p in existing_param_list}
        
        # Keep track of parameters to keep
        parameters_to_keep = set()
        
        for param_form in form.parameters:
            if param_form.id and param_form.id in existing_parameters:
                # Update existing parameter
                param = existing_parameters[param_form.id]
                param.name = param_form.name
                param.description = param_form.description
                param.param_type = ParameterType(param_form.param_type)
                param.default = str(param_form.default) if param_form.default else None
                param.choices = param_form.choices
                parameters_to_keep.add(param_form.id)
            else:
                # Create new parameter
                param = PipelineParameter(
                    pipeline_id=pipeline_id,
                    name=param_form.name,
                    description=param_form.description,
                    param_type=ParameterType(param_form.param_type),
                    default=str(param_form.default) if param_form.default else None,
                    choices=param_form.choices
                )
                db.add(param)
                await db.flush()  # Get the ID
                parameters_to_keep.add(param.id)

            # Handle stage associations
            # First, remove existing associations for this parameter
            if param_form.id:
                # Remove existing associations
                existing_associations = await db.execute(
                    select(PipelineStageParameterAssociation)
                    .where(PipelineStageParameterAssociation.parameter_id == param.id)
                )
                for assoc in existing_associations.scalars().all():
                    await db.delete(assoc)

            # Create new stage associations
            if param_form.stages:
                for stage_id in param_form.stages:
                    if stage_id in stage_id_to_db_id:
                        association = PipelineStageParameterAssociation(
                            stage_id=stage_id_to_db_id[stage_id],
                            parameter_id=param.id
                        )
                        db.add(association)

        # Remove parameters not in the form
        for param_id, param in existing_parameters.items():
            if param_id not in parameters_to_keep:
                await db.delete(param)

        await db.commit()
        await db.refresh(pipeline_definition)

        # Return the updated pipeline definition details
        logger.info(f"Pipeline Definition updated successfully: {pipeline_definition.pipeline_id}")

        # Fetch updated stages for response
        stages_result = await db.execute(
            select(PipelineStageDefinition).where(
                PipelineStageDefinition.pipeline_id == pipeline_id
            ).order_by(PipelineStageDefinition.display_order)
        )
        stages = stages_result.scalars().all()

        # Fetch parameters with their stage associations using JOIN
        params_assoc_result = await db.execute(
            select(
                PipelineParameter,
                PipelineStageParameterAssociation.stage_id
            )
            .outerjoin(
                PipelineStageParameterAssociation,
                PipelineParameter.id == PipelineStageParameterAssociation.parameter_id
            )
            .where(PipelineParameter.pipeline_id == pipeline_id)
        )
        
        # Build parameter map with their associations
        parameters_map = {}
        for param, stage_id in params_assoc_result.all():
            if param.id not in parameters_map:
                parameters_map[param.id] = {
                    'param': param,
                    'stage_ids': []
                }
            if stage_id is not None:
                parameters_map[param.id]['stage_ids'].append(stage_id)

        # Build stage map for parameter response
        stage_map = {s.id: {"id": s.id, "stage_id": s.stage_id, "stage_name": s.stage_name} for s in stages}
        
        # Format parameters with their stage associations
        formatted_parameters = []
        for param_id, param_data in parameters_map.items():
            param = param_data['param']
            associated_stages = []
            for stage_id in param_data['stage_ids']:
                if stage_id in stage_map:
                    associated_stages.append(stage_map[stage_id])
                    
            formatted_parameters.append({
                "id": param.id,
                "name": param.name,
                "description": param.description,
                "param_type": param.param_type.value,
                "default": param.default,
                "choices": param.choices,
                "stages": associated_stages
            })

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
                        "pipeline_id": s.pipeline_id,
                        "stage_id": s.stage_id,
                        "stage_name": s.stage_name,
                        "stage_description": s.stage_description,
                        "display_order": s.display_order,
                        "stage_run_config": s.stage_run_config,
                        "details": s.details,
                        "tags": s.tags,
                        "notes": s.notes
                    } for s in stages
                ],
                "parameters": formatted_parameters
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


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    from common.models.pipeline_models import StageDefinitionForm, PipelineParameterForm
    
    # Test updating a pipeline definition
    pipeline_id = "test-pipeline-123"
    
    request = UpdatePipelineDefintionForm(
        pipeline_name="Updated Test Pipeline",
        ecs_params="/kitsa/dev/test/pipeline/tasks/updated",
        resource_config={
            "cpu": 4096,
            "memory": 8192
        },
        parameters=[
            PipelineParameterForm(
                name="updated_param",
                description="Updated parameter",
                param_type="text",
                default="new_value",
                choices=None
            )
        ],
        stages=[
            StageDefinitionForm(
                stage_id="stage-1",
                stage_name="Updated First Stage",
                stage_description="Updated first test stage",
                display_order=1,
                stage_run_config={
                    "updated_key": "updated_value"
                }
            )
        ]
    )
    
    import asyncio
    from common.utils.utils_test import get_db_session
    
    async def test_update():
        db = await get_db_session(stage='dev')
        result = await handler(
            pipeline_id=pipeline_id,
            form=request,
            db=db,
            user_id=5
        )
        print(result)
    
    asyncio.run(test_update())


async def update_pipeline_parameters(
    pipeline_id: str,
    payload: UpdatePipelineParameterForm,
    db: DBSession,
    user_id: Optional[int] = None
):
    # Step 1: Fetch valid stage IDs for this pipeline
    stage_result = await db.execute(
        select(PipelineStageDefinition.id)
        .where(PipelineStageDefinition.pipeline_id == pipeline_id)
    )
    valid_stage_ids = {row for row in stage_result.scalars().all()}

    if not valid_stage_ids:
        raise HTTPException(status_code=404, detail="Pipeline not found or has no stages")

    # validate the parameter inputs
    stage_param_dict = defaultdict(dict)
    duplicates = []
    for param in payload.parameters:
        for stage in param.stages:
            if param.name in stage_param_dict[stage]:
                duplicates.append(f'{param.name} duplicated for stage_id={stage}')

    if duplicates:
        raise HTTPException(status_code=400, detail='\n'.join(duplicates))

    exiting_param_result = await db.execute(
        select(PipelineParameter.id).where(PipelineParameter.pipeline_id == pipeline_id)
    )
    existing_param_ids = {row for row in exiting_param_result.scalars().all()}

    updated_params = []

    for param_data in payload.parameters:
        # Step 2: Validate stage references
        invalid_stages = set(param_data.stages) - valid_stage_ids
        if invalid_stages:
            raise HTTPException(status_code=400, detail=f"Invalid stage IDs: {invalid_stages}")

        # Step 3: Upsert parameter
        if param_data.id:
            param = await db.get(PipelineParameter, param_data.id)
            if not param:
                raise HTTPException(status_code=404, detail=f"Parameter ID {param_data.id} not found")
            if param.pipeline_id != pipeline_id:
                raise HTTPException(status_code=400, detail=f"Parameter ID {param_data.id} does not belong to pipeline {pipeline_id}")
            
            existing_param_ids.remove(param_data.id)
        else:
            param = PipelineParameter(pipeline_id=pipeline_id, created_by=user_id)

        param.name = param_data.name
        param.description = param_data.description
        param.param_type = param_data.param_type
        param.default = str(param_data.default)
        param.choices = param_data.choices
        param.updated_by = user_id

        db.add(param)
        await db.flush()  # Needed to get param.id if new

        # Step 4: Get existing associations
        existing_assoc_result = await db.execute(
            select(PipelineStageParameterAssociation.stage_id)
            .where(PipelineStageParameterAssociation.parameter_id == param.id)
        )
        existing_stage_ids = {row for row in existing_assoc_result.scalars().all()}

        new_stage_ids = set(param_data.stages)
        to_add = new_stage_ids - existing_stage_ids
        to_remove = existing_stage_ids - new_stage_ids

        # Step 5: Add new associations
        for stage_id in to_add:
            db.add(PipelineStageParameterAssociation(stage_id=stage_id, parameter_id=param.id, created_by=user_id, updated_by=user_id))

        # Step 6: Remove obsolete associations
        if to_remove:
            await db.execute(
                delete(PipelineStageParameterAssociation)
                .where(
                    PipelineStageParameterAssociation.parameter_id == param.id,
                    PipelineStageParameterAssociation.stage_id.in_(to_remove)
                )
            )

        updated_params.append({
            "id": param.id,
            "name": param.name,
            "param_type": param.param_type,
            "default": param.default,
            "choices": param.choices,
            "description": param.description,
            "stages": param_data.stages
        })

    if existing_param_ids:
        await db.execute(delete(PipelineParameter).where(PipelineParameter.id.in_(existing_param_ids)))

    await db.commit()

    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message='Updated parameters successfully',
        data=updated_params
    )
