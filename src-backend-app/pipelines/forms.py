from datetime import datetime
from typing import List, Literal, Optional, Union
from pydantic import BaseModel, Field, field_validator
from fastapi import HTTPException, status

from common.sqlalchemy_models.operations.pipelines import RecurringScheduleType, RecurringRunStatus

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


def validate_schedule_expression(schedule_type: str, schedule_expression: str):
    """
    Validate schedule expression format based on schedule type
    
    Raises:
        HTTPException if validation fails
    """
    try:
        if schedule_type == 'interval':
            # Format: "30 minutes", "1 hour", "2 days"
            parts = schedule_expression.split()
            if len(parts) != 2:
                raise ValueError("Interval format should be '<number> <unit>' (e.g., '30 minutes')")
            
            value = int(parts[0])
            unit = parts[1].lower()
            
            valid_units = ['minute', 'minutes', 'hour', 'hours', 'day', 'days']
            if unit not in valid_units:
                raise ValueError(f"Unit must be one of: {', '.join(valid_units)}")
            
            if value <= 0:
                raise ValueError("Interval value must be positive")
                
        elif schedule_type == 'cron':
            # Basic cron validation (EventBridge will do full validation)
            # Format: "0 12 * * ? *" or "cron(0 12 * * ? *)"
            expr = schedule_expression.replace('cron(', '').replace(')', '')
            parts = expr.split()
            if len(parts) != 6:
                raise ValueError("Cron expression must have 6 fields: minute hour day-of-month month day-of-week year")
                
        elif schedule_type == 'daily':
            # Format: "14:30" (HH:MM in UTC)
            parts = schedule_expression.split(':')
            if len(parts) != 2:
                raise ValueError("Daily format should be 'HH:MM' (e.g., '14:30')")
            
            hour, minute = int(parts[0]), int(parts[1])
            if not (0 <= hour <= 23) or not (0 <= minute <= 59):
                raise ValueError("Invalid time format. Hour: 0-23, Minute: 0-59")
                
        elif schedule_type == 'weekly':
            # Format: "MON,WED,FRI:14:30"
            if ':' not in schedule_expression:
                raise ValueError("Weekly format should be 'DAYS:HH:MM' (e.g., 'MON,WED:14:30')")
            
            days_part, time_part = schedule_expression.split(':', 1)
            days = days_part.split(',')
            
            valid_days = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN']
            for day in days:
                if day.upper() not in valid_days:
                    raise ValueError(f"Invalid day: {day}. Must be one of: {', '.join(valid_days)}")
            
            # Validate time part
            time_parts = time_part.split(':')
            if len(time_parts) != 2:
                raise ValueError("Time format should be 'HH:MM'")
            hour, minute = int(time_parts[0]), int(time_parts[1])
            if not (0 <= hour <= 23) or not (0 <= minute <= 59):
                raise ValueError("Invalid time format. Hour: 0-23, Minute: 0-59")
                
        elif schedule_type == 'monthly':
            # Format: "1,15:14:30" (days of month:time)
            if ':' not in schedule_expression:
                raise ValueError("Monthly format should be 'DAYS:HH:MM' (e.g., '1,15:14:30')")
            
            days_part, time_part = schedule_expression.split(':', 1)
            days = days_part.split(',')
            
            for day in days:
                day_num = int(day)
                if not (1 <= day_num <= 31):
                    raise ValueError(f"Invalid day of month: {day}. Must be 1-31")
            
            # Validate time part
            time_parts = time_part.split(':')
            if len(time_parts) != 2:
                raise ValueError("Time format should be 'HH:MM'")
            hour, minute = int(time_parts[0]), int(time_parts[1])
            if not (0 <= hour <= 23) or not (0 <= minute <= 59):
                raise ValueError("Invalid time format. Hour: 0-23, Minute: 0-59")
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid schedule expression for {schedule_type}: {str(e)}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Error validating schedule expression: {str(e)}"
        )


