from typing                                            import Any, Dict, List
from sqlalchemy                                        import desc, and_, or_, select
import re, logging
from pydantic                                          import BaseModel, Field
from fastapi                                           import HTTPException, status
from common.models.api_models                          import StandardResponse, ResponseStatus
from common.db.dependencies                            import DBSession
from common.sqlalchemy_models.smart_match.ie           import KitsaIESplit, IEQueryMapping
from common.utils.util_user_permissions                import check_kitsa_admin_superadmin


logger = logging.getLogger(__name__)


class IECQMDetailRequest(BaseModel):
    """Standard Request Model"""
    user_id: int = Field(..., description='Enter User ID')
    trial_id: int = Field(..., description='Enter Trial ID')
    version_id: int = Field(..., description='Enter version id')
    criteria_id_list: Dict[str, List[int]] = Field(..., description='Enter inclusion and exclusion criteria id list')

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "trial_id": 1,
                "version_id": 0,
                "criteria_id_list": {
                    "inclusion": [42],
                    "exclusion": [8]
                }
            }
        }
    }



async def handler(request: IECQMDetailRequest, db: DBSession) -> Dict[str, Any]:

    try:
        admin_user_id = request.user_id
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(admin_user_id, db)
        
        if not is_kitsa_admin_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to create layer organisation access. Kitsa admin or superadmin role required."
            )
        
        trial_id         = request.trial_id
        version_id       = request.version_id
        criteria_id_list = request.criteria_id_list

        # Base filters
        query_filters = [
            KitsaIESplit.trial_id     == trial_id,
            KitsaIESplit.version_id   == version_id,
        ]
        
        # Add criteria ID filters if 
        criteria_type_filters = []
        
        # Create filters for each criteria type
        for criteria_type in ["inclusion", "exclusion"]:
            criteria_ids = criteria_id_list.get(criteria_type, [])
            if criteria_ids:
                criteria_type_filters.append(
                    and_(
                        KitsaIESplit.criteria_type == criteria_type,
                        KitsaIESplit.criteria_id.in_(criteria_ids)
                    )
                )        
        # If we have criteria filters, add them with OR
        if criteria_type_filters:
            query_filters.append(or_(*criteria_type_filters))

        ie_query = await db.execute(select(KitsaIESplit,  
                            IEQueryMapping
                                ).outerjoin(IEQueryMapping,
                                            and_(
                                                KitsaIESplit.trial_id       == IEQueryMapping.trial_id,
                                                KitsaIESplit.version_id     == IEQueryMapping.version_id,
                                                KitsaIESplit.criteria_type  == IEQueryMapping.criteria_type,
                                                KitsaIESplit.criteria_id    == IEQueryMapping.criteria_id
                                            )
                                ).filter(*query_filters
                                ).order_by(
                                    KitsaIESplit.criteria_type,
                                    KitsaIESplit.criteria_id
                                ))
        output = {
            "inclusion": [],
            "exclusion": []
        }
        
        # Group by criteria_type and criteria_id
        criteria_dict = {}
        
        for ie_split, criteria_query_map in ie_query:
            key = (ie_split.criteria_type, ie_split.criteria_id)
            
            if key not in criteria_dict:
                criteria_entry = {
                                    "criteria_id"               : ie_split.criteria_id,
                                    "criteria_text"             : ie_split.criteria_text,
                                    "query_mapping_relation"    : ie_split.query_mapping_relation,
                                    "query_mapping_description" : ie_split.query_mapping_description,
                                    "query_mapped"              : True if criteria_query_map is not None else False,
                                    "queries"                   : []
                                }
                criteria_dict[key] = criteria_entry
            
            if criteria_query_map is not None:
                query_item = {
                                "query_id"      : criteria_query_map.query_id,
                                "query_heading" : criteria_query_map.query_heading,
                                "query_text"    : criteria_query_map.query_text
                            }
                criteria_dict[key]["queries"].append(query_item)
        

        # Validate query_mapping_relation and add flag if needed
        for key, criteria_entry in criteria_dict.items():
            query_id_set                    = set([query.get("query_id") for query in criteria_entry.get("queries")])
            query_mapping_relation          = criteria_entry.get("query_mapping_relation") or " "
            query_mapping_relation_set      = set([int(id_) for id_ in re.findall(r'\b\d+\b', query_mapping_relation)])
            criteria_entry["query_mapped"]  = query_mapping_relation_set == query_id_set and query_mapping_relation_set != set()

        # Organize outputs by criteria_type (inclusion/exclusion)
        for (criteria_type, _), criteria_entry in criteria_dict.items():
            output[criteria_type].append(criteria_entry)

        return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="CQM Citeria retrieved successfully",
                data = output
            )

    except Exception as e:
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving cqm criteria: {e}",
            data=None
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = IECQMDetailRequest(
            user_id=33,
            trial_id=1,
            version_id=1,
            criteria_id_list={
                "inclusion": [1],
                "exclusion": [1]
            }
        )

    result = test_handler(handler, request, stage='dev')
    print(result)
