import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, func, desc, nullslast
from typing import Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.ehr.patschema import (
    MyVolunteers,
    MyVolunteersMedications,
    MyVolunteersNotes,
    MyVolunteersDocuments,
    MyVolunteersConditions,
    MyVolunteersDiagnosticReport,
    MyVolunteersVitalSigns,
    MyVolunteersLabResults,
    MyVolunteersCarePlan,
    MyVolunteersProcedures,
    MyVolunteersAllergyIntolerance,
)

# Set up logging
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


class GetVolunteerDetailsForm(BaseModel):
    """Request parameters for getting volunteer details"""
    user_id: int = Field(..., description="User ID making the request")
    org_id: int = Field(..., description="Organization ID")
    volunteer_id: int = Field(..., description="Volunteer ID to retrieve")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "volunteer_id": 123,
            }
        }
    }


def format_date(date_value):
    """Format date values to string format"""
    if date_value is None:
        return None
    
    # Try to parse string dates
    if isinstance(date_value, str):
        try:
            # Handle ISO format dates with time component
            if 'T' in date_value:
                dt_obj = datetime.fromisoformat(date_value.replace('Z', '+00:00'))
                return dt_obj.strftime("%d %b %Y")
            # If it's already just a date without time, return as is
            return date_value
        except:
            # If parsing fails, return as is
            return date_value
    
    # Handle datetime objects
    try:
        return date_value.strftime("%d %b %Y")
    except:
        # If anything goes wrong, return as is
        return date_value


def create_clinical_notes_query(org_id: int, volunteer_id: int):
    """Create subquery for clinical notes - sorted by date DESC"""
    # Create a CTE/subquery that orders first, then aggregate
    ordered_notes = (
        select(
            MyVolunteersNotes.internal_id,
            MyVolunteersNotes.clinical_notes_date,
            MyVolunteersNotes.clinical_notes_text,
            MyVolunteersNotes.source_id,
        )
        .where(
            and_(
                MyVolunteersNotes.org_id == org_id,
                MyVolunteersNotes.volunteer_id == volunteer_id
            )
        )
        .order_by(nullslast(desc(MyVolunteersNotes.clinical_notes_date)))
        .subquery()
    )
    
    return (
        select(
            func.json_agg(
                func.json_build_object(
                    'clinical_notes_display_id', ordered_notes.c.internal_id,
                    'clinical_notes_date', ordered_notes.c.clinical_notes_date,
                    'clinical_notes_text', ordered_notes.c.clinical_notes_text,
                    'source_id', ordered_notes.c.source_id,
                )
            ).label('clinical_notes_results')
        )
        .select_from(ordered_notes)
    )


def create_medications_subquery(org_id: int, volunteer_id: int):
    """Create subquery for medications - sorted by start date DESC"""
    ordered_meds = (
        select(
            MyVolunteersMedications.med_code,
            MyVolunteersMedications.med_name,
            MyVolunteersMedications.med_other_name,
            MyVolunteersMedications.med_start_date,
            MyVolunteersMedications.med_end_date,
            MyVolunteersMedications.med_dosage,
            MyVolunteersMedications.med_frequency,
            MyVolunteersMedications.med_route,
            MyVolunteersMedications.med_reason,
            MyVolunteersMedications.med_category,
            MyVolunteersMedications.med_status,
            MyVolunteersMedications.med_intent,
            MyVolunteersMedications.med_reference,
        )
        .where(
            and_(
                MyVolunteersMedications.org_id == org_id,
                MyVolunteersMedications.volunteer_id == volunteer_id
            )
        )
        .order_by(nullslast(desc(MyVolunteersMedications.med_start_date)))
        .subquery()
    )
    
    return (
        select(
            func.json_agg(
                func.json_build_object(
                    'med_code', ordered_meds.c.med_code,
                    'med_name', ordered_meds.c.med_name,
                    'med_other_name', ordered_meds.c.med_other_name,
                    'med_start_date', ordered_meds.c.med_start_date,
                    'med_end_date', ordered_meds.c.med_end_date,
                    'med_dosage', ordered_meds.c.med_dosage,
                    'med_frequency', ordered_meds.c.med_frequency,
                    'med_route', ordered_meds.c.med_route,
                    'med_reason', ordered_meds.c.med_reason,
                    'med_category', ordered_meds.c.med_category,
                    'med_status', ordered_meds.c.med_status,
                    'med_intent', ordered_meds.c.med_intent,
                    'med_reference', ordered_meds.c.med_reference,
                )
            ).label('med_results')
        )
        .select_from(ordered_meds)
    )