class CreateRecurringRunForm(BaseModel):
    """Form for creating a new recurring pipeline run"""
    
    recurring_run_name  : str                   = Field(..., min_length=2, max_length=255, description="Human-readable name for this recurring run")
    schedule_type       : RecurringScheduleType = Field(..., description="Type of schedule: interval, cron, daily, weekly, monthly")
    schedule_expression : str                   = Field(..., description="Schedule expression in appropriate format for the schedule type")
    schedule_config     : Optional[dict]        = Field(default_factory=dict, description="Additional schedule configuration (timezone, etc.)")
    enabled             : bool                  = Field(default=True, description="Whether the schedule should be enabled upon creation")
    start_date          : Optional[datetime]    = Field(default=None, description="When to start executing this schedule (optional)")
    end_date            : Optional[datetime]    = Field(default=None, description="When to stop executing this schedule (optional)")
    team_info           : Optional[List[int]]   = Field(default_factory=list, description="List of user IDs in the team")
    max_failures        : Optional[int]         = Field(default=None, ge=1, description="Maximum consecutive failures before auto-disabling the schedule")
    notify_on_failure   : bool                  = Field(default=True, description="Whether to send notifications when runs fail")
    notification_config : Optional[dict]        = Field(default_factory=dict, description="Notification configuration (email, Slack, etc.)")
    tags                : Optional[List[str]]   = Field(default_factory=list, description="Tags for organizing recurring runs")
    notes               : Optional[str]         = Field(default=None, description="Optional notes about this recurring run")

    pipeline_id         : Optional[str]         = Field(None, description="ID of the Pipeline")
    user_id             : Optional[int]         = Field(None, description="ID of the user creating this recurring run")

    @field_validator('end_date')
    @classmethod
    def validate_end_date(cls, v, info):
        """Ensure end_date is after start_date if both are provided"""
        if v and info.data.get('start_date') and v <= info.data['start_date']:
            raise ValueError('end_date must be after start_date')
        return v
    
    model_config = {
        "use_enum_values": False,
        "json_schema_extra": {
            "examples": [
                {
                    "recurring_run_name": "Daily AACT Refresh",
                    "schedule_type": "daily",
                    "schedule_expression": "02:00",
                    "enabled": True,
                    "notify_on_failure": True,
                    "max_failures": 3,
                    "tags": ["production", "aact"],
                    "notes": "Runs daily at 2 AM UTC"
                },
                {
                    "recurring_run_name": "Weekly Data Sync",
                    "schedule_type": "weekly",
                    "schedule_expression": "MON,WED,FRI:14:30",
                    "enabled": True,
                    "start_date": "2025-10-01T00:00:00Z",
                    "end_date": "2025-12-31T23:59:59Z",
                    "tags": ["weekly", "sync"]
                },
                {
                    "recurring_run_name": "Every 30 Minutes",
                    "schedule_type": "interval",
                    "schedule_expression": "30 minutes",
                    "enabled": True,
                },
                {
                    "recurring_run_name": "Custom Cron Schedule",
                    "schedule_type": "cron",
                    "schedule_expression": "0 */6 * * ? *",
                    "enabled": True,
                    "notes": "Runs every 6 hours"
                }
            ]
        }
    }


class UpdateRecurringRunForm(BaseModel):
    """Form for updating an existing recurring run"""
    pipeline_id         : Optional[str]         = Field(None, description="ID of the Pipeline")
    recurring_run_id    : Optional[str]         = Field(None, description="ID of the Recurring run")
    user_id             : Optional[int]         = Field(None, description="ID of the user creating this recurring run")

    recurring_run_name  : Optional[str] = Field(default=None, min_length=2, max_length=255, description="Updated name for this recurring run")
    schedule_type       : Optional[RecurringScheduleType] = Field(default=None, description="Updated schedule type")
    schedule_expression : Optional[str] = Field(default=None, description="Updated schedule expression")
    schedule_config     : Optional[dict] = Field(default=None, description="Updated schedule configuration")
    status              : Optional[RecurringRunStatus] = Field(default=None, description="Updated status (active, paused, disabled)")
    start_date          : Optional[datetime] = Field(default=None, description="Updated start date")
    end_date            : Optional[datetime] = Field(default=None, description="Updated end date")
    max_failures        : Optional[int] = Field(default=None, ge=1, description="Updated max failures threshold")
    notify_on_failure   : Optional[bool] = Field(default=None, description="Updated notification preference")
    notification_config : Optional[dict] = Field(default=None, description="Updated notification configuration")
    tags                : Optional[List[str]] = Field(default=None, description="Updated tags")
    notes               : Optional[str] = Field(default=None, description="Updated notes")

    model_config = {
        "use_enum_values": False,
        "json_schema_extra": {
            "examples": [
                {
                    "recurring_run_name": "Updated Daily Refresh",
                    "schedule_expression": "03:00",
                    "tags": ["production", "aact", "updated"]
                },
                {
                    "status": "paused",
                    "notes": "Temporarily paused for maintenance"
                },
                {
                    "max_failures": 5
                }
            ]
        }
    }


class PauseResumeRecurringRunForm(BaseModel):
    """Form for pausing or resuming a recurring run"""
    
    action: Literal["pause", "resume"] = Field(
        ...,
        description="Action to perform: 'pause' or 'resume'"
    )
    
    notes: Optional[str] = Field(
        default=None,
        description="Optional reason for pausing/resuming"
    )
    
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "action": "pause",
                    "notes": "Pausing for system maintenance"
                },
                {
                    "action": "resume",
                    "notes": "Resuming after maintenance completion"
                }
            ]
        }
    }


class RecurringRunStatsResponse(BaseModel):
    """Response model for recurring run statistics"""
    
    id: int
    recurring_run_name: str
    status: str
    total_runs: int
    successful_runs: int
    failed_runs: int
    success_rate: float
    last_run_time: Optional[str]
    next_scheduled_run: Optional[str]
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "id": 1,
                "recurring_run_name": "Daily AACT Refresh",
                "status": "active",
                "total_runs": 100,
                "successful_runs": 98,
                "failed_runs": 2,
                "success_rate": 98.0,
                "last_run_time": "2025-10-02T02:00:00Z",
                "next_scheduled_run": "2025-10-03T02:00:00Z"
            }
        }
    }
