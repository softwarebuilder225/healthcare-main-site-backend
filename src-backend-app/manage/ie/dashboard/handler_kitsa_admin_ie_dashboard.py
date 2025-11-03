from typing                         import Any, Dict
from sqlalchemy                     import asc, text, func, distinct, case, cast, String
from sqlalchemy.sql                 import select
from sqlalchemy.dialects.postgresql import JSONB, array


from util_postgres                  import process_event_rds, publish_error_message, get_db_session, Event
from sqlalchemy_models.ie           import IESource
from sqlalchemy_models.my_trials    import MyTrials
from sqlalchemy_models.users        import Org
from sqlalchemy_models.kitsa        import KitsaStudies


@process_event_rds("page", "limit")
def handler(event: Dict[str, Any], context: Any, e: Event, pg_conn: Any) -> Dict[str, Any]:
    with get_db_session() as session:
        try:

            page = int(e.event_body.get('page'))
            limit = int(e.event_body.get('limit'))

            # fetch Filters
            nct_id          = e.event_body.get("nct_id")
            version_name    = e.event_body.get("version_name")
            split_yn        = e.event_body.get("split_yn")
            query_mapped_yn = e.event_body.get("query_mapped_yn")
            notes           = e.event_body.get("notes")
            tags            = e.event_body.get("tags", [])

            # Start building the base query with filters
            filtered_source_query = session.query(IESource)

            # Applying filters if provided
            if nct_id:
                filtered_source_query = filtered_source_query.filter(IESource.nct_id == nct_id)

            if version_name:
                filtered_source_query = filtered_source_query.filter(IESource.version_name.ilike(f"%{version_name}%"))
            
            if split_yn is not None:
                filtered_source_query = filtered_source_query.filter(IESource.split_yn == split_yn)

            if query_mapped_yn is not None:
                filtered_source_query = filtered_source_query.filter(IESource.query_mapped_yn == query_mapped_yn)

            # if tags != []:
            #     lower_tags = [tag.lower() for tag in tags]
            #     filtered_source_query = filtered_source_query.filter(text(f"""(SELECT ARRAY(SELECT LOWER(unnest(kitsa_ie_source.tags)))) && ARRAY[{', '.join([repr(tag) for tag in lower_tags])}]"""))

            # if notes:
            #     filtered_source_query = filtered_source_query.filter(IESource.notes.ilike(f'%{notes}%'))

            # Get total count before pagination
            total_count = filtered_source_query.count()
            
            # Create subquery with required columns for later join and pagination
            filtered_sources = filtered_source_query.subquery('filtered_sources')

            # Define the JSON object structure for org info
            org_json = func.json_build_object(
                'org_id', MyTrials.org_id,
                'org_name', func.coalesce(Org.org_name, MyTrials.org_id + ' Name')
            )

            # SQLAlchemy query with JSON aggregation using the filtered subquery
            query = session.query(
                filtered_sources.c.nct_id,
                filtered_sources.c.version_id,
                filtered_sources.c.version_name,
                filtered_sources.c.split_yn,
                filtered_sources.c.query_mapped_yn,
                filtered_sources.c.query_registered_yn,
                filtered_sources.c.interim_yn,
                filtered_sources.c.source,
                KitsaStudies.trial_display_name,  
                KitsaStudies.notes,
                KitsaStudies.tags,
                func.coalesce(
                    func.json_agg(org_json).filter(MyTrials.org_id != None),
                    '[]'
                ).label('org_ids')
            ).select_from(
                filtered_sources
            ).outerjoin(
                KitsaStudies,
                (filtered_sources.c.nct_id == KitsaStudies.nct_id) & 
                (filtered_sources.c.version_id == KitsaStudies.version_id)
            ).outerjoin(
                MyTrials,
                (filtered_sources.c.nct_id == MyTrials.nct_id) & 
                (filtered_sources.c.version_id == MyTrials.active_version_id)
            ).outerjoin(
                Org,
                MyTrials.org_id == Org.org_id
            )

            if notes:
                query = query.filter(KitsaStudies.notes.ilike(f'%{notes}%'))
                
            if tags != []:
                lower_tags = [tag.lower() for tag in tags]
                query = query.filter(text(f"""(SELECT ARRAY(SELECT LOWER(unnest(kitsa_trials.tags)))) && ARRAY[{', '.join([repr(tag) for tag in lower_tags])}]"""))

            query = query.group_by(
                filtered_sources.c.nct_id,
                filtered_sources.c.version_id,
                filtered_sources.c.version_name,
                filtered_sources.c.split_yn,
                filtered_sources.c.query_mapped_yn,
                filtered_sources.c.query_registered_yn,
                filtered_sources.c.interim_yn,
                filtered_sources.c.source,
                KitsaStudies.trial_display_name,
                KitsaStudies.notes,
                KitsaStudies.tags
            )
            
            # Apply ordering and pagination
            query = query.order_by(asc(filtered_sources.c.nct_id)).limit(limit).offset(page * limit)
            
            # Execute query
            results = query.all()
            
            # Convert SQLAlchemy Row objects to dictionaries
            data = []
            for row in results:
                row_dict = {
                    'nct_id'                : row.nct_id,
                    'version_id'            : row.version_id,
                    'version_name'          : row.version_name,
                    'split_yn'              : row.split_yn,
                    'query_mapped_yn'       : row.query_mapped_yn,
                    'query_registered_yn'   : row.query_registered_yn,
                    'interim_yn'            : row.interim_yn,
                    'source'                : row.source,
                    'notes'                 : row.notes,
                    'tags'                  : row.tags,
                    'trial_display_name'    : row.trial_display_name,
                    'org_ids'               : row.org_ids
                }
                
                data.append(row_dict)

            output = {
                'total': total_count,
                'data': data
            }

            return output
            
        except Exception as e:
            return_msg = publish_error_message(e)
            return return_msg


if __name__ == "__main__":
    event = { "context" : { "sub": "kitsa_backend_operations", }, "body": {
            '_rds_conn_': 'local',
            "page": "0", 
            "limit": "10",
            "nct_id": "",
            "version_name" : "",
            "split_yn" : None,
            "query_mapped_yn" : None, 
            "kitsa_trials_yn" : None,
            "notes" : "",
            "tags" : [],
    }}
    print(handler(event, ""))