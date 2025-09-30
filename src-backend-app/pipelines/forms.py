from typing import List, Literal, Optional, Union
from pydantic import BaseModel, Field


class PipelineParameterForm(BaseModel):
    id: Optional[int] = None
    name: Union[str, int, float]
    description: Optional[str] = None
    param_type: Literal['text', 'number', 'select']
    default: str
    choices: Optional[List[str]] = None
    stages: Optional[List[int]] = []


class StageDefinitionForm(BaseModel):
    stage_id: str = Field(..., min_length=2, max_length=255)
    stage_name: str = Field(..., min_length=2, max_length=255)
    stage_description: Optional[str] = None
    display_order: Optional[int] = None
    stage_run_config: dict = Field(...)
    parameters: Optional[List[PipelineParameterForm]] = []


class ResourceConfig(BaseModel):
    cpu: int
    memory: int


class CreatePipelineDefintionForm(BaseModel):
    """Organization creation request model"""

    pipeline_id     : str = Field(..., min_length=2, max_length=255, description="Unique pipeline identifier")
    pipeline_name   : str = Field(..., min_length=2, max_length=255, description="Human readable pipeline name")
    ecs_params      : str = Field(..., min_length=2, max_length=255, description="SSM Parameter name for task definitions")
    resource_config : dict = Field(..., description="Configuration for the pipeline resources")
    parameters      : Optional[List[PipelineParameterForm]] = Field(
        default_factory=list,
        description="List of pipeline parameters"
    )

    stages          : list[StageDefinitionForm] = Field(..., description="List of stage definitions")

    model_config = {
        "use_enum_values": False,
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "pipeline_id": "ctgov",
                "pipeline_name": "Refresh Ctgov AACT Data",
                "ecs_params": "/kitsa/dev/aact/pipeline/tasks",
                "resource_config": {
                    "cpu": 2048,
                    "memory": 4096
                },
                "parameters": [
                    {
                        "name": "ehr",
                        "param_type": "select",
                        "default": "modmed",
                        "choices": ["modmed, sevocity"]
                    }
                ],
                "stages": [
                    {
                        "stage_id": "stage-1",
                        "stage_name": "first demo stage",
                        "stage_description": "never mind this",
                        "display_order": 1,
                        "stage_run_config": {
                            "first": "1",
                            "second": 2
                        }
                    },
                    {
                        "stage_id": "stage-2",
                        "stage_name": "second demo stage",
                        "stage_description": "never mind this",
                        "display_order": 2,
                        "stage_run_config": {
                            "first": "1",
                            "second": 2
                        }
                    }
                ]
            }
        }
    }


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


class UpdatePipelineParameterForm(BaseModel):
    parameters: List[PipelineParameterForm]


class ParameterValueForm(BaseModel):
    parameter_id: int
    parameter_value: Union[str, int]


class PipelineStartForm(BaseModel):
    stages: List[int]
    parameters: List[ParameterValueForm]
    resource_config: ResourceConfig


class PipelineRerunForm(BaseModel):
    """Form for rerunning an existing pipeline run with custom parameters"""
    
    stages: Optional[List[int]] = Field(
        default=None, 
        description="List of stage keys to run. If None, runs all original stages"
    )

    resource_config: ResourceConfig = Field(
        description="Resource configuration for the rerun"
    )
    
    parameters: List[ParameterValueForm] = Field(
        default_factory=list,
        description="Updated parameter values for the rerun"
    )
    
    notify_on_failure: Optional[bool] = Field(
        default=None,
        description="Override notification on failure setting"
    )
    
    notify_on_success: Optional[bool] = Field(
        default=None, 
        description="Override notification on success setting"
    )
    
    tags: Optional[List[str]] = Field(
        default=None,
        description="Additional tags for the rerun"
    )
    
    notes: Optional[str] = Field(
        default=None,
        description="Notes for the rerun"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "stages": ["stage1", "stage2"],
                "resource_config": {
                    "cpu": "512",
                    "memory": "1024"
                },
                "parameters": [
                    {
                        "parameter_id": 1,
                        "parameter_value": "updated_value"
                    }
                ],
                "notify_on_failure": True,
                "notes": "Rerun with updated parameters"
            }
        }
