from typing                             import Any, Dict

from util_postgres                      import process_event_rds, publish_error_message, publish_success_message, get_db_session, Event
from sqlalchemy_models.ie               import IEInterimLocalCode


@process_event_rds("nct_id", "version_id", "query_title", "query")
def handler(event: Dict[str, Any], context: Any, e: Event, pg_conn: Any) -> Dict[str, Any]:
    with get_db_session() as session:
        try:
            org_id          = e.event_body.get("org_id", e.active_org_id)
            nct_id          = e.event_body.get("nct_id")
            version_id      = e.event_body.get("version_id")
            query_title     = e.event_body.get("query_title")
            query           = e.event_body.get("query")
            query_display   = e.event_body.get("query_display")

            if query_title is None:
                return publish_error_message("Query Title is required")
            
            if query is None:
                return publish_error_message("Query is required")
            
            session.query(IEInterimLocalCode).filter(IEInterimLocalCode.org_id==org_id,
                                                     IEInterimLocalCode.nct_id==nct_id,
                                                     IEInterimLocalCode.version_id==version_id).delete()

            new_ie_interim_local_code = IEInterimLocalCode(org_id=org_id,
                                                           nct_id=nct_id,
                                                           version_id=version_id,
                                                           query_title=query_title,
                                                           query=query,
                                                           query_display=query_display)
            session.add(new_ie_interim_local_code)
            session.commit()

            return publish_success_message("Query Added Successfully")
        except Exception as e:
            return_msg = publish_error_message(e)
            return return_msg
   

if __name__ == "__main__":
    import os
    os.environ["STAGE"] = "dev"
    sample_query = {
        "conditions": [
            {
                "table": "patschema.my_volunteers",
                "column": "gender",
                "comparator": "=",
                "value": "male"
            },
            {"table": "patschema.my_volunteers_observation_vs",
                "column": "vs_name",
                "comparator": "LIKE",
                "value": "weight"
            },
            {"table": "patschema.my_volunteers_observation_vs",
                "column": "vs_result_value",
                "comparator": ">",
                "value": "200"
            },
            {"table": "patschema.my_volunteers_observation_vs",
                "column": "vs_name",
                "comparator": "LIKE",
                "value": "hba1c"
            },
            {"table": "patschema.my_volunteers_observation_vs",
                "column": "vs_result_value",
                "comparator": ">",
                "value": "6.5"
            },
        ],
        "operators": ["AND", "AND", "OR", "AND"],
        "left_brackets": [1, 3],
        "right_brackets": [2, 4]
    }

    event = {
        "context" : { "sub": "kitsa_backend_operations", },
        "body": {
            "_rds_conn_": "local",
            "org_id" : "kitsa",
            "nct_id" : "NCT06383390",
            "version_id" : 1,
            "query_title" : "Sample Query",
            "query" : sample_query
        }}
    print(handler(event,""))
