#!/usr/bin/env python3
"""
Handler for automatically extracting site Q&A data using LLM analysis of past trials.
Analyzes trial data to infer site capabilities and characteristics.
"""

import logging
import json
import os
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, func, or_
from sqlalchemy.dialects.postgresql import insert

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaCtGovSiteMapping
from common.sqlalchemy_models.sites.site_data import (
    SiteDataAnswerRegistry, 
    SiteDataQuestionRegistry,
    SiteDataCtGovTrials
)
from common.sqlalchemy_models.ctgov_clone import (
    Studies, 
    Facilities,
    Eligibilities, 
    BriefSummaries,
    Conditions,
    Interventions,
    Sponsors
)
from common.utils.util_user_permissions import check_kitsa_admin_superadmin

logger = logging.getLogger(__name__)


class ExtractSiteQAFromTrialsForm(BaseModel):
    """Request model for AI extraction of site Q&A from trials"""
    site_id: int = Field(..., description="ID of the site to extract Q&A for")
    
    # System fields - will be set by the route handler
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")
    active_org_id: Optional[int] = Field(None, description="Active organization ID - Added by system")
    
    # Optional configuration
    max_trials: Optional[int] = Field(10, description="Maximum number of trials to analyze")
    target_fields: Optional[List[str]] = Field(
        default=["phase_capabilities", "imaging_equipment_standard", "lab_capabilities", 
                 "additional_capabilities", "essential_capabilities"],
        description="Specific fields to extract"
    )
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "site_id": 46941,
                "max_trials": 10,
                "target_fields": ["phase_capabilities", "imaging_equipment_standard"]
            }
        }
    }


async def get_site_trials_data(db: DBSession, site_id: int, max_trials: int = 10) -> List[Dict[str, Any]]:
    """
    Retrieve comprehensive trial data for a site including all relevant attributes.
    """
    try:
        # Query to get trials associated with the site
        auto_mapped_query = select(
            Studies.nct_id,
            Studies.official_title,
            Studies.brief_title,
            Studies.phase,
            Studies.study_type,
            Studies.overall_status,
            BriefSummaries.description.label('brief_summary'),
            Eligibilities.criteria.label('eligibility_criteria'),
            Eligibilities.gender,
            Eligibilities.minimum_age,
            Eligibilities.maximum_age,
            func.array_agg(func.distinct(Conditions.name)).label('conditions'),
            func.array_agg(func.distinct(Interventions.name)).label('interventions'),
            func.array_agg(func.distinct(Interventions.intervention_type)).label('intervention_types'),
            func.array_agg(func.distinct(Sponsors.name)).label('sponsors')
        ).select_from(
            KitsaCtGovSiteMapping  # ✅ Start from site-specific mapping
        ).join(
            Facilities,
            KitsaCtGovSiteMapping.ctgov_facility_id == Facilities.id
        ).join(
            Studies,
            Facilities.nct_id == Studies.nct_id
        ).outerjoin(
            BriefSummaries, Studies.nct_id == BriefSummaries.nct_id
        ).outerjoin(
            Eligibilities, Studies.nct_id == Eligibilities.nct_id
        ).outerjoin(
            Conditions, Studies.nct_id == Conditions.nct_id
        ).outerjoin(
            Interventions, Studies.nct_id == Interventions.nct_id
        ).outerjoin(
            Sponsors, Studies.nct_id == Sponsors.nct_id
        ).where(
            KitsaCtGovSiteMapping.site_id == site_id  # ✅ Efficient index usage
        ).group_by(
            Studies.nct_id,
            Studies.official_title,
            Studies.brief_title,
            Studies.phase,
            Studies.study_type,
            Studies.overall_status,
            BriefSummaries.description,
            Eligibilities.criteria,
            Eligibilities.gender,
            Eligibilities.minimum_age,
            Eligibilities.maximum_age
        )
        
        # OPTIMIZATION 2: User-added trials - start from SiteDataCtGovTrials
        # Only includes visible user-added trials (from_user=True, is_visible!=False)
        user_added_query = select(
            Studies.nct_id,
            Studies.official_title,
            Studies.brief_title,
            Studies.phase,
            Studies.study_type,
            Studies.overall_status,
            BriefSummaries.description.label('brief_summary'),
            Eligibilities.criteria.label('eligibility_criteria'),
            Eligibilities.gender,
            Eligibilities.minimum_age,
            Eligibilities.maximum_age,
            func.array_agg(func.distinct(Conditions.name)).label('conditions'),
            func.array_agg(func.distinct(Interventions.name)).label('interventions'),
            func.array_agg(func.distinct(Interventions.intervention_type)).label('intervention_types'),
            func.array_agg(func.distinct(Sponsors.name)).label('sponsors')
        ).select_from(
            SiteDataCtGovTrials  # ✅ Start from user-added trials table
        ).join(
            Studies,
            SiteDataCtGovTrials.trial_id == Studies.nct_id
        ).outerjoin(
            BriefSummaries, Studies.nct_id == BriefSummaries.nct_id
        ).outerjoin(
            Eligibilities, Studies.nct_id == Eligibilities.nct_id
        ).outerjoin(
            Conditions, Studies.nct_id == Conditions.nct_id
        ).outerjoin(
            Interventions, Studies.nct_id == Interventions.nct_id
        ).outerjoin(
            Sponsors, Studies.nct_id == Sponsors.nct_id
        ).where(
            and_(
                SiteDataCtGovTrials.site_id == site_id,  # ✅ Efficient index
                SiteDataCtGovTrials.from_user == True,   # ✅ Efficient index
                SiteDataCtGovTrials.is_visible != False  # Include visible trials only
            )
        ).group_by(
            Studies.nct_id,
            Studies.official_title,
            Studies.brief_title,
            Studies.phase,
            Studies.study_type,
            Studies.overall_status,
            BriefSummaries.description,
            Eligibilities.criteria,
            Eligibilities.gender,
            Eligibilities.minimum_age,
            Eligibilities.maximum_age
        )
        
        trials_query = auto_mapped_query.union(user_added_query).limit(max_trials)
        
        result = await db.execute(trials_query)
        trials_data = []
        
        for row in result.mappings().all():
            trial_info = {
                "nct_id": row.nct_id,
                "title": row.official_title or row.brief_title,
                "phase": row.phase,
                "study_type": row.study_type,
                "overall_status": row.overall_status,
                "brief_summary": row.brief_summary,
                "eligibility_criteria": row.eligibility_criteria,
                "gender": row.gender,
                "minimum_age": row.minimum_age,
                "maximum_age": row.maximum_age,
                "conditions": [c for c in (row.conditions or []) if c],
                "interventions": [i for i in (row.interventions or []) if i],
                "intervention_types": [t for t in (row.intervention_types or []) if t],
                "sponsors": [s for s in (row.sponsors or []) if s]
            }
            trials_data.append(trial_info)
        
        logger.info(f"Retrieved {len(trials_data)} trials for site {site_id}")
        return trials_data
        
    except Exception as e:
        logger.error(f"Error retrieving trial data for site {site_id}: {str(e)}")
        raise


