import os
import json
import logging
import traceback

from typing     import Any, Dict, List, Optional
from sqlalchemy import and_, delete, or_, select
from pydantic   import BaseModel, Field

from common.models.api_models                          import StandardResponse, ResponseStatus
from common.db.dependencies                            import DBSession
from common.sqlalchemy_models.my_trials.prescreening.ie           import IESource, KitsaIESplit, IEQueryMapping, QueryRegistry, IEQueryRegistryEmbeddings
from common.utils.util_user_permissions                import check_kitsa_admin_superadmin

from kitsa_admin.ie.criteria_query_map.generate.insert_queries   import insert_queries
from kitsa_admin.ie.criteria_query_map.generate.generate_queries import generate_queries
from kitsa_admin.ie.criteria_query_map.detail.handler_kitsa_admin_ie_cqm_detail import get_criteria_query_map_details
from common.utils.utils_websocket                        import websocket_manager, Message


logger = logging.getLogger(__name__)


class IECQMGenerateRequestForm(BaseModel):
    user_id:            Optional[int]           = Field(None, description='Enter User ID')
    trial_id:           Optional[int]           = Field(None, description='PK')
    generate_all:       Optional[bool]          = Field(False, description='Generate for all criteria or only for criteria in criteria_id_list')
    batch_size:         Optional[int]           = Field(10, description='Batch size for processing')
    max_workers:        Optional[int]           = Field(5, description='Maximum number of workers for parallel processing')

    criteria_id_list:   Optional[Dict[str, List[int]]]  = Field({}, description='Enter inclusion and exclusion criteria id list')


async def generate_query_map(form: IECQMGenerateRequestForm, db: DBSession) -> Dict[str, Any]:
    user_id           = form.user_id
    is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(user_id, db)

    if not is_kitsa_admin_superadmin:
        raise Exception("You don't have permission to create layer organisation access. Kitsa admin or superadmin role required.")
    
    trial_id           = form.trial_id
    criteria_id_list   = form.criteria_id_list
    generate_all       = form.generate_all
    stage              = os.getenv("STAGE", "dev")
    
    result = await db.execute(select(IESource).where(
        IESource.id == trial_id,
    ))
    ie_source = result.scalar_one_or_none()

    if ie_source is None:
        raise Exception(f"IESource not found for trial {trial_id}")

    # Get configuration parameters with defaults
    batch_size = form.batch_size
    max_workers = form.max_workers

    # -----------------------------------------------
    # Get Criteria ID to generate the query mappings
    # -----------------------------------------------

    logger.info(f"NOTE: Getting existing IE criteria for trial_id: {trial_id}")

    # Find all existing ie criteria for the given trial_id and queries if any
    query = select(
        KitsaIESplit.criteria_type,
        KitsaIESplit.criteria_id,
        KitsaIESplit.criteria_text
    ).distinct(
    ).outerjoin(
        IEQueryMapping,
        and_(
            KitsaIESplit.ie_source_id   == IEQueryMapping.ie_source_id,
            KitsaIESplit.criteria_type  == IEQueryMapping.criteria_type,
            KitsaIESplit.criteria_id    == IEQueryMapping.criteria_id
        )
    ).where(
        KitsaIESplit.ie_source_id  == trial_id,
    )
    logger.info("Building criteria list for IE Query Mapping generation.")
    
    # if not all criteria have to be generated, then either run only the criteria from Criteria ID list or if no list is provided then run for criteria id without queries
    if generate_all == False:

        # if Criteria ID list is provided, then filter the query based on the criteria id list
        if criteria_id_list and isinstance(criteria_id_list, dict) and len(criteria_id_list) > 0:
            # Building OR conditions for each criteria type and its ids
            filters = []
            for criteria_type, criteria_ids in criteria_id_list.items():
                if criteria_ids: 
                    filters.append(
                        and_(
                            KitsaIESplit.criteria_type == criteria_type,
                            KitsaIESplit.criteria_id.in_(criteria_ids)
                        )
                    )
            
            # Add the combined filter if we have any
            if filters:
                query = query.where(or_(*filters))

        else:
            query = query.where(IEQueryMapping.criteria_id == None)


    # Order the results
    query = query.order_by(
        KitsaIESplit.criteria_type,
        KitsaIESplit.criteria_id
    )
    logger.info("Executing query to fetch criteria for IE Query Mapping generation.")
    query_result = await db.execute(query)
    results = query_result.all()

    logger.info(f"NOTE: Total criteria found for generating queries: {len(results)}")

    final_criteria_ids = {}
    for criteria_type, criteria_id, criteria_text  in results:
        if criteria_type not in final_criteria_ids:
            final_criteria_ids[criteria_type] = []
        
        final_criteria_ids[criteria_type].append({
            "criteria_id": criteria_id,
            "criteria_text": criteria_text
        })

    # -----------------------------------------------
    # Generate Queries and Query Mappings
    # -----------------------------------------------
    if final_criteria_ids:
        queries = generate_queries(
            final_criteria_ids, 
            batch_size=batch_size, 
            max_workers=max_workers
        )
        logger.info("Queries generated!")

        if not queries:
            raise Exception(f"Error in response from LLM for trial id: {trial_id}")

        # -----------------------------------------------
        # Deleting existing entries from IEQueryMapping
        # -----------------------------------------------

        logger.info(f"NOTE: Deleting existing entries from IEQueryMapping for trial_id: {trial_id}")

        delete_filters = []
        for criteria_type, criteria_list in final_criteria_ids.items():
            if criteria_list:
                criteria_ids = [item["criteria_id"] for item in criteria_list]
                delete_filters.append(
                    and_(
                        IEQueryMapping.criteria_type == criteria_type,
                        IEQueryMapping.criteria_id.in_(criteria_ids)
                    )
                )

        if delete_filters:
            delete_result = await db.execute(
                select(IEQueryMapping).where(
                    IEQueryMapping.ie_source_id == trial_id,
                    or_(*delete_filters)
                ))

            entries_to_delete = delete_result.scalars().all()

            if entries_to_delete:
                logger.info(f"Deleting {len(entries_to_delete)} entries.." )

                affected_query_ids = list({entry.query_id for entry in entries_to_delete})
                logger.info(f"Deleting QueryRegistry and IEQueryRegistryEmbeddings for query_ids: {affected_query_ids}")

                await db.execute(delete(IEQueryRegistryEmbeddings).where(IEQueryRegistryEmbeddings.query_id.in_(affected_query_ids)))
                await db.execute(delete(QueryRegistry).where(QueryRegistry.query_id.in_(affected_query_ids)))

                for entry in entries_to_delete:
                    await db.delete(entry)

        # -----------------------------------------------
        # Insert New Queries
        # -----------------------------------------------

        logger.info(f"NOTE: Inserting new queries for trial_id: {trial_id}")

        success = await insert_queries(db, trial_id, queries)
        if not success:
            raise Exception(f"Error in response from Inserting queries for trial id: {trial_id}")

        ie_source.query_mapped_yn = True
        await db.commit()

        return await get_criteria_query_map_details(db, ie_source, criteria_id_list or {})


