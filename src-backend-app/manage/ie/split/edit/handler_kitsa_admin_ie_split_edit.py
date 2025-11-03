from typing                         import Any, Dict
from sqlalchemy                     import func


from util_general                   import get_criteria_weight_mapping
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

                operation       = item.get("operation")
                criteria_type   = item.get("criteria_type")
                criteria_id     = item.get("criteria_id")
                criteria_text   = item.get("criteria_text")
                criteria_weight = item.get("criteria_weight")
                
                if operation not in ["update_text", "update_weight", "add", "delete"]:
                    return publish_error_message("Allowed operations are: update_text, update_weight, add, delete")
                
                if operation == "delete":
                    if  criteria_id is None or criteria_type is None:
                        return publish_error_message("Criteria Type and ID are required for delete operation")
                    print("Deleting, Criteria Type: ", criteria_type, " Criteria ID: ", criteria_id)
                    session.query(KitsaIESplit).filter_by(nct_id=nct_id, version_id=version_id, criteria_id = criteria_id, criteria_type = criteria_type).delete()
                    session.query(IEQueryMapping).filter_by(nct_id=nct_id, version_id=version_id, criteria_id = criteria_id, criteria_type = criteria_type).delete()

                if operation == "add":
                    if criteria_text is None or criteria_weight is None:
                        return publish_error_message("Criteria Text and Weight are required for add operation")

                    max_id = session.query(func.max(KitsaIESplit.criteria_id)).filter_by(nct_id=nct_id, version_id=version_id).scalar()
                    if max_id is None:
                        max_id = 0

                    print("Adding, Criteria Text: ", criteria_text, " Criteria Weight: ", criteria_weight, " Criteria ID: ", max_id + 1)
                    ie_split = KitsaIESplit(
                            nct_id          = nct_id,
                            version_id      = version_id,
                            criteria_type   = criteria_type,
                            criteria_id     = max_id + 1,
                            criteria_text   = criteria_text,
                            criteria_weight = get_criteria_weight_mapping(criteria_weight)
                        )
                    session.add(ie_split)

                if operation == "update_text":
                    if criteria_id is None or criteria_type is None or criteria_text is None:
                        return publish_error_message("Criteria Type, ID and Text are required for update_text operation")

                    print("Updating, Criteria Type: ", criteria_type, " Criteria ID: ", criteria_id, " Criteria Text: ", criteria_text)
                    session.query(KitsaIESplit).filter_by(nct_id=nct_id, version_id=version_id, criteria_id = criteria_id, criteria_type = criteria_type).update({'criteria_text': criteria_text})
                    session.query(IEQueryMapping).filter_by(nct_id=nct_id, version_id=version_id, criteria_id = criteria_id, criteria_type = criteria_type).update({'criteria_text': criteria_text})
                    

                if operation == "update_weight":
                    if criteria_id is None or criteria_type is None or criteria_weight is None:
                        return publish_error_message("Criteria Type, ID and Weight are required for update_weight operation")

                    print("Updating, Criteria Type: ", criteria_type, " Criteria ID: ", criteria_id, " Criteria Weight: ", criteria_weight)
                    session.query(KitsaIESplit).filter_by(nct_id=nct_id, version_id=version_id, criteria_id = criteria_id, criteria_type = criteria_type).update({'criteria_weight': get_criteria_weight_mapping(criteria_weight)})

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
            "nct_id": "NCT06444451",
            "version_id": 0,
            "criteria": [
                {
                    "criteria_type": "inclusion",
                    "criteria_id": 2,
                    "operation": "delete"
                },
                {
                    "criteria_type": "inclusion",
                    "criteria_id": 34,
                    "criteria_text": "xxxxxxxxxxxxxxxxxxxxxxxx",
                    "operation": "update_text"
                },
                {
                    "criteria_type": "inclusion",
                    "criteria_id": 1,
                    "criteria_weight": "medium",
                    "operation": "update_weight"
                },
                {
                    "criteria_type": "exclusion",
                    "criteria_text": "There are no exclusion criteria for subjects with known or suspected thyroid abnormalities.",
                    "criteria_weight": "medium",
                    "operation": "add"
                }
            ]
        }
    }
    print(handler(event, ""))
