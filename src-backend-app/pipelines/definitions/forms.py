from typing import List, Literal, Optional, Union
from pydantic import BaseModel, Field


class StageDefinitionForm(BaseModel):
    stage_id: str = Field(..., min_length=2, max_length=255)
    stage_name: str = Field(..., min_length=2, max_length=255)
    stage_description: Optional[str] = None
    display_order: Optional[int] = None
    stage_run_config: dict = Field(...)


class ResourceConfig(BaseModel):
    cpu: int
    memory: int


class CreatePipelineDefintionForm(BaseModel):
    """Organization creation request model"""

    pipeline_id     : str = Field(..., min_length=2, max_length=255, description="Unique pipeline identifier")
    pipeline_name   : str = Field(..., min_length=2, max_length=255, description="Human readable pipeline name")
    resource_config : dict = Field(..., description="Configuration for the pipeline resources")

    stages          : list[StageDefinitionForm] = Field(..., description="List of stage definitions")

    model_config = {
        "use_enum_values": False,
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "pipeline_id": "ctgov",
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
    resource_config : dict = Field(..., description="Configuration for the pipeline resources")
    stages          : List[StageDefinitionForm] = Field(...)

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


class PipelineParameterForm(BaseModel):
    id: Optional[int] = None
    name: str
    description: Optional[str] = None
    param_type: Literal['text', 'number', 'select']
    default: str
    choices: Optional[List[str]] = None
    stages: List[int]  # list of stage PKs

class UpdatePipelineParameterForm(BaseModel):
    parameters: List[PipelineParameterForm]


class ParameterValueForm(BaseModel):
    parameter_id: int
    parameter_value: Union[str, int]


class PipelineStartForm(BaseModel):
    stages: List[int]
    parameters: List[ParameterValueForm]
    resource_config: ResourceConfig
