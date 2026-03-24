import json
import logging
import traceback

from typing         import Any, Dict, Optional
from pydantic       import BaseModel, Field
from sqlalchemy     import delete, desc, select

from common.utils.config_settings                      import get_settings
from common.models.api_models                          import StandardResponse, ResponseStatus
from common.db.dependencies                            import DBSession
from common.sqlalchemy_models.my_trials.prescreening.ie import (
    IESource, KitsaIESplit, IEQueryMapping, QueryRegistry, IEQueryRegistryEmbeddings
)
from common.utils.util_user_permissions                import check_kitsa_admin_superadmin
from common.utils.util_general                         import get_ssm_parameter_value
from common.utils.prescreen.smart_match                import get_criteria_weight_mapping, get_criteria_weight_category

from kitsa_admin.ie.utils.utils_websocket                   import websocket_manager, Message
from kitsa_admin.ie.split.generate.split_source_criteria    import split_source_criteria


logger = logging.getLogger(__name__)


class IESplitGenerateRequestForm(BaseModel):
    user_id:    Optional[int]   = Field(None, description="Enter User ID")
    trial_id:   Optional[int]   = Field(None, description="PK")
    confirm:    Optional[bool]  = Field(False, description="Confirmation flag to proceed with splitting")
    source_criteria: str        = Field(..., description="Source inclusion/exclusion criteria text")


async def generate_split(form: IESplitGenerateRequestForm, db: DBSession) -> Dict[str, Any]:
    is_authorized = await check_kitsa_admin_superadmin(form.user_id, db)
    if not is_authorized:
        raise Exception("Unauthorized: User does not have admin or superadmin privileges.")

    trial_id          = form.trial_id
    source_criteria   = form.source_criteria
    confirm           = form.confirm
    stage             = get_settings().STAGE

    result = await db.execute(select(IESource, KitsaIESplit).outerjoin(
        KitsaIESplit, IESource.id == KitsaIESplit.ie_source_id
    ).where(IESource.id==trial_id))
    
    rows = result.all()
    ie_source = rows[0][0]
    ie_splits = [row[1] for row in rows]
    if ie_source is None:
        raise Exception("IE Source Not Found")    

    existing_records = ie_splits

    if confirm != True:
        if existing_records.count() > 0:
            raise Exception(f"Records already exist for trial id: {trial_id}")


    if source_criteria:
        split_criteria = split_source_criteria(source_criteria)

        if not split_criteria:
            raise Exception(f"Error in response from LLM for trial id: {trial_id}")

        # Deleting existing entries for the Trial ID and version - both from KitsaIESplit, IEQueryMapping, QueryRegistry and IEQueryRegistryEmbeddings
        query_stmt = (
            select(
                IEQueryMapping.query_id,
            )
            .where(IEQueryMapping.ie_source_id == ie_source.id)
            .distinct()
        )

        result = await db.execute(query_stmt)
        distinct_queries = result.fetchall()

        if distinct_queries:
            logger.info(f"Found {len(distinct_queries)} distinct queries for ie_source_id={ie_source.id}")
            affected_query_ids = [q.query_id for q in distinct_queries]

            await db.execute(delete(IEQueryRegistryEmbeddings).where(IEQueryRegistryEmbeddings.query_id.in_(affected_query_ids)))
            await db.execute(delete(QueryRegistry).where(QueryRegistry.query_id.in_(affected_query_ids)))

        await db.execute(delete(KitsaIESplit).where(KitsaIESplit.ie_source_id==ie_source.id))
        await db.execute(delete(IEQueryMapping).where(IEQueryMapping.ie_source_id==ie_source.id))

        # Inserting new entries
        criteria_id = 1
        for criteria_type, criteria_list in split_criteria.items():
            
            for criterion in criteria_list:
                if criteria_type == "inclusion":
                    criterion_text = criterion.get("individual_complex_complete_inclusion_criteria")
                elif criteria_type == "exclusion":
                    criterion_text = criterion.get("exclusion_complex_complete_criteria_text")
                importance = criterion.get("criteria_importance", "highest").lower()

                # Insert into KitsaIESplit
                ie_split = KitsaIESplit(
                    ie_source_id    = ie_source.id,
                    criteria_type   = criteria_type,
                    criteria_id     = criteria_id,
                    criteria_weight = get_criteria_weight_mapping(importance),
                    criteria_text   = criterion_text
                )
                db.add(ie_split)
                criteria_id += 1

        print(f"Successfully updated criteria and query mappings details in postgresql DB for Trial id: {trial_id}")

        # Set IE Source Split Flag
        ie_source.split_yn = True
        ie_source.query_mapped_yn = False

        await db.commit()

    trial_split_details = (
        await db.execute(
            select(KitsaIESplit).where(
                KitsaIESplit.ie_source_id==ie_source.id
            ).order_by(
                desc(KitsaIESplit.criteria_type),
                KitsaIESplit.criteria_id
            ))
        ).scalars().all()

    output = {
        "trial_criteria_split_data": [
            {
                'criteria_id'       : rec.criteria_id,
                'criteria_type'     : rec.criteria_type,
                'criteria_text'     : rec.criteria_text,
                'criteria_weight'   : get_criteria_weight_category(rec.criteria_weight),
            }
            for rec in trial_split_details
        ]
    }

    return output


