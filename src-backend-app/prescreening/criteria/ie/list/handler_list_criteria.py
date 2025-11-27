import logging
from sqlalchemy                             import func, and_, update, select
from typing                                 import Any, Dict, List, Tuple
from sqlalchemy.dialects.postgresql         import insert
from collections                            import defaultdict
import concurrent.futures
from concurrent.futures                     import ThreadPoolExecutor, as_completed

from common.db.dependencies         import DBSession  
from common.sqlalchemy_models.smart_match        import KitsaIESplit, IEQueryMapping, IESource, SmartMatchDetails, SmartMatch, PreScreeningEligibilitiesWeight, MyPreScreening
from common.utils.util_general                         import get_criteria_weight_mapping, get_criteria_weight_category
from common.models.api_models import StandardResponse, ResponseStatus
from pydantic import BaseModel, Field
from typing import Optional

logger = logging.getLogger(__name__)


class ListCriteria(BaseModel):
    user_id:            int = Field(..., description="User ID making the request")
    org_id:             int = Field(..., description="Organization ID")
    trial_id:           int = Field(...,description=  "Trial ID")

class ListCriteriaResponse(BaseModel):
    inclusion:          List[Dict[str, Any]] = Field(..., description="List of inclusion criteria")
    exclusion:          List[Dict[str, Any]] = Field(..., description="List of exclusion criteria")

    
async def handler(form: ListCriteria, db :DBSession) -> Dict[str, Any]:

    try:
        org_id                  = form.org_id
        trial_id                = form.trial_id

        result = await db.execute(select(
                                        KitsaIESplit, 
                                        PreScreeningEligibilitiesWeight, 
                                        IEQueryMapping
            ).join(IESource,
                IESource.id == KitsaIESplit.ie_source_id
            ).join(IEQueryMapping,
                and_(
                    IEQueryMapping.ie_source_id == IESource.id,
                    IEQueryMapping.criteria_type == KitsaIESplit.criteria_type,
                    IEQueryMapping.criteria_id == KitsaIESplit.criteria_id
                )
            ).join(MyPreScreening,
                MyPreScreening.trial_id_ie_source == IESource.id
            ).outerjoin(PreScreeningEligibilitiesWeight,
                and_(
                    PreScreeningEligibilitiesWeight.trial_id == MyPreScreening.id,
                    PreScreeningEligibilitiesWeight.criteria_type == KitsaIESplit.criteria_type,
                    PreScreeningEligibilitiesWeight.criteria_id == KitsaIESplit.criteria_id,
                    PreScreeningEligibilitiesWeight.org_id == org_id
                )
            ).filter(
                MyPreScreening.id == trial_id,
            ).order_by(KitsaIESplit.criteria_id
            ))

        ie_sentences_query = result.all()
        in_criteria_out = []
        ex_criteria_out = []
        idx = {'inclusion': 0, 'exclusion': 0}
        processed_criteria = {}

        for global_rec, trial_rec, ie_query_rec in ie_sentences_query:
            key = (global_rec.criteria_type, global_rec.criteria_id, global_rec.criteria_text)
            
            if key not in processed_criteria:
                criteria_weight = trial_rec.criteria_weight if trial_rec else None
                
                criteria_weight_category = get_criteria_weight_category(criteria_weight)

                criteria_type = global_rec.criteria_type.strip().lower()
                idx[criteria_type] = idx.get(criteria_type, 0) + 1

                processed_criteria[key] = {
                    'criteria_type': criteria_type,
                    'criteria_display_id': idx[criteria_type],
                    'criteria_id': global_rec.criteria_id,
                    'criteria_text': global_rec.criteria_text,
                    'criteria_weight': criteria_weight,
                    'criteria_weight_category': criteria_weight_category,
                    'query_map': global_rec.query_mapping_relation,
                    'queries': []
                }

            if ie_query_rec:
                processed_criteria[key]['queries'].append({
                    "query_display_id": ie_query_rec.query_id,
                    "query_heading": ie_query_rec.query_heading,
                    "query_text": ie_query_rec.query_text
                })

        for criteria_data in processed_criteria.values():
            if criteria_data['criteria_type'] == 'inclusion':
                in_criteria_out.append(criteria_data)
            elif criteria_data['criteria_type'] == 'exclusion':
                ex_criteria_out.append(criteria_data)
            else:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Unknown criteria type: {criteria_data['criteria_type']}"
                )
            
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Criteria listed successfully",
            data=ListCriteriaResponse(
                inclusion=in_criteria_out,
                exclusion=ex_criteria_out
            ).model_dump()
        )
    except Exception as e:
        logger.error(f"Error listing criteria for trial {form.trial_id} and org {form.org_id}: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error listing criteria: {str(e)}"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = ListCriteria(
        user_id=43,
        org_id=105,
        trial_id=1
    )
    response = test_handler(handler, request, stage="dev")
    print(response)