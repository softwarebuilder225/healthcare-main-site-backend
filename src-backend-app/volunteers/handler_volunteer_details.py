import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, func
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


def create_clinical_notes_query(org_id: int):
    """Create subquery for clinical notes"""
    return (
        select(
            MyVolunteersNotes.org_id,
            MyVolunteersNotes.volunteer_id,
            func.json_agg(
                func.json_build_object(
                    'clinical_notes_display_id', MyVolunteersNotes.internal_id,
                    'clinical_notes_date', MyVolunteersNotes.clinical_notes_date,
                    'clinical_notes_text', MyVolunteersNotes.clinical_notes_text,
                )
            ).label('clinical_notes_results')
        )
        .where(MyVolunteersNotes.org_id == org_id)
        .group_by(
            MyVolunteersNotes.org_id,
            MyVolunteersNotes.volunteer_id
        )
        .subquery()
    )


def create_medications_subquery(org_id: int):
    """Create subquery for medications"""
    return (
        select(
            MyVolunteersMedications.org_id,
            MyVolunteersMedications.volunteer_id,
            func.json_agg(
                func.json_build_object(
                    'med_code', MyVolunteersMedications.med_code,
                    'med_name', MyVolunteersMedications.med_name,
                    'med_other_name', MyVolunteersMedications.med_other_name,
                    'med_start_date', MyVolunteersMedications.med_start_date,
                    'med_end_date', MyVolunteersMedications.med_end_date,
                    'med_dosage', MyVolunteersMedications.med_dosage,
                    'med_frequency', MyVolunteersMedications.med_frequency,
                    'med_route', MyVolunteersMedications.med_route,
                    'med_reason', MyVolunteersMedications.med_reason,
                    'med_category', MyVolunteersMedications.med_category,
                    'med_status', MyVolunteersMedications.med_status,
                    'med_intent', MyVolunteersMedications.med_intent,
                    'med_reference', MyVolunteersMedications.med_reference,
                )
            ).label('med_results')
        )
        .where(MyVolunteersMedications.org_id == org_id)
        .group_by(
            MyVolunteersMedications.org_id,
            MyVolunteersMedications.volunteer_id
        )
        .subquery()
    )


def create_conditions_subquery(org_id: int):
    """Create subquery for conditions"""
    return (
        select(
            MyVolunteersConditions.org_id,
            MyVolunteersConditions.volunteer_id,
            func.json_agg(
                func.json_build_object(
                    'condition_code', MyVolunteersConditions.condition_code,
                    'condition_name', MyVolunteersConditions.condition_name,
                    'condition_start_date', MyVolunteersConditions.condition_start_date,
                    'condition_end_date', MyVolunteersConditions.condition_end_date,
                    'condition_category', MyVolunteersConditions.condition_category,
                    'condition_status', MyVolunteersConditions.condition_status,
                    'condition_severity', MyVolunteersConditions.condition_severity,
                )
            ).label('con_results')
        )
        .where(MyVolunteersConditions.org_id == org_id)
        .group_by(
            MyVolunteersConditions.org_id,
            MyVolunteersConditions.volunteer_id
        )
        .subquery()
    )


def create_diagnostic_reports_subquery(org_id: int):
    """Create subquery for diagnostic reports"""
    return (
        select(
            MyVolunteersDiagnosticReport.org_id,
            MyVolunteersDiagnosticReport.volunteer_id,
            func.json_agg(
                func.json_build_object(
                    'report_name', MyVolunteersDiagnosticReport.report_name,
                    'report_start_date', MyVolunteersDiagnosticReport.report_start_date,
                    'report_end_date', MyVolunteersDiagnosticReport.report_end_date,
                    'report_category', MyVolunteersDiagnosticReport.report_category,
                    'report_status', MyVolunteersDiagnosticReport.report_status,
                    'report_type', MyVolunteersDiagnosticReport.report_type,
                )
            ).label('dig_results')
        )
        .where(MyVolunteersDiagnosticReport.org_id == org_id)
        .group_by(
            MyVolunteersDiagnosticReport.org_id,
            MyVolunteersDiagnosticReport.volunteer_id
        )
        .subquery()
    )


def create_vital_signs_subquery(org_id: int):
    """Create subquery for vital signs"""
    return (
        select(
            MyVolunteersVitalSigns.org_id,
            MyVolunteersVitalSigns.volunteer_id,
            func.json_agg(
                func.json_build_object(
                    'vs_code', MyVolunteersVitalSigns.vs_code,
                    'vs_name', MyVolunteersVitalSigns.vs_name,
                    'vs_start_date', MyVolunteersVitalSigns.vs_start_date,
                    'vs_result_value', MyVolunteersVitalSigns.vs_result_value,
                    'vs_result_unit', MyVolunteersVitalSigns.vs_result_unit,
                    'vs_category', MyVolunteersVitalSigns.vs_category,
                    'vs_status', MyVolunteersVitalSigns.vs_status,
                )
            ).label('obs_results')
        )
        .where(MyVolunteersVitalSigns.org_id == org_id)
        .group_by(
            MyVolunteersVitalSigns.org_id,
            MyVolunteersVitalSigns.volunteer_id
        )
        .subquery()
    )