async def get_question_registry_options(db: DBSession, question_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    """
    Get the allowed values and configuration for specific questions.
    """
    query = select(SiteDataQuestionRegistry).where(
        and_(
            SiteDataQuestionRegistry.id.in_(question_ids),
            SiteDataQuestionRegistry.is_active == True
        )
    )
    result = await db.execute(query)
    questions = result.scalars().all()
    
    question_config = {}
    for q in questions:
        question_config[q.id] = {
            "label": q.label,
            "form_field_type": q.form_field_type.value if q.form_field_type else None,
            "answer_data_type": q.answer_data_type.value if q.answer_data_type else None,
            "allowed_values": q.allowed_values or {},
            "allow_multiple": q.allow_multiple
        }
    
    return question_config


def build_extraction_prompt(trials_data: List[Dict[str, Any]], question_config: Dict[str, Dict[str, Any]]) -> str:
    """
    Build a comprehensive prompt for the LLM to extract site capabilities from trial data.
    Uses structured guidance from prompts module for better extraction quality.
    """
    from manage_sites.update_qa_ai.prompts import (
        get_all_field_guidance,
        EXAMPLE_EXTRACTION,
        VALIDATION_PROMPT
    )
    
    # Create a summary of trials
    trials_summary = []
    for idx, trial in enumerate(trials_data[:10], 1):  # Limit to avoid token overflow
        summary = f"""
Trial {idx}: {trial['nct_id']}
Title: {trial['title']}
Phase: {trial['phase']}
Study Type: {trial['study_type']}
Conditions: {', '.join(trial['conditions'][:5])}
Interventions: {', '.join(trial['interventions'][:5])}
Intervention Types: {', '.join(trial['intervention_types'][:3])}
Brief Summary: {(trial['brief_summary'] or '')[:300]}...
Eligibility Criteria: {(trial['eligibility_criteria'] or '')[:200]}...
"""
        trials_summary.append(summary.strip())
    
    trials_text = "\n\n".join(trials_summary)
    
    # Build options for each question
    question_options_text = []
    for q_id, q_config in question_config.items():
        options_text = f"\n### {q_config['label']} (ID: {q_id})\n"
        options_text += f"Type: {q_config['form_field_type']}\n"
        
        if q_config['allowed_values'] and 'options' in q_config['allowed_values']:
            options = q_config['allowed_values']['options']
            if options and isinstance(options[0], dict):
                valid_values = [f"- {opt['value']}: {opt['label']}" for opt in options]
            else:
                valid_values = [f"- {opt}" for opt in options]
            options_text += "Allowed standard values:\n" + "\n".join(valid_values)
        
        question_options_text.append(options_text)
    
    questions_text = "\n".join(question_options_text)
    
    # Get field-specific guidance
    field_guidance = get_all_field_guidance()
    
    system_prompt = f"""You are an expert clinical research analyst specialized in inferring site capabilities from trial data.

## Your Task
Analyze clinical trial data to extract site capabilities and characteristics. Use evidence-based reasoning to infer what equipment, capabilities, and resources the site likely has.

## Fields to Extract
{field_guidance}

## Available Options for Each Field
{questions_text}

## Extraction Guidelines

**For multiselect_with_other fields** (imaging_equipment_standard, lab_capabilities, etc.):
- Return: {{"standard": ["value1", "value2"], "custom": ["Custom text 1"]}}
- Standard values MUST be from the allowed values list
- Custom values should be specific, professional, and evidence-based
- Prefer standard values when possible

**For regular array fields** (phase_capabilities):
- Return: ["value1", "value2"]
- Values MUST be from the allowed values list

**Confidence Scoring**:
- 0.9-1.0: Strong evidence across multiple trials
- 0.7-0.9: Clear evidence from trials with some inference
- 0.5-0.7: Moderate inference required
- Below 0.5: Weak evidence (consider not including)

{EXAMPLE_EXTRACTION}

{VALIDATION_PROMPT}

## Response Format
Return ONLY a valid JSON object (no markdown, no explanation outside JSON):
{{
  "phase_capabilities": ["phase_1", "phase_2"],
  "imaging_equipment_standard": {{
    "standard": ["mri", "ct_scan"],
    "custom": ["3T MRI for advanced neuroimaging"]
  }},
  "lab_capabilities": {{
    "standard": ["pcr", "flow_cytometry"],
    "custom": ["NGS for biomarker identification"]
  }},
  "additional_capabilities": {{
    "standard": ["24_7_emergency_support"],
    "custom": ["Pediatric research expertise"]
  }},
  "essential_capabilities": {{
    "standard": ["gcp_certified_staff", "dedicated_research_space"],
    "custom": []
  }},
  "confidence_score": 0.85,
  "reasoning": "Concise explanation of key inferences and confidence level"
}}

## Trial Data to Analyze
{trials_text}

Analyze the above trials and provide your extraction as valid JSON."""
    
    return system_prompt


async def extract_qa_with_llm(trials_data: List[Dict[str, Any]], question_config: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """
    Use LLM to extract Q&A information from trial data.
    Includes validation and post-processing.
    """
    try:
        # Import here to avoid circular dependencies
        from common.llm.config import initialize_llm_config
        from manage_sites.update_qa_ai.validation import post_process_extraction
        import litellm
        
        # Initialize LLM configuration
        initialize_llm_config()
        
        # Build the extraction prompt
        system_prompt = build_extraction_prompt(trials_data, question_config)
        
        # Use litellm for the extraction
        model_name = os.environ.get("WEBSITE_MAP_NLQ_LLM_MODEL", "groq/llama3-70b-8192")
        
        logger.info(f"Extracting QA data using model: {model_name}")
        
        response = await litellm.acompletion(
            model=model_name,
            messages=[
                {"role": "system", "content": "You are a clinical research analyst expert at extracting site capabilities from trial data."},
                {"role": "user", "content": system_prompt}
            ],
            temperature=0.1,  # Low temperature for more consistent extraction
            max_tokens=4000
        )
        
        # Extract and parse the response
        content = response.choices[0].message.content
        
        # Try to extract JSON from the response
        # Sometimes LLMs wrap JSON in markdown code blocks
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        elif "```" in content:
            content = content.split("```")[1].split("```")[0].strip()
        
        extracted_data = json.loads(content)
        logger.info(f"Successfully extracted QA data with confidence: {extracted_data.get('confidence_score', 'N/A')}")
        
        # Post-process and validate the extraction
        processed_result = post_process_extraction(extracted_data, trials_data, question_config)
        
        # Log validation results
        validation = processed_result['validation']
        if validation['warnings']:
            logger.warning(f"Validation warnings: {validation['warnings']}")
        if validation['errors']:
            logger.error(f"Validation errors: {validation['errors']}")
        
        # Return the corrected data with validation info
        result = processed_result['extracted_data']
        result['validation_warnings'] = validation['warnings']
        result['validation_errors'] = validation['errors']
        result['validation_passed'] = validation['is_valid']
        
        return result
        
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse LLM response as JSON: {str(e)}\nContent: {content}")
        raise ValueError(f"LLM returned invalid JSON: {str(e)}")
    except Exception as e:
        logger.error(f"Error in LLM extraction: {str(e)}")
        raise


async def save_extracted_qa_data(
    db: DBSession,
    site_id: int,
    extracted_data: Dict[str, Any],
    target_fields: List[str]
) -> Dict[str, Any]:
    """
    Save the extracted Q&A data to the database in the value_ai field.
    Always overwrites existing value_ai data.
    """
    saved_fields = []
    skipped_fields = []
    
    for field_name in target_fields:
        if field_name not in extracted_data:
            logger.info(f"Field {field_name} not in extracted data, skipping")
            skipped_fields.append(field_name)
            continue
        
        field_value = extracted_data[field_name]
        
        # Prepare the value for storage
        stored_value = {"value": field_value} if not isinstance(field_value, dict) or "standard" not in field_value else field_value
        
        # Upsert: insert or update
        stmt = insert(SiteDataAnswerRegistry).values(
            site_id=site_id,
            question_id=field_name,
            value_ai=stored_value,
            is_active=True
        ).on_conflict_do_update(
            constraint='uq_site_public_data',
            set_={
                'value_ai': stored_value,
                'is_active': True
            }
        )
        
        await db.execute(stmt)
        logger.info(f"Saved/updated AI value for {field_name}")
        saved_fields.append(field_name)
    
    return {
        "saved_fields": saved_fields,
        "skipped_fields": skipped_fields
    }


async def handler(form: ExtractSiteQAFromTrialsForm, db: DBSession):
    """
    Main handler for extracting site Q&A data from trials using LLM.
    """
    try:
        user_id = form.user_id
        site_id = form.site_id
        
        # 1. Check if site exists
        site_query = select(KitsaSite).where(KitsaSite.id == site_id)
        site_result = await db.execute(site_query)
        site = site_result.scalars().first()
        
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site with ID {site_id} not found",
                data=None
            )
        
        # 2. Check permissions (Kitsa admin only for AI extraction)
        is_kitsa_admin = await check_kitsa_admin_superadmin(user_id, db)
        if not is_kitsa_admin:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Insufficient permissions. Only Kitsa admins can perform AI extraction.",
                data=None
            )
        
        # 3. Get trial data for the site
        logger.info(f"Retrieving trial data for site {site_id}")
        trials_data = await get_site_trials_data(db, site_id, form.max_trials)
        
        if not trials_data:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="No trial data found for this site. Cannot perform AI extraction.",
                data=None
            )
        
        # 4. Get question registry configuration
        question_config = await get_question_registry_options(db, form.target_fields)
        
        if not question_config:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"No valid questions found in registry for fields: {form.target_fields}",
                data=None
            )
        
        # 5. Extract Q&A data using LLM
        logger.info(f"Extracting QA data using LLM for {len(trials_data)} trials")
        extracted_data = await extract_qa_with_llm(trials_data, question_config)
        
        # 6. Save extracted data to database
        save_result = await save_extracted_qa_data(
            db=db,
            site_id=site_id,
            extracted_data=extracted_data,
            target_fields=form.target_fields
        )
        
        await db.commit()
        
        # 7. Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Successfully extracted and saved site Q&A data from trials",
            data={
                "site_id": site_id,
                "trials_analyzed": len(trials_data),
                "extracted_fields": save_result["saved_fields"],
                "skipped_fields": save_result["skipped_fields"],
                "confidence_score": extracted_data.get("confidence_score"),
                "reasoning": extracted_data.get("reasoning"),
                "validation": {
                    "passed": extracted_data.get("validation_passed", True),
                    "warnings": extracted_data.get("validation_warnings", []),
                    "errors": extracted_data.get("validation_errors", [])
                },
                "extracted_data": {k: v for k, v in extracted_data.items() 
                                 if k in form.target_fields}
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error during AI extraction: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred during AI extraction",
            data=None
        )
    except ValueError as ve:
        await db.rollback()
        logger.error(f"Validation error: {str(ve)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Data validation error: {str(ve)}",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error during AI extraction: {str(e)}", exc_info=True)
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"An error occurred during AI extraction: {str(e)}",
            data=None
        )


if __name__ == "__main__":

    import os
    os.environ["STAGE"] = "prd"

    from common.utils.utils_test import test_handler
    
    # Test the AI extraction
    request = ExtractSiteQAFromTrialsForm(
        user_id=1,
        site_id=1700,
        max_trials=20,
        target_fields=[
            "phase_capabilities",
            "imaging_equipment_standard",
            "lab_capabilities",
            "additional_capabilities",
            "essential_capabilities"
        ]
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