def create_conditions_subquery(org_id: int, volunteer_id: int):
    """Create subquery for conditions - sorted by start date DESC"""
    ordered_conditions = (
        select(
            MyVolunteersConditions.condition_code,
            MyVolunteersConditions.condition_name,
            MyVolunteersConditions.condition_start_date,
            MyVolunteersConditions.condition_end_date,
            MyVolunteersConditions.condition_category,
            MyVolunteersConditions.condition_status,
            MyVolunteersConditions.condition_severity,
        )
        .where(
            and_(
                MyVolunteersConditions.org_id == org_id,
                MyVolunteersConditions.volunteer_id == volunteer_id
            )
        )
        .order_by(nullslast(desc(MyVolunteersConditions.condition_start_date)))
        .subquery()
    )
    
    return (
        select(
            func.json_agg(
                func.json_build_object(
                    'condition_code', ordered_conditions.c.condition_code,
                    'condition_name', ordered_conditions.c.condition_name,
                    'condition_start_date', ordered_conditions.c.condition_start_date,
                    'condition_end_date', ordered_conditions.c.condition_end_date,
                    'condition_category', ordered_conditions.c.condition_category,
                    'condition_status', ordered_conditions.c.condition_status,
                    'condition_severity', ordered_conditions.c.condition_severity,
                )
            ).label('con_results')
        )
        .select_from(ordered_conditions)
    )


def create_diagnostic_reports_subquery(org_id: int, volunteer_id: int):
    """Create subquery for diagnostic reports - sorted by start date DESC"""
    ordered_reports = (
        select(
            MyVolunteersDiagnosticReport.report_name,
            MyVolunteersDiagnosticReport.report_start_date,
            MyVolunteersDiagnosticReport.report_end_date,
            MyVolunteersDiagnosticReport.report_category,
            MyVolunteersDiagnosticReport.report_status,
            MyVolunteersDiagnosticReport.report_type,
        )
        .where(
            and_(
                MyVolunteersDiagnosticReport.org_id == org_id,
                MyVolunteersDiagnosticReport.volunteer_id == volunteer_id
            )
        )
        .order_by(nullslast(desc(MyVolunteersDiagnosticReport.report_start_date)))
        .subquery()
    )
    
    return (
        select(
            func.json_agg(
                func.json_build_object(
                    'report_name', ordered_reports.c.report_name,
                    'report_start_date', ordered_reports.c.report_start_date,
                    'report_end_date', ordered_reports.c.report_end_date,
                    'report_category', ordered_reports.c.report_category,
                    'report_status', ordered_reports.c.report_status,
                    'report_type', ordered_reports.c.report_type,
                )
            ).label('dig_results')
        )
        .select_from(ordered_reports)
    )


def create_vital_signs_subquery(org_id: int, volunteer_id: int):
    """Create subquery for vital signs - sorted by start date DESC"""
    ordered_vs = (
        select(
            MyVolunteersVitalSigns.vs_code,
            MyVolunteersVitalSigns.vs_name,
            MyVolunteersVitalSigns.vs_start_date,
            MyVolunteersVitalSigns.vs_result_value,
            MyVolunteersVitalSigns.vs_result_unit,
            MyVolunteersVitalSigns.vs_category,
            MyVolunteersVitalSigns.vs_status,
        )
        .where(
            and_(
                MyVolunteersVitalSigns.org_id == org_id,
                MyVolunteersVitalSigns.volunteer_id == volunteer_id
            )
        )
        .order_by(nullslast(desc(MyVolunteersVitalSigns.vs_start_date)))
        .subquery()
    )
    
    return (
        select(
            func.json_agg(
                func.json_build_object(
                    'vs_code', ordered_vs.c.vs_code,
                    'vs_name', ordered_vs.c.vs_name,
                    'vs_start_date', ordered_vs.c.vs_start_date,
                    'vs_result_value', ordered_vs.c.vs_result_value,
                    'vs_result_unit', ordered_vs.c.vs_result_unit,
                    'vs_category', ordered_vs.c.vs_category,
                    'vs_status', ordered_vs.c.vs_status,
                )
            ).label('vs_results')
        )
        .select_from(ordered_vs)
    )


