from typing                                            import Any, Dict, List, Optional
from sqlalchemy                                        import desc, and_, or_, select, func, update
import re, logging
from pydantic                                          import BaseModel, Field
from enum import Enum
from fastapi                                           import HTTPException, status
from common.models.api_models                          import StandardResponse, ResponseStatus
from common.db.dependencies                            import DBSession
from common.sqlalchemy_models.smart_match.ie           import KitsaIESplit, IEQueryMapping
from common.utils.util_user_permissions                import check_kitsa_admin_superadmin



logger = logging.getLogger(__name__)

class CriteriaOperation(str, Enum):
    DELETE                  = "delete"
    ADD                     = "add"
    UPDATE_TEXT             = "update_text"
    UPDATE_QUERY_RELATION   = "update_query_relation"

class CriteriaType(str, Enum):
    INCLUSION               = "inclusion"
    EXCLUSION               = "exclusion"

class CriteriaItem(BaseModel):
    criteria_type           : CriteriaType
    criteria_id             : int
    operation               : CriteriaOperation
    query_id                : Optional[int] = None
    query_heading           : Optional[str] = None
    query_text              : Optional[str] = None
    query_mapping_relation  : Optional[str] = None

class CriteriaQueryMapEditRequest(BaseModel):
    user_id                 : int = Field(..., description='Enter User ID')
    trial_id                : int = Field(..., description='Enter Trial ID')
    version_id              : int = Field(..., description='Enter Version ID')
    criteria                : List[CriteriaItem] = Field(..., min_items=1)

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "trial_id": 1,
                "version_id": 0,
                "criteria": [
                    {
                        "criteria_type": "inclusion",
                        "criteria_id": 2,
                        "query_id": 1,
                        "operation": "delete"
                    },
                    {
                        "criteria_type": "inclusion",
                        "criteria_id": 42,
                        "query_id": 36,
                        "query_heading": "Updated heading",
                        "query_text": "Updated text",
                        "operation": "update_text"
                    },
                    {
                        "criteria_type": "exclusion",
                        "criteria_id": 3,
                        "query_heading": "New exclusion criteria",
                        "query_text": "New exclusion text",
                        "operation": "add"
                    },
                    {
                        "criteria_type": "inclusion",
                        "criteria_id": 42,
                        "query_mapping_relation": "36 OR 38 OR 37",
                        "operation": "update_query_relation"
                    }
                ]
            }
        }
    }


