import logging
from typing import Optional
from collections import defaultdict
from fastapi import HTTPException, status
from sqlalchemy import delete
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.future import select

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import (
    KitsaOperationsPipelineDefinition, KitsaOperationsPipelineStageDefinition, KitsaPipelineParameter, KitsaStageParameterAssociation, ParameterType,
)
from common.sqlalchemy_models.user.user import User

from pipelines.forms import UpdatePipelineDefintionForm, UpdatePipelineParameterForm


logger = logging.getLogger(__name__)


async def handler(pipeline_id: str, form: UpdatePipelineDefintionForm, db: DBSession, user_id: Optional[int] = None) -> StandardResponse:
    """
    Update an existing pipeline definition in the Kitsa Operations database.
    """
    try:
        # Fetch the existing pipeline definition
        logger.debug(f"Fetching pipeline definition with pipeline_id={pipeline_id}...")
        result = await db.execute(
            select(KitsaOperationsPipelineDefinition)
            .options(
                selectinload(KitsaOperationsPipelineDefinition.stage_definitions),
                selectinload(KitsaOperationsPipelineDefinition.parameters)
                .selectinload(KitsaPipelineParameter.associations)
            )
            .where(KitsaOperationsPipelineDefinition.pipeline_id == pipeline_id)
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
        pipeline_definition.ecs_params = form.ecs_params
        pipeline_definition.resource_config = form.resource_config
        pipeline_definition.updated_by = user_id

        # --- Stage update logic ---
        # Fetch existing stages
        existing_stages = {s.stage_id: s for s in pipeline_definition.stage_definitions}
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
        # Fetch existing parameters
        existing_parameters = {p.id: p for p in pipeline_definition.parameters}
        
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
                param = KitsaPipelineParameter(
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
                    select(KitsaStageParameterAssociation)
                    .where(KitsaStageParameterAssociation.parameter_id == param.id)
                )
                for assoc in existing_associations.scalars().all():
                    await db.delete(assoc)

            # Create new stage associations
            if param_form.stages:
                for stage_id in param_form.stages:
                    if stage_id in stage_id_to_db_id:
                        association = KitsaStageParameterAssociation(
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
            select(KitsaOperationsPipelineStageDefinition).where(
                KitsaOperationsPipelineStageDefinition.pipeline_id == pipeline_id
            ).order_by(KitsaOperationsPipelineStageDefinition.display_order)
        )
        stages = stages_result.scalars().all()

        # Fetch updated parameters for response
        params_result = await db.execute(
            select(KitsaPipelineParameter)
            .options(selectinload(KitsaPipelineParameter.associations))
            .where(KitsaPipelineParameter.pipeline_id == pipeline_id)
        )
        parameters = params_result.scalars().all()

        # Build stage map for parameter response
        stage_map = {s.id: {"id": s.id, "stage_id": s.stage_id, "stage_name": s.stage_name} for s in stages}
        
        # Format parameters with their stage associations
        formatted_parameters = []
        for param in parameters:
            associated_stages = []
            for association in param.associations:
                if association.stage_id in stage_map:
                    associated_stages.append(stage_map[association.stage_id])
                    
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


async def update_pipeline_parameters(
    pipeline_id: str,
    payload: UpdatePipelineParameterForm,
    db: DBSession,
    user_id: Optional[int] = None
):
    # Step 1: Fetch valid stage IDs for this pipeline
    stage_result = await db.execute(
        select(KitsaOperationsPipelineStageDefinition.id)
        .where(KitsaOperationsPipelineStageDefinition.pipeline_id == pipeline_id)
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
        select(KitsaPipelineParameter.id).where(KitsaPipelineParameter.pipeline_id == pipeline_id)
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
            param = await db.get(KitsaPipelineParameter, param_data.id)
            if not param:
                raise HTTPException(status_code=404, detail=f"Parameter ID {param_data.id} not found")
            if param.pipeline_id != pipeline_id:
                raise HTTPException(status_code=400, detail=f"Parameter ID {param_data.id} does not belong to pipeline {pipeline_id}")
            
            existing_param_ids.remove(param_data.id)
        else:
            param = KitsaPipelineParameter(pipeline_id=pipeline_id, created_by=user_id)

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
            select(KitsaStageParameterAssociation.stage_id)
            .where(KitsaStageParameterAssociation.parameter_id == param.id)
        )
        existing_stage_ids = {row for row in existing_assoc_result.scalars().all()}

        new_stage_ids = set(param_data.stages)
        to_add = new_stage_ids - existing_stage_ids
        to_remove = existing_stage_ids - new_stage_ids

        # Step 5: Add new associations
        for stage_id in to_add:
            db.add(KitsaStageParameterAssociation(stage_id=stage_id, parameter_id=param.id, created_by=user_id, updated_by=user_id))

        # Step 6: Remove obsolete associations
        if to_remove:
            await db.execute(
                delete(KitsaStageParameterAssociation)
                .where(
                    KitsaStageParameterAssociation.parameter_id == param.id,
                    KitsaStageParameterAssociation.stage_id.in_(to_remove)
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
        await db.execute(delete(KitsaPipelineParameter).where(KitsaPipelineParameter.id.in_(existing_param_ids)))

    await db.commit()

    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message='Updated parameters successfully',
        data=updated_params
    )