def create_lab_results_subquery(org_id: int, volunteer_id: int):
    """Create subquery for lab results - sorted by start date DESC"""
    ordered_labs = (
        select(
            MyVolunteersLabResults.lb_code,
            MyVolunteersLabResults.lb_name,
            MyVolunteersLabResults.lb_start_date,
            MyVolunteersLabResults.lb_result_value,
            MyVolunteersLabResults.lb_result_unit,
            MyVolunteersLabResults.lb_category,
            MyVolunteersLabResults.lb_status,
        )
        .where(
            and_(
                MyVolunteersLabResults.org_id == org_id,
                MyVolunteersLabResults.volunteer_id == volunteer_id
            )
        )
        .order_by(nullslast(desc(MyVolunteersLabResults.lb_start_date)))
        .subquery()
    )
    
    return (
        select(
            func.json_agg(
                func.json_build_object(
                    'lb_code', ordered_labs.c.lb_code,
                    'lb_name', ordered_labs.c.lb_name,
                    'lb_start_date', ordered_labs.c.lb_start_date,
                    'lb_result_value', ordered_labs.c.lb_result_value,
                    'lb_result_unit', ordered_labs.c.lb_result_unit,
                    'lb_category', ordered_labs.c.lb_category,
                    'lb_status', ordered_labs.c.lb_status,
                )
            ).label('lab_results')
        )
        .select_from(ordered_labs)
    )


def create_care_plans_subquery(org_id: int, volunteer_id: int):
    """Create subquery for care plans - sorted by created date DESC"""
    ordered_care_plans = (
        select(
            MyVolunteersCarePlan.care_plan_text,
            MyVolunteersCarePlan.created_date,
            MyVolunteersCarePlan.care_plan_category,
            MyVolunteersCarePlan.care_plan_status,
            MyVolunteersCarePlan.care_plan_intent,
        )
        .where(
            and_(
                MyVolunteersCarePlan.org_id == org_id,
                MyVolunteersCarePlan.volunteer_id == volunteer_id
            )
        )
        .order_by(nullslast(desc(MyVolunteersCarePlan.created_date)))
        .subquery()
    )
    
    return (
        select(
            func.json_agg(
                func.json_build_object(
                    'care_plan_text', ordered_care_plans.c.care_plan_text,
                    'created_date', ordered_care_plans.c.created_date,
                    'care_plan_category', ordered_care_plans.c.care_plan_category,
                    'care_plan_status', ordered_care_plans.c.care_plan_status,
                    'care_plan_intent', ordered_care_plans.c.care_plan_intent,
                )
            ).label('care_plan_results')
        )
        .select_from(ordered_care_plans)
    )


def create_documents_subquery(org_id: int, volunteer_id: int):
    """Create subquery for documents - sorted by doc date DESC"""
    ordered_docs = (
        select(
            MyVolunteersDocuments.doc_date,
            MyVolunteersDocuments.doc_type,
            MyVolunteersDocuments.doc_category,
            MyVolunteersDocuments.source,
            MyVolunteersDocuments.doc_title,
            MyVolunteersDocuments.doc_filetype,
            MyVolunteersDocuments.ocr_done,
            MyVolunteersDocuments.doc_status,
            MyVolunteersDocuments.s3_key,
            MyVolunteersDocuments.source_id,
        )
        .where(
            and_(
                MyVolunteersDocuments.org_id == org_id,
                MyVolunteersDocuments.volunteer_id == volunteer_id
            )
        )
        .order_by(nullslast(desc(MyVolunteersDocuments.doc_date)))
        .subquery()
    )
    
    return (
        select(
            func.json_agg(
                func.json_build_object(
                    'doc_date', ordered_docs.c.doc_date,
                    'doc_type', ordered_docs.c.doc_type,
                    'doc_category', ordered_docs.c.doc_category,
                    'source', ordered_docs.c.source,
                    'doc_title', ordered_docs.c.doc_title,
                    'doc_filetype', ordered_docs.c.doc_filetype,
                    'ocr_done', ordered_docs.c.ocr_done,
                    'doc_status', ordered_docs.c.doc_status,
                    's3_key', ordered_docs.c.s3_key,
                    'source_id', ordered_docs.c.source_id,
                )
            ).label('doc_results')
        )
        .select_from(ordered_docs)
    )


def create_procedures_subquery(org_id: int, volunteer_id: int):
    """Create subquery for procedures - sorted by start date DESC"""
    ordered_procedures = (
        select(
            MyVolunteersProcedures.proc_code,
            MyVolunteersProcedures.proc_name,
            MyVolunteersProcedures.proc_start_date,
            MyVolunteersProcedures.proc_status,
            MyVolunteersProcedures.proc_category,
        )
        .where(
            and_(
                MyVolunteersProcedures.org_id == org_id,
                MyVolunteersProcedures.volunteer_id == volunteer_id
            )
        )
        .order_by(nullslast(desc(MyVolunteersProcedures.proc_start_date)))
        .subquery()
    )
    
    return (
        select(
            func.json_agg(
                func.json_build_object(
                    'proc_code', ordered_procedures.c.proc_code,
                    'proc_name', ordered_procedures.c.proc_name,
                    'proc_start_date', ordered_procedures.c.proc_start_date,
                    'proc_status', ordered_procedures.c.proc_status,
                    'proc_category', ordered_procedures.c.proc_category,
                )
            ).label('procedure_results')
        )
        .select_from(ordered_procedures)
    )


