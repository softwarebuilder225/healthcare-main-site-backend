from typing                         import Any, Dict
from sqlalchemy                     import desc

from util_general                   import get_criteria_weight_category
from util_postgres                  import process_event_rds, publish_error_message, get_db_session, Event
from sqlalchemy_models.ie           import IESource, KitsaIESplit


@process_event_rds("nct_id", "version_id")
def handler(event: Dict[str, Any], context: Any, e: Event, pg_conn: Any) -> Dict[str, Any]:
    with get_db_session() as session:
        try:
            nct_id      = e.event_body.get("nct_id")
            version_id  = e.event_body.get("version_id")

            ie_source = session.query(IESource).filter_by(nct_id=nct_id, version_id=version_id).first()
            ie_split = session.query(KitsaIESplit).filter_by(nct_id=nct_id, version_id=version_id).order_by(desc(KitsaIESplit.criteria_type), KitsaIESplit.criteria_id).all()

            if ie_source is None:
                return publish_error_message("IE Source Not Found")
               
            output = {
                    "ie_source" : {
                        'gender'            : ie_source.gender,
                        'minimum_age'       : ie_source.minimum_age,
                        'maximum_age'       : ie_source.maximum_age,
                        'criteria'          : ie_source.criteria,
                        'split_yn'          : ie_source.split_yn,
                        'query_mapped_yn'   : ie_source.query_mapped_yn
                        },
                    "ie_split":[{
                                'criteria_id'       : rec.criteria_id,
                                'criteria_type'     : rec.criteria_type,
                                'criteria_text'     : rec.criteria_text,
                                'criteria_weight'   : get_criteria_weight_category(rec.criteria_weight),
                                } for rec in ie_split
                    ]
            }
            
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
            "version_id": 0
        }
    }
    print(handler(event, ""))