def create_lab_results_subquery(org_id: int):
    """Create subquery for lab results"""
    return (
        select(
            MyVolunteersLabResults.org_id,
            MyVolunteersLabResults.volunteer_id,
            func.json_agg(
                func.json_build_object(
                    'lb_code', MyVolunteersLabResults.lb_code,
                    'lb_name', MyVolunteersLabResults.lb_name,
                    'lb_start_date', MyVolunteersLabResults.lb_start_date,
                    'lb_result_value', MyVolunteersLabResults.lb_result_value,
                    'lb_result_unit', MyVolunteersLabResults.lb_result_unit,
                    'lb_category', MyVolunteersLabResults.lb_category,
                    'lb_status', MyVolunteersLabResults.lb_status,
                )
            ).label('lab_results')
        )
        .where(MyVolunteersLabResults.org_id == org_id)
        .group_by(
            MyVolunteersLabResults.org_id,
            MyVolunteersLabResults.volunteer_id
        )
        .subquery()
    )


def create_care_plans_subquery(org_id: int):
    """Create subquery for care plans"""
    return (
        select(
            MyVolunteersCarePlan.org_id,
            MyVolunteersCarePlan.volunteer_id,
            func.json_agg(
                func.json_build_object(
                    'care_plan_text', MyVolunteersCarePlan.care_plan_text,
                    'created_date', MyVolunteersCarePlan.created_date,
                    'care_plan_category', MyVolunteersCarePlan.care_plan_category,
                    'care_plan_status', MyVolunteersCarePlan.care_plan_status,
                    'care_plan_intent', MyVolunteersCarePlan.care_plan_intent,
                )
            ).label('care_plan_results')
        )
        .where(MyVolunteersCarePlan.org_id == org_id)
        .group_by(
            MyVolunteersCarePlan.org_id,
            MyVolunteersCarePlan.volunteer_id
        )
        .subquery()
    )


def create_documents_subquery(org_id: int):
    """Create subquery for documents"""
    return (
        select(
            MyVolunteersDocuments.org_id,
            MyVolunteersDocuments.volunteer_id,
            func.json_agg(
                func.json_build_object(
                    'doc_date', MyVolunteersDocuments.doc_date,
                    'doc_type', MyVolunteersDocuments.doc_type,
                    'doc_category', MyVolunteersDocuments.doc_category,
                    'source', MyVolunteersDocuments.source,
                    'doc_title', MyVolunteersDocuments.doc_title,
                    'doc_filetype', MyVolunteersDocuments.doc_filetype,
                    'ocr_status', MyVolunteersDocuments.ocr_status,
                    'doc_status', MyVolunteersDocuments.doc_status,
                    's3_key', MyVolunteersDocuments.s3_key,
                )
            ).label('doc_results')
        )
        .where(MyVolunteersDocuments.org_id == org_id)
        .group_by(
            MyVolunteersDocuments.org_id,
            MyVolunteersDocuments.volunteer_id
        )
        .subquery()
    )


def create_procedures_subquery(org_id: int):
    """Create subquery for procedures"""
    return (
        select(
            MyVolunteersProcedures.org_id,
            MyVolunteersProcedures.volunteer_id,
            func.json_agg(
                func.json_build_object(
                    'proc_code', MyVolunteersProcedures.proc_code,
                    'proc_name', MyVolunteersProcedures.proc_name,
                    'proc_start_date', MyVolunteersProcedures.proc_start_date,
                    'proc_status', MyVolunteersProcedures.proc_status,
                    'proc_category', MyVolunteersProcedures.proc_category,
                )
            ).label('procedure_results')
        )
        .where(MyVolunteersProcedures.org_id == org_id)
        .group_by(
            MyVolunteersProcedures.org_id,
            MyVolunteersProcedures.volunteer_id
        )
        .subquery()
    )


def create_allergy_subquery(org_id: int):
    """Create subquery for allergies"""
    return (
        select(
            MyVolunteersAllergyIntolerance.org_id,
            MyVolunteersAllergyIntolerance.volunteer_id,
            func.json_agg(
                func.json_build_object(
                    'alrgint_code', MyVolunteersAllergyIntolerance.alrgint_code,
                    'alrgint_name', MyVolunteersAllergyIntolerance.alrgint_name,
                    'alrgint_start_date', MyVolunteersAllergyIntolerance.alrgint_start_date,
                    'alrgint_reaction', MyVolunteersAllergyIntolerance.alrgint_reaction,
                    'alrgint_category', MyVolunteersAllergyIntolerance.alrgint_category,
                    'alrgint_status', MyVolunteersAllergyIntolerance.alrgint_status,
                    'alrgint_severity', MyVolunteersAllergyIntolerance.alrgint_severity,
                )
            ).label('allergy_results')
        )
        .where(MyVolunteersAllergyIntolerance.org_id == org_id)
        .group_by(
            MyVolunteersAllergyIntolerance.org_id,
            MyVolunteersAllergyIntolerance.volunteer_id
        )
        .subquery()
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
    for item in results.get('doc_results', []):
        item['doc_date'] = format_date(item.get('doc_date'))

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
    for item in results.get('obs_results', []):
        item['vs_start_date'] = format_date(item.get('vs_start_date'))

    return results


async def get_volunteer_details(form: GetVolunteerDetailsForm, db: DBSession):
    """
    Get complete volunteer information including demographics and all clinical data
    """
    # Create all subqueries
    clinical_notes_query = create_clinical_notes_query(form.org_id)
    meds_sub_query = create_medications_subquery(form.org_id)
    conditions_subquery = create_conditions_subquery(form.org_id)
    diagnostic_reports_subquery = create_diagnostic_reports_subquery(form.org_id)
    obs_vs_subquery = create_vital_signs_subquery(form.org_id)
    obs_lb_subquery = create_lab_results_subquery(form.org_id)
    care_plans_subquery = create_care_plans_subquery(form.org_id)
    documents_subquery = create_documents_subquery(form.org_id)
    procedures_subquery = create_procedures_subquery(form.org_id)
    allergy_subquery = create_allergy_subquery(form.org_id)

    # Main query that joins everything including demographics
    main_query = (
        select(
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
            clinical_notes_query.c.clinical_notes_results,
            meds_sub_query.c.med_results,
            conditions_subquery.c.con_results,
            diagnostic_reports_subquery.c.dig_results,
            obs_vs_subquery.c.obs_results,
            obs_lb_subquery.c.lab_results,
            care_plans_subquery.c.care_plan_results,
            documents_subquery.c.doc_results,
            procedures_subquery.c.procedure_results,
            allergy_subquery.c.allergy_results
        )
        .select_from(MyVolunteers)
        .outerjoin(
            clinical_notes_query,
            and_(
                MyVolunteers.org_id == clinical_notes_query.c.org_id,
                MyVolunteers.id == clinical_notes_query.c.volunteer_id
            )
        )
        .outerjoin(
            meds_sub_query,
            and_(
                MyVolunteers.org_id == meds_sub_query.c.org_id,
                MyVolunteers.id == meds_sub_query.c.volunteer_id
            )
        )
        .outerjoin(
            conditions_subquery,
            and_(
                MyVolunteers.org_id == conditions_subquery.c.org_id,
                MyVolunteers.id == conditions_subquery.c.volunteer_id
            )
        )
        .outerjoin(
            diagnostic_reports_subquery,
            and_(
                MyVolunteers.org_id == diagnostic_reports_subquery.c.org_id,
                MyVolunteers.id == diagnostic_reports_subquery.c.volunteer_id
            )
        )
        .outerjoin(
            obs_vs_subquery,
            and_(
                MyVolunteers.org_id == obs_vs_subquery.c.org_id,
                MyVolunteers.id == obs_vs_subquery.c.volunteer_id
            )
        )
        .outerjoin(
            obs_lb_subquery,
            and_(
                MyVolunteers.org_id == obs_lb_subquery.c.org_id,
                MyVolunteers.id == obs_lb_subquery.c.volunteer_id
            )
        )
        .outerjoin(
            care_plans_subquery,
            and_(
                MyVolunteers.org_id == care_plans_subquery.c.org_id,
                MyVolunteers.id == care_plans_subquery.c.volunteer_id
            )
        )
        .outerjoin(
            documents_subquery,
            and_(
                MyVolunteers.org_id == documents_subquery.c.org_id,
                MyVolunteers.id == documents_subquery.c.volunteer_id
            )
        )
        .outerjoin(
            procedures_subquery,
            and_(
                MyVolunteers.org_id == procedures_subquery.c.org_id,
                MyVolunteers.id == procedures_subquery.c.volunteer_id
            )
        )
        .outerjoin(
            allergy_subquery,
            and_(
                MyVolunteers.org_id == allergy_subquery.c.org_id,
                MyVolunteers.id == allergy_subquery.c.volunteer_id
            )
        )
        .where(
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
        obs_results,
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
        # Clinical data
        "clinical_notes": clinical_notes_results or [],
        "med_results": med_results or [],
        "con_results": con_results or [],
        "dig_results": dig_results or [],
        "obs_results": obs_results or [],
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
        org_id=1,
        volunteer_id=76426,
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