def create_allergy_subquery(org_id: int, volunteer_id: int):
    """Create subquery for allergies - sorted by start date DESC"""
    ordered_allergies = (
        select(
            MyVolunteersAllergyIntolerance.alrgint_code,
            MyVolunteersAllergyIntolerance.alrgint_name,
            MyVolunteersAllergyIntolerance.alrgint_start_date,
            MyVolunteersAllergyIntolerance.alrgint_reaction,
            MyVolunteersAllergyIntolerance.alrgint_category,
            MyVolunteersAllergyIntolerance.alrgint_status,
            MyVolunteersAllergyIntolerance.alrgint_severity,
        )
        .where(
            and_(
                MyVolunteersAllergyIntolerance.org_id == org_id,
                MyVolunteersAllergyIntolerance.volunteer_id == volunteer_id
            )
        )
        .order_by(nullslast(desc(MyVolunteersAllergyIntolerance.alrgint_start_date)))
        .subquery()
    )
    
    return (
        select(
            func.json_agg(
                func.json_build_object(
                    'alrgint_code', ordered_allergies.c.alrgint_code,
                    'alrgint_name', ordered_allergies.c.alrgint_name,
                    'alrgint_start_date', ordered_allergies.c.alrgint_start_date,
                    'alrgint_reaction', ordered_allergies.c.alrgint_reaction,
                    'alrgint_category', ordered_allergies.c.alrgint_category,
                    'alrgint_status', ordered_allergies.c.alrgint_status,
                    'alrgint_severity', ordered_allergies.c.alrgint_severity,
                )
            ).label('allergy_results')
        )
        .select_from(ordered_allergies)
    )


def post_process_results(results: Dict[str, Any]) -> Dict[str, Any]:
    """
    Post-process results to format dates and clean up data structures
    """
    # Format dates in allergy results
    for item in results.get('allergy_results', []):
        item['alrgint_start_date'] = format_date(item.get('alrgint_start_date'))

    # Format dates in care plan results
    for item in results.get('care_plan_results', []):
        item['created_date'] = format_date(item.get('created_date'))

    # Format dates in condition results
    for item in results.get('con_results', []):
        item['condition_start_date'] = format_date(item.get('condition_start_date'))
        item['condition_end_date'] = format_date(item.get('condition_end_date'))

    # Format dates in diagnostic reports
    for item in results.get('dig_results', []):
        item['report_start_date'] = format_date(item.get('report_start_date'))
        item['report_end_date'] = format_date(item.get('report_end_date'))

    # Format dates in documents
    documents_map = {}
    for item in results.get('doc_results', []):
        item['doc_date'] = format_date(item.get('doc_date'))
        documents_map[item['source_id']] = item  # Map documents by source_id for easy lookup

    for item in results.get('clinical_notes', []):
        source_id = item.get('source_id')
        if source_id and source_id in documents_map:
            item['document'] = documents_map[source_id]  # Attach document details to clinical note

    # Format dates in lab results
    for item in results.get('lab_results', []):
        item['lb_start_date'] = format_date(item.get('lb_start_date'))

    # Format dates in medications
    for item in results.get('med_results', []):
        item['med_start_date'] = format_date(item.get('med_start_date'))
        item['med_end_date'] = format_date(item.get('med_end_date'))

    # Format dates in procedures
    for item in results.get('procedure_results', []):
        item['proc_start_date'] = format_date(item.get('proc_start_date'))

    # Format dates in vital signs
    for item in results.get('vs_results', []):
        item['vs_start_date'] = format_date(item.get('vs_start_date'))

    return results