async def handler(form: IECQMGenerateRequestForm, db: DBSession) -> Dict[str, Any]:
    try:
        result = await generate_query_map(form, db)

        return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=f"Successfully generated queries and query mappings details for trial id: {form.trial_id}",
                data=result
            )

    except Exception as e:
        traceback.print_exc()
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error in generating queries and query mappings details for trial id: {form.trial_id}",
            data=None
        )


async def handler_send_map_ws_message(
    form: IECQMGenerateRequestForm, 
    connection_id: str,
    db_m: DBSession
):
    """
    WebSocket handler for query map generation.
    
    Uses passed db_m session for explicit control over database transactions.
    The WebSocket route creates and manages the database session lifecycle.
    
    Args:
        form: Validated request form with query map generation parameters
        connection_id: WebSocket connection ID for sending status updates
        db_m: Website database session (passed from WebSocket route)
    """
    try:
        # Send initial processing status
        await websocket_manager.send_message(
            connection_id,
            Message(type='status', message='Processing query mapping...')
        )
        
        # Execute query mapping using passed db_m session
        result = await generate_query_map(form, db_m)
        
        # Send success response with data
        await websocket_manager.send_message(
            connection_id,
            Message(type='data', message=json.dumps(result))
        )
        
        # Send completion signal
        await websocket_manager.send_message(
            connection_id,
            Message(type='done', message='Query mapping completed successfully')
        )
        
    except Exception as e:
        logger.error(f"Error in query mapping: {str(e)}", exc_info=True)
        await websocket_manager.send_message(
            connection_id,
            Message(type='error', message=f'Error: {str(e)}')
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    request = IECQMGenerateRequestForm(
            user_id=69,
            trial_id=8,
            criteria_id_list={
                "inclusion": [9],
                "exclusion": [19]
            },
            generate_all=True,
            batch_size=10,
            max_workers=5
    )

    result = test_handler(handler, request, stage='prd', db='m')
    print(result)
