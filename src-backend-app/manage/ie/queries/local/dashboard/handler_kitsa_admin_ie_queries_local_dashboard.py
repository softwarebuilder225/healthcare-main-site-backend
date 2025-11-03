from typing                             import Any, Dict

from util_postgres                      import process_event_rds, publish_error_message, get_db_session, Event
from sqlalchemy_models.ie               import IEInterimGlobalCode, IEInterimLocalCode


@process_event_rds("nct_id", "version_id")
def handler(event: Dict[str, Any], context: Any, e: Event, pg_conn: Any) -> Dict[str, Any]:
    with get_db_session() as session:
        try:
            org_id      = e.event_body.get("org_id", e.active_org_id)
            nct_id      = e.event_body.get("nct_id")
            version_id  = e.event_body.get("version_id")

            ie_interim_local_code = session.query(IEInterimLocalCode.query_title,
                                                  IEInterimLocalCode.query).filter_by(org_id=org_id,
                                                                                      nct_id=nct_id,
                                                                                      version_id=version_id).first()
            output = {}
            if ie_interim_local_code:
                output = {
                    'query_title' : ie_interim_local_code.query_title,
                    'query'       : ie_interim_local_code.query
                }
            else:
                ie_interim_global_code = session.query(IEInterimGlobalCode.query_title,
                                                       IEInterimGlobalCode.query).filter_by(nct_id=nct_id,
                                                                                            version_id=version_id).first()
                if ie_interim_global_code:
                    output = {
                        'query_title' : ie_interim_global_code.query_title,
                        'query'       : ie_interim_global_code.query
                    }
            return output
        except Exception as e:
            return_msg = publish_error_message(e)
            return return_msg
   

if __name__ == "__main__":
    import os
    os.environ['STAGE'] = 'dev'
    event = {
        "context" : { "sub": "kitsa_backend_operations", },
        "body": {
            "_rds_conn_": "local",
            "org_id" : "kitsa",
            "nct_id" : "NCT06383390",
            "version_id" : 1
        }}
    print(handler(event,""))