async def handler(request: CriteriaQueryMapEditRequest, db: DBSession) -> Dict[str, Any]:
    try:
        admin_user_id = request.user_id
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(admin_user_id, db)
        if not is_kitsa_admin_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to create layer organisation access. Kitsa admin or superadmin role required."
            )
        
        trial_id    = request.trial_id
        version_id  = request.version_id
        criteria    = request.criteria

        if criteria is None or len(criteria) == 0:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Criteria Not Found",
                data=None
            )
        
        for item in criteria:
            print("Processing Item: ", item, "\n", type(item))

            operation                   = item.operation
            criteria_type               = item.criteria_type
            criteria_id                 = item.criteria_id
            query_mapping_relation      = item.query_mapping_relation
            query_id                    = item.query_id
            query_heading               = item.query_heading
            query_text                  = item.query_text

            if operation not in ["update_text", "add", "delete", "update_query_relation"]:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="Allowed operations are: update_text, add, delete",
                    data=None
                )
            
            if operation == "delete":
                print("Deleting, Criteria Type: ", criteria_type, " Criteria ID: ", criteria_id, " Query ID: ", query_id)
                if  criteria_id is None or criteria_type is None or query_id is None:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message="Criteria Type, Criteria ID and Query ID are required for delete operation",
                        data=None
                    )

                delete_result = await db.execute(select(IEQueryMapping).where(
                    and_(
                        IEQueryMapping.trial_id          == trial_id,
                        IEQueryMapping.version_id        == version_id,
                        IEQueryMapping.criteria_id       == criteria_id,
                        IEQueryMapping.criteria_type     == criteria_type,
                        IEQueryMapping.query_id          == query_id
                    )
                ))
                ie_query_mapping = delete_result.scalars().first()

                if ie_query_mapping:
                    await db.delete(ie_query_mapping)
                else:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Criteria Type: {criteria_type}, Criteria ID: {criteria_id}, Query ID: {query_id} Not Found for Trial ID: {trial_id}, Version ID: {version_id} not found for deletion",
                        data=None
                    )
            if operation == "add":
                
                result = await db.execute(select(func.max(IEQueryMapping.query_id)))
                max_id = result.scalar()
                if max_id is None:
                    max_id = 0
                print("Adding, Criteria Type: ", criteria_type, ",Criteria ID: ", criteria_id, "Query Heading: ", query_heading, " Query Text: ", query_text, " Query ID: ", max_id + 1)

                if criteria_type is None or criteria_id is None or query_heading is None or query_text is None:
                    return StandardResponse(
                            status=ResponseStatus.ERROR,
                            message="Criteria Type, Criteria ID, Query Heading and Query Text are required for add operation",
                            data=None
                        )

                query_criteria_result = await db.execute(select(KitsaIESplit).where(and_(
                    KitsaIESplit.trial_id      == trial_id,
                    KitsaIESplit.version_id    == version_id,
                    KitsaIESplit.criteria_id   == criteria_id,
                    KitsaIESplit.criteria_type == criteria_type,
                )))
                query_criteria_text = query_criteria_result.scalars().first()
                if query_criteria_text is None:
                    return StandardResponse(
                            status=ResponseStatus.ERROR,
                            message=f"Trial ID: {trial_id}, Version ID: {version_id}, Criteria Type: {criteria_type}, Criteria ID: {criteria_id} Not Found in KitsaIESplit",
                            data=None
                        )

                criteria_text = query_criteria_text.criteria_text
                ie_split = IEQueryMapping(
                        trial_id        = trial_id,
                        version_id      = version_id,
                        criteria_type   = criteria_type,
                        criteria_id     = criteria_id,
                        criteria_text   = criteria_text,
                        query_id        = max_id + 1,
                        query_heading   = query_heading,
                        query_text      = query_text
                    )
                db.add(ie_split)

            if operation == "update_text":
                print("Updating Text, Criteria Type: ", criteria_type, " Criteria ID: ", criteria_id, " Query Id: ", query_id, " Query Heading: ", query_heading, " Query Text: ", query_text)

                if criteria_id is None or criteria_type is None or query_id is None or query_heading is None or query_text is None:
                    return StandardResponse(
                                status=ResponseStatus.ERROR,
                                message="Criteria Type, Criteria ID and Query ID, Query Heading and Query Text are required for update_text operation",
                                data=None
                            )                
                
                await db.execute(
                        update(IEQueryMapping)
                        .where(
                            and_(
                                IEQueryMapping.trial_id == trial_id,
                                IEQueryMapping.version_id == version_id,
                                IEQueryMapping.criteria_type == criteria_type,
                                IEQueryMapping.criteria_id == criteria_id,
                                IEQueryMapping.query_id == query_id
                            )
                        )
                        .values(
                            query_heading=query_heading,
                            query_text=query_text
                        )
                    )
                
            if operation == "update_query_relation":
                print("Updating Query Relation, Criteria Type: ", criteria_type, " Criteria ID: ", criteria_id, " Query Mapping Relation: ", query_mapping_relation)

                if criteria_id is None or criteria_type is None or query_mapping_relation is None:
                    return StandardResponse(
                            status=ResponseStatus.ERROR,
                            message="Criteria Type, Criteria ID and Query Mapping Relation are required for update_query_relation operation",
                            data=None
                        )

                find_query_ids_ie_split = re.findall(r'\b\d+\b', query_mapping_relation)    
                query_ids_ie_split      = set(sorted(set(map(int, find_query_ids_ie_split))))

                find_query_ids_query_result = await db.execute(select(IEQueryMapping.query_id,
                                                            IEQueryMapping.query_heading
                                                            ).where(and_(
                                                        IEQueryMapping.trial_id        == trial_id,
                                                        IEQueryMapping.version_id      == version_id,
                                                        IEQueryMapping.criteria_id     == criteria_id,
                                                        IEQueryMapping.criteria_type   == criteria_type
                                                    ))
                )

                find_query_ids_query_map = find_query_ids_query_result.all()
                query_ids_query_map = set()
                query_id_to_heading = {}

                for item in find_query_ids_query_map:
                    query_ids_query_map.add(item.query_id)
                    query_id_to_heading[item.query_id]   = item.query_heading

                # Find Difference
                extra_in_ie_split  = sorted(list(query_ids_ie_split - query_ids_query_map))
                extra_in_query_map = sorted(list(query_ids_query_map - query_ids_ie_split))

                if len(extra_in_ie_split) > 0:
                    return StandardResponse(
                            status=ResponseStatus.ERROR,
                            message=f"Query IDs {extra_in_ie_split} are present in Mapping Relation but missing in Queries List",
                            data=None
                        )

                if len(extra_in_query_map) > 0:
                    return StandardResponse(
                            status=ResponseStatus.ERROR,
                            message=f"Query IDs {extra_in_query_map} are present in Queries List but missing in Mapping Relation",
                            data=None
                        )
                

                # Build a properly spaced version of the relation for better readability
                tokens = re.findall(r'\b\d+\b|AND|OR|NOT|\(|\)', query_mapping_relation, re.IGNORECASE)    
                spaced_relation = " ".join(tokens)
                query_mapping_description = spaced_relation

                for query_id, heading in query_id_to_heading.items():
                        # Replace the ID with its heading, making sure to match only whole-word IDs
                        pattern = r'\b' + str(query_id) + r'\b'
                        query_mapping_description = re.sub(pattern, f'"{heading}"', query_mapping_description)

                await db.execute(
                    update(KitsaIESplit)
                    .where(
                        and_(
                            KitsaIESplit.trial_id == trial_id,
                            KitsaIESplit.version_id == version_id,
                            KitsaIESplit.criteria_type == criteria_type,
                            KitsaIESplit.criteria_id == criteria_id
                        )
                    )
                    .values(
                        query_mapping_relation = query_mapping_relation,
                        query_mapping_description = query_mapping_description
                    )
                )
                

        await db.commit()

        return StandardResponse(
                    status=ResponseStatus.SUCCESS,
                    message="Criteria Updated Successfully",
                    data=None
                )
    except Exception as e:
        return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Error updating criteria: {str(e)}",
                data=None
            )   

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    request = CriteriaQueryMapEditRequest(
            user_id=1,
            trial_id=1,
            version_id=1,
            criteria=[
                {
                    "criteria_type": "exclusion",
                    "criteria_id": 1,
                    "query_id": 158,
                    "operation": "delete"
                },
                {
                    "criteria_type": "inclusion",
                    "criteria_id": 1,
                    "query_id": 1,
                    "query_heading": "This is updated heading",
                    "query_text": "This is updated text",
                    "operation": "update_text"
                },
                {
                    "criteria_type": "exclusion",
                    "criteria_id": 1,
                    "query_heading": "There are no exclusion criteria for subjects with known or suspected thyroid abnormalities.",
                    "query_text": "xxxxxxxxxxxxxxxxxxxxxxxx",
                    "operation": "add"
                },
                {
                    "criteria_type": "exclusion",
                    "criteria_id": 1,
                    "query_mapping_relation": "160 OR 157 OR 71",
                    "operation": "update_query_relation"
                }                
            ]
        )
    result = test_handler(handler, request, stage='dev')
    print(result)