async def handler(form: IESplitGenerateRequestForm, db: DBSession) -> Dict[str, Any]:
    try:
        output = await generate_split(form, db)

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Successfully processed request for trial id: {form.trial_id}",
            data=output
        )

    except Exception as e:
        traceback.print_exc()
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error processing request: {str(e)}",
            data=None
        )


async def handler_send_split_ws_message(
    form: IESplitGenerateRequestForm, 
    connection_id: str,
    db_m: DBSession
):
    """
    WebSocket handler for split generation.
    
    Uses passed db_m session for explicit control over database transactions.
    The WebSocket route creates and manages the database session lifecycle.
    
    Args:
        form: Validated request form with split generation parameters
        connection_id: WebSocket connection ID for sending status updates
        db_m: Website database session (passed from WebSocket route)
    """
    try:
        # Send initial processing status
        await websocket_manager.send_message(
            connection_id,
            Message(type='status', message='Processing split generation...')
        )
        
        # Execute split generation using passed db_m session
        result = await generate_split(form, db_m)
        
        # Send success response with data
        await websocket_manager.send_message(
            connection_id,
            Message(type='data', message=json.dumps(result))
        )
        
        # Send completion signal
        await websocket_manager.send_message(
            connection_id,
            Message(type='done', message='Split generation completed successfully')
        )
        
    except Exception as e:
        logger.error(f"Error in split generation: {str(e)}", exc_info=True)
        await websocket_manager.send_message(
            connection_id,
            Message(type='error', message=f'Error: {str(e)}')
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    request = IESplitGenerateRequestForm(
        user_id         = 69,
        trial_id        = 8,
        confirm         = True,
        source_criteria = """
        Inclusion Criteria:

        1. Stage 3 or Stage 4 CRC, NSCLC, or STS who have failed, are ineligible, refused, or become intolerant to at least first line (but no more than 4 lines) of systemic therapy
        2. Life expectancy of > 6 months. Only have lesions with the longest diameter of ≤ 5 cm.
        3. Presence of at least one non-bone tumor lesion that is ablation-accessible, with a minimum size of 1.0 cm.
        4. Measurable disease according to RECIST 1.1.
        5. ECOG performance status 0-1.
        6. Bone marrow function: neutrophil count ≥ 1.5 × 109/L, platelet count ≥ 100 × 109/L, hemoglobin ≥ 90 g/L.
        7. Adequate hematological function defined by white blood cell count ≥ 2.5 × 109/L with absolute neutrophil count ≥ 1.5 × 109/L, and hemoglobin ≥ 9 g/dL (transfusions allowed on study).
        8. Adequate hepatic function defined by a total bilirubin level ≤ 1.5 × the upper limit of normal (ULN) range and aspartate transaminase (AST) and alanine aminotransferase (ALT) levels ≤ 2.5 × ULN for all patients, or for patients with documented metastatic disease to the liver and AST and ALT levels ≤ 5 × ULN. Patients with documented Gilbert disease are allowed if total bilirubin is less than 3 × ULN.
        9. Adequate renal function defined by an estimated creatinine clearance ≥ 50 mL/min according to the Cockcroft-Gault formula (or local institutional standard method).
        10. Men and Women with childbearing potential agree to use effective contraception. Women of childbearing potential must have a negative pregnancy test (serum) before inclusion.

        Exclusion Criteria:

        1. Known allergic reaction to shellfish, crabs, crustaceans, or any trial components, used in trial treatment.
        2. Malignant primary brain tumors or evidence of brain metastases or leptomeningeal disease.
        3. Patients who have received chemotherapy, radiotherapy, immunotherapy, or concurrent or recent treatment with any other investigational agents within 21 days prior to treatment.
        4. Patients who have not recovered to common terminology criteria for adverse events (CTCAE) Grade ≤ 1 from all side effects of prior therapies except for residual toxicities.
        5. Patients with a history of malignancy, with the exception of non-melanoma skin cancers and in situ cancers.
        6. Concomitant treatment with systemic corticosteroids (10 mg prednisolone or equivalent) or other immunosuppressive therapy.
        7. Anti-coagulation therapies which cannot be stopped 24 hours prior to trial treatment.
        8. Severe or uncontrolled cardiovascular disease (congestive heart failure New York Heart Association classification III or IV).
        9. Documented HIV positive.
        10. Active Hepatitis C or Hepatitis B Viral infection.
                    
        """
    )
    result = test_handler(handler, request, stage="prd", db="m")
    print(result)
