from typing                 import Any, Dict
from sqlalchemy             import func, or_, cast, Boolean, MetaData, any_, String, distinct
from sqlalchemy.inspection  import inspect

from pydantic import BaseModel, Field, EmailStr
from typing import Optional


# Define Pydantic model for Site Info Request
class MapSiteInfoForm(BaseModel):

    kitsa_id: str = Field( default=None, description="Kitsa ID of the Site" )

    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_id": "example_kitsa_id",
            }
        }
    }

async def handler():
    pass

    # from util_postgres              import process_event_rds, publish_error_message, get_db_session, Event
    # from sqlalchemy_models.ctgov    import Studies, Sponsors, Conditions, Facilities, FacilityInvestigators, FacilityContacts, CentralContacts

    # with get_db_session() as session:
    #     try:
    #         facility_name_id = e.event_body.get("facility_name_id")

    #         facilities = session.query(distinct(Facilities.nct_id)
    #                                 ,Facilities.nct_id
    #                                 ,Facilities.facility_id
    #                                 ,Facilities.name
    #                                 ,Facilities.city
    #                                 ,Facilities.state
    #                                 ,Facilities.zip
    #                                 ,Facilities.country
    #                                 ,Facilities.status).filter(Facilities.facility_name_id == facility_name_id).all()
            
    #         output = {}
            
    #         if len(facilities) > 0:
    #             # Facility Info
    #             output['facility_info'] = {
    #                 'name'      : facilities[0].name,
    #                 'city'      : facilities[0].city,
    #                 'state'     : facilities[0].state,
    #                 'zip'       : facilities[0].zip,
    #                 'country'   : facilities[0].country,
    #                 'status'    : facilities[0].status,
    #             }
    #             active_trial = []
    #             for facility in facilities:

    #                 # Trial Info
    #                 studies             = session.query(Studies).filter(Studies.nct_id == facility.nct_id).all()
    #                 conditions          = session.query(Conditions.conditions).filter(Conditions.nct_id == facility.nct_id).all()
    #                 sponsors            = session.query(Sponsors).filter(Sponsors.nct_id == facility.nct_id).all()
    #                 central_contacts    = session.query(CentralContacts).filter(CentralContacts.nct_id == facility.nct_id).all()

    #                 ## trial_info -> conditions
    #                 conditions_res = [condition[0] for condition in conditions]

    #                 ## trial_info -> lead_sponsor
    #                 lead_sponsor = []
    #                 for sponsor in sponsors:
    #                     if getattr(sponsor, 'lead_or_collaborator') == 'lead':
    #                         lead_sponsor.append(getattr(sponsor, 'name'))
    #                 lead_sponsor_res = ', '.join(lead_sponsor)
                    
    #                 ## trial_info -> central_contacts
    #                 central_contacts_columns    = [column.name for column in inspect(CentralContacts).columns]
    #                 central_contacts_res        = [{column: getattr(central_contact, column) for column in central_contacts_columns} for central_contact in central_contacts]

    #                 ## trial_info -> facility_contacts,  trial_info -> facility_investigators
    #                 facility_investigators_columns  = [column.name for column in inspect(FacilityInvestigators).columns]
    #                 facility_contacts_columns       = [column.name for column in inspect(FacilityContacts).columns]
    #                 if len(facilities) == 0:
    #                     facility_investigators_res  = []
    #                     facility_contacts_res       = []
    #                 else:
    #                     facility_investigators      = session.query(FacilityInvestigators).filter(FacilityInvestigators.facility_id == getattr(facility, 'facility_id')).all()
    #                     facility_contacts           = session.query(FacilityContacts).filter(FacilityContacts.facility_id == getattr(facility, 'facility_id')).all()
    #                     facility_investigators_res  = [{column: getattr(facility_investigator, column) for column in facility_investigators_columns} for facility_investigator in facility_investigators]
    #                     facility_contacts_res       = [{column: getattr(facility_contact, column) for column in facility_contacts_columns} for facility_contact in facility_contacts]

    #                 active_trial.append({
    #                     'nct_id'                    : facility.nct_id,
    #                     'overall_status'            : studies[0].overall_status if len(studies) > 0 else '',
    #                     'conditions'                : conditions_res,
    #                     'lead_sponsor'              : lead_sponsor_res,
    #                     'central_contacts'          : central_contacts_res,
    #                     'facility_contacts'         : facility_contacts_res,
    #                     'facility_investigators'    : facility_investigators_res
    #                 })

    #             output['trial_info'] = active_trial

    #         return output
    #     except Exception as e:
    #         return_msg = publish_error_message(e)
    #         return return_msg
   
if __name__ == "__main__":
    event = { "context" : { "sub": "kitsa_backend_operations", }, "body": {
              "_rds_conn_": "local",
              "facility_name_id": "Dana Farber Cancer Institute, Boston, Massachusetts, 02125, United States",
           },
    }
    print(handler(event,""))