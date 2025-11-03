from typing                         import Any, Dict
from sqlalchemy                     import func
import re

from util_postgres                  import process_event_rds, publish_error_message, publish_success_message, get_db_session, Event
from sqlalchemy_models.ie           import KitsaIESplit, IEQueryMapping


@process_event_rds("nct_id", "version_id", "criteria")
def handler(event: Dict[str, Any], context: Any, e: Event, pg_conn: Any) -> Dict[str, Any]:
    with get_db_session() as session:
        try:
            nct_id      = e.event_body.get("nct_id")
            version_id  = e.event_body.get("version_id")
            criteria    = e.event_body.get("criteria",[])

            if criteria is None or len(criteria) == 0:
                return publish_error_message("Criteria Not Found")
            
            for item in criteria:

                operation                   = item.get("operation")
                criteria_type               = item.get("criteria_type")
                criteria_id                 = item.get("criteria_id")
                query_mapping_relation      = item.get("query_mapping_relation")
                query_id                    = item.get("query_id")
                query_heading               = item.get("query_heading")
                query_text                  = item.get("query_text")
                
                if operation not in ["update_text", "add", "delete", "update_query_relation"]:
                    return publish_error_message("Allowed operations are: update_text, add, delete")
                
                if operation == "delete":
                    print("Deleting, Criteria Type: ", criteria_type, " Criteria ID: ", criteria_id, " Query ID: ", query_id)
                    if  criteria_id is None or criteria_type is None or query_id is None:
                        return publish_error_message("Criteria Type, Criteria ID and Query ID are required for delete operation")

                    session.query(IEQueryMapping).filter_by(nct_id          = nct_id, 
                                                            version_id      = version_id, 
                                                            criteria_id     = criteria_id, 
                                                            criteria_type   = criteria_type, 
                                                            query_id        = query_id
                                                        ).delete()

                if operation == "add":
                    
                    max_id = session.query(func.max(IEQueryMapping.query_id)).scalar()
                    if max_id is None:
                        max_id = 0
                    print("Adding, Criteria Type: ", criteria_type, ",Criteria ID: ", criteria_id, "Query Heading: ", query_heading, " Query Text: ", query_text, " Query ID: ", max_id + 1)

                    if criteria_type is None or criteria_id is None or query_heading is None or query_text is None:
                        return publish_error_message("Criteria Type, Criteria ID, Query Heading and Query Text are required for add operation")
                    
                    query_criteria_text = session.query(KitsaIESplit).filter_by(nct_id          = nct_id,
                                                                                  version_id      = version_id,
                                                                                  criteria_id     = criteria_id,
                                                                                  criteria_type   = criteria_type,
                                                                                ).first()
                    
                    if query_criteria_text is None:
                        return publish_error_message(f"NCT ID: {nct_id}, Version ID: {version_id}, Criteria Type: {criteria_type}, Criteria ID: {criteria_id} Not Found in KitsaIESplit")

                    criteria_text = query_criteria_text.criteria_text

                    ie_split = IEQueryMapping(
                            nct_id          = nct_id,
                            version_id      = version_id,
                            criteria_type   = criteria_type,
                            criteria_id     = criteria_id,
                            criteria_text   = criteria_text,
                            query_id        = max_id + 1,
                            query_heading   = query_heading,
                            query_text      = query_text
                        )
                    session.add(ie_split)

                if operation == "update_text":
                    print("Updating Text, Criteria Type: ", criteria_type, " Criteria ID: ", criteria_id, " Query Id: ", query_id, " Query Heading: ", query_heading, " Query Text: ", query_text)

                    if criteria_id is None or criteria_type is None or query_id is None or query_heading is None or query_text is None:
                        return publish_error_message("Criteria Type, Criteria ID and Query ID, Query Heading and Query Text are required for update_text operation")

                    session.query(IEQueryMapping).filter_by(nct_id          = nct_id, 
                                                            version_id      = version_id, 
                                                            criteria_type   = criteria_type,
                                                            criteria_id     = criteria_id, 
                                                            query_id        = query_id, 
                                                        ).update({'query_heading'   : query_heading, 
                                                                  'query_text'      : query_text}
                                                                )
                    
                if operation == "update_query_relation":
                    print("Updating Query Relation, Criteria Type: ", criteria_type, " Criteria ID: ", criteria_id, " Query Mapping Relation: ", query_mapping_relation)

                    if criteria_id is None or criteria_type is None or query_mapping_relation is None:
                        return publish_error_message("Criteria Type, Criteria ID and Query Mapping Relation are required for update_query_relation operation")

                    find_query_ids_ie_split = re.findall(r'\b\d+\b', query_mapping_relation)    
                    query_ids_ie_split      = set(sorted(set(map(int, find_query_ids_ie_split))))

                    find_query_ids_query_map = session.query(IEQueryMapping.query_id,
                                                             IEQueryMapping.query_heading
                                                             ).filter_by(
                                                            nct_id          = nct_id,
                                                            version_id      = version_id,
                                                            criteria_id     = criteria_id,
                                                            criteria_type   = criteria_type
                                                        ).all()

                    query_ids_query_map = set()
                    query_id_to_heading = {}

                    for item in find_query_ids_query_map:
                        query_ids_query_map.add(item.query_id)
                        query_id_to_heading[item.query_id]   = item.query_heading

                    # Find Difference
                    extra_in_ie_split  = sorted(list(query_ids_ie_split - query_ids_query_map))
                    extra_in_query_map = sorted(list(query_ids_query_map - query_ids_ie_split))

                    if len(extra_in_ie_split) > 0:
                        return publish_error_message(f"Query IDs {extra_in_ie_split} are present in Mapping Relation but missing in Queries List")

                    if len(extra_in_query_map) > 0:
                        return publish_error_message(f"Query IDs {extra_in_query_map} are present in Queries List but missing in Mapping Relation")

                    # Build a properly spaced version of the relation for better readability
                    tokens = re.findall(r'\b\d+\b|AND|OR|NOT|\(|\)', query_mapping_relation, re.IGNORECASE)    
                    spaced_relation = " ".join(tokens)
                    query_mapping_description = spaced_relation

                    for query_id, heading in query_id_to_heading.items():
                            # Replace the ID with its heading, making sure to match only whole-word IDs
                            pattern = r'\b' + str(query_id) + r'\b'
                            query_mapping_description = re.sub(pattern, f'"{heading}"', query_mapping_description)

                    session.query(KitsaIESplit).filter_by(nct_id          = nct_id, 
                                                          version_id      = version_id, 
                                                          criteria_type   = criteria_type,
                                                          criteria_id     = criteria_id, 
                                                        ).update({'query_mapping_relation'    : query_mapping_relation, 
                                                                  'query_mapping_description' : query_mapping_description}
                                                                )
                    

            session.commit()

            return_msg = publish_success_message("Criteria Updated Successfully")
            return return_msg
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
                    "query_heading": "xxxxxxxxxxxxxxxxxxxxxxxx",
                    "query_text": "xxxxxxxxxxxxxxxxxxxxxxxx",
                    "operation": "update_text"
                },
                {
                    "criteria_type": "exclusion",
                    "criteria_id": 3,
                    "query_heading": "There are no exclusion criteria for subjects with known or suspected thyroid abnormalities.",
                    "query_text": "xxxxxxxxxxxxxxxxxxxxxxxx",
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
    print(handler(event, ""))