async def get_volunteer_details(form: GetVolunteerDetailsForm, db: DBSession):
    """
    Get complete volunteer information including demographics and all clinical data
    
    Performance optimized version:
    - Uses scalar subqueries instead of joins to avoid cartesian products
    - Each subquery is filtered by volunteer_id for better performance
    - Results are sorted by date in descending order
    """
    
    # First, verify volunteer exists and get basic info
    volunteer_query = (
        select(MyVolunteers)
        .where(
            and_(
                MyVolunteers.org_id == form.org_id,
                MyVolunteers.id == form.volunteer_id
            )
        )
    )
    
    volunteer_result = await db.execute(volunteer_query)
    volunteer = volunteer_result.scalar_one_or_none()
    
    if not volunteer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Volunteer not found"
        )
    
    # Execute all subqueries in parallel using scalar subqueries
    # This is more efficient than multiple left joins
    main_query = select(
        MyVolunteers.id,
        MyVolunteers.source_id,
        MyVolunteers.gender,
        MyVolunteers.birth_date,
        MyVolunteers.age,
        MyVolunteers.name,
        MyVolunteers.display_demographic_details,
        MyVolunteers.key_trial,
        MyVolunteers.display_enrollment_status,
        MyVolunteers.last_seen_datetime,
        MyVolunteers.closest_facility,
        MyVolunteers.observations,
        MyVolunteers.notes,
        MyVolunteers.tags,
        MyVolunteers.volunteer_list_names,
        create_clinical_notes_query(form.org_id, form.volunteer_id).scalar_subquery(),
        create_medications_subquery(form.org_id, form.volunteer_id).scalar_subquery(),
        create_conditions_subquery(form.org_id, form.volunteer_id).scalar_subquery(),
        create_diagnostic_reports_subquery(form.org_id, form.volunteer_id).scalar_subquery(),
        create_vital_signs_subquery(form.org_id, form.volunteer_id).scalar_subquery(),
        create_lab_results_subquery(form.org_id, form.volunteer_id).scalar_subquery(),
        create_care_plans_subquery(form.org_id, form.volunteer_id).scalar_subquery(),
        create_documents_subquery(form.org_id, form.volunteer_id).scalar_subquery(),
        create_procedures_subquery(form.org_id, form.volunteer_id).scalar_subquery(),
        create_allergy_subquery(form.org_id, form.volunteer_id).scalar_subquery(),
    ).where(
        and_(
            MyVolunteers.org_id == form.org_id,
            MyVolunteers.id == form.volunteer_id
        )
    )

    # Execute the query
    result = await db.execute(main_query)
    data = result.first()

    if not data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Volunteer not found"
        )

    # Unpack results
    (
        volunteer_id,
        source_id,
        gender,
        birth_date,
        age,
        name,
        display_demographic_details,
        key_trial,
        display_enrollment_status,
        last_seen_datetime,
        closest_facility,
        observations,
        notes,
        tags,
        volunteer_list_names,
        clinical_notes_results,
        med_results,
        con_results,
        dig_results,
        vs_results,
        lab_results,
        care_plan_results,
        doc_results,
        procedure_results,
        allergy_results
    ) = data

    # Build complete response
    response = {
        # Demographics
        'id': volunteer_id,
        'source_id': source_id,
        'gender': gender,
        'birth_date': format_date(birth_date),
        'age': age,
        'name': name,
        'display_demographic_details': display_demographic_details,
        'key_trial': key_trial,
        'display_enrollment_status': display_enrollment_status,
        'last_seen_datetime': last_seen_datetime.strftime("%d %b %Y") if last_seen_datetime else None,
        'closest_facility': closest_facility,
        'observations': observations or [],
        'notes': notes,
        'tags': tags,
        'volunteer_list_names': volunteer_list_names,
        # Clinical data (all sorted by date DESC with nulls last)
        "clinical_notes": clinical_notes_results or [],
        "med_results": med_results or [],
        "con_results": con_results or [],
        "dig_results": dig_results or [],
        "vs_results": vs_results or [],
        "lab_results": lab_results or [],
        "care_plan_results": care_plan_results or [],
        "doc_results": doc_results or [],
        "procedure_results": procedure_results or [],
        "allergy_results": allergy_results or []
    }

    # Post-process results to format dates
    return post_process_results(response)


async def handler(form: GetVolunteerDetailsForm, db: DBSession):
    """
    Get complete volunteer details.
    Returns all demographic and clinical data for a specific volunteer.
    
    All sub-results are sorted by date in descending order (most recent first).
    """
    try:
        volunteer_data = await get_volunteer_details(form, db)
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Volunteer details retrieved successfully",
            data=volunteer_data
        )
            
    except HTTPException:
        raise
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving volunteer details: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving volunteer details"
        )
    except Exception as e:
        logger.error(f"Unexpected error retrieving volunteer details: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred retrieving volunteer details"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetVolunteerDetailsForm(
        user_id=47,
        org_id=105,
        volunteer_id=25785,
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
