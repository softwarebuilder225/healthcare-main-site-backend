from typing                         import Any, Dict
from sqlalchemy                     import desc, and_, or_
import re

from util_postgres                  import process_event_rds, publish_error_message, get_db_session, Event
from sqlalchemy_models.ie           import KitsaIESplit, IEQueryMapping


@process_event_rds("nct_id", "version_id")
def handler(event: Dict[str, Any], context: Any, e: Event, pg_conn: Any) -> Dict[str, Any]:
    with get_db_session() as session:
        try:
            nct_id           = e.event_body.get("nct_id")
            version_id       = e.event_body.get("version_id")
            criteria_id_list = e.event_body.get("criteria_id_list", {})

            # Base filters
            query_filters = [
                KitsaIESplit.nct_id     == nct_id,
                KitsaIESplit.version_id == version_id,
            ]
            
            # Add criteria ID filters if provided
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


            ie_query = session.query(KitsaIESplit,  
                                     IEQueryMapping
                                    ).outerjoin(IEQueryMapping,
                                                and_(
                                                    KitsaIESplit.nct_id         == IEQueryMapping.nct_id,
                                                    KitsaIESplit.version_id     == IEQueryMapping.version_id,
                                                    KitsaIESplit.criteria_type  == IEQueryMapping.criteria_type,
                                                    KitsaIESplit.criteria_id    == IEQueryMapping.criteria_id
                                                )
                                    ).filter(*query_filters
                                    ).order_by(
                                        KitsaIESplit.criteria_type,
                                        KitsaIESplit.criteria_id
                                    ).all()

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

            return output

        except Exception as e:
            return_msg = publish_error_message(e)
            return return_msg

if __name__ == "__main__":
    import os
    os.environ["STAGE"] = "dev"
    event = {
        "context": {"sub": "kitsa_backend_operations"},
        "body": {
            "_rds_conn_": "local",
            "nct_id": "NCT05966480",
            "version_id": 0,
            "criteria_id_list": {
                "inclusion": [42],
                "exclusion": [8]
            }
        }
    }
    print(handler(event, ""))
