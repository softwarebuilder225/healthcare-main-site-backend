import os, logging, traceback
from typing                                            import Any, Dict, List
from sqlalchemy                                        import and_, or_, select, func
from sqlalchemy.orm                                    import selectinload
from pydantic                                          import BaseModel, Field
from fastapi                                           import HTTPException, status
from generate_queries                                  import generate_queries
from insert_queries                                    import insert_queries
from common.models.api_models                          import StandardResponse, ResponseStatus
from common.db.dependencies                            import DBSession
from common.sqlalchemy_models.smart_match.pre_screening import MyPreScreening
from common.sqlalchemy_models.smart_match.ie           import IESource, KitsaIESplit, IEQueryMapping
from common.utils.util_user_permissions                import check_kitsa_admin_superadmin
from common.utils.util_general                         import get_ssm_parameter_value
from common.utils.utils_smart_match                    import get_ie_source_id
# Configure logging to both file and console
logger = logging.getLogger(__name__)

class IECQMGenerateRequestForm(BaseModel):
    user_id: int                            = Field(..., description='Enter User ID')
    trial_id: str                           = Field(..., description='Enter Trial ID')
    criteria_id_list: Dict[str, List[int]]  = Field(..., description='Enter inclusion and exclusion criteria id list')
    generate_all: bool                      = Field(False, description='Generate for all criteria or only for criteria in criteria_id_list')
    batch_size: int                         = Field(10, description='Batch size for processing')
    max_workers: int                        = Field(5, description='Maximum number of workers for parallel processing')



async def handler(form: IECQMGenerateRequestForm, db: DBSession) -> Dict[str, Any]:
    try:
        user_id           = form.user_id
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(user_id, db)

        if not is_kitsa_admin_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to create layer organisation access. Kitsa admin or superadmin role required."
            )
        
        trial_id           = form.trial_id
        criteria_id_list   = form.criteria_id_list
        generate_all       = form.generate_all
        stage              = os.getenv("STAGE", "dev")
        ie_id              = await get_ie_source_id(db, trial_id)


        # Get configuration parameters with defaults
        batch_size = form.batch_size
        max_workers = form.max_workers

        # -----------------------------------------------
        # Get Criteria ID to generate the query mappings
        # -----------------------------------------------

        print("NOTE: Getting existing IE criteria for trial_id: ", trial_id)

        # Find all existing ie criteria for the given trial_id and version_id and queries if any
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
            KitsaIESplit.ie_source_id  == ie_id,
        )
        logger.info("Building criteria list for IE Query Mapping generation.")
        
        # if not all criteria have to be generated, then either run only the criteria from Criteria ID list or if no list is provided then run for criteria id without queries
        if generate_all == False:

            # if Criteria ID list is provided, then filter the query based on the criteria id list
            if criteria_id_list and isinstance(criteria_id_list, dict) and len(criteria_id_list) > 0:
                    # Building OR conditions for each criteria type and its ids
                    filters = []
                    for criteria_type, criteria_ids in criteria_id_list.items():
                        print(" Criteria Type: ", criteria_type, " Criteria IDs: ", criteria_ids)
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

        print("NOTE: Total criteria found for generating queries: ", len(results))
        
            
        final_criteria_ids = {}
        for criteria_type, criteria_id, criteria_text  in results:
            if criteria_type not in final_criteria_ids:
                final_criteria_ids[criteria_type] = []
            
            final_criteria_ids[criteria_type].append({"criteria_id": criteria_id,
                                                        "criteria_text": criteria_text
                                                    })

        # -----------------------------------------------
        # Generate Queries and Query Mappings
        # -----------------------------------------------
        if final_criteria_ids:
            API_KEY = get_ssm_parameter_value(f"/kitsa/{stage}/anthropic/api_key")
            print("API_KEY: ", API_KEY)
            queries = generate_queries(
                "ANTHROPIC_API_KEY",
                API_KEY, 
                final_criteria_ids, 
                batch_size=batch_size, 
                max_workers=max_workers
            )
            print("Generated Queries: ", queries)

            if not queries:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Error in response from LLM for trial id: {trial_id}",
                    data=None
                )

            # -----------------------------------------------
            # Deleting existing entries from IEQueryMapping
            # -----------------------------------------------

            print("NOTE: Deleting existing entries from IEQueryMapping for trial_id: ", trial_id)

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
                delete_result = await db.execute(select(IEQueryMapping)
                                                 .where(
                IEQueryMapping.ie_source_id == ie_id,
                or_(*delete_filters)
                ))
                entries_to_delete = delete_result.scalars().all()
                print(" Entries to delete: ", entries_to_delete)
                if entries_to_delete:
                    for entry in entries_to_delete:
                        await db.delete(entry)
                

            # -----------------------------------------------
            # Insert New Queries
            # -----------------------------------------------

            print("NOTE: Inserting new queries for trial_id: ", trial_id)

            response = await insert_queries(db, ie_id, queries)
            if not response:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Error in response from Inserting queries for trial id: {trial_id}",
                    data=None
                )


            # Set IE Source Split Flag
            base_query = select(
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
                                    KitsaIESplit.ie_source_id  == ie_id,
                                )
             
            count_query = select(func.count()).select_from(base_query.subquery())
            count_result = await db.execute(count_query)
            count_no_queries = count_result.scalar_one()
            print("NOTE: Count of criteria without queries: ", count_no_queries)
            if count_no_queries == 0:
                print("NOTE: Setting IE Source Split Flag for trial_id: ", trial_id)

            pre_screening = (await db.execute(
                    select(MyPreScreening)
                    .join(MyPreScreening.ie_source)
                    .where(
                        IESource.trial_id == trial_id
                    )
                    .options(selectinload(MyPreScreening.ie_source))
                )).scalars().first()

            if pre_screening and pre_screening.ie_source:
                pre_screening.ie_source.query_mapped_yn = True
            await db.commit()

        return StandardResponse(
                    status=ResponseStatus.SUCCESS,
                    message=f"Successfully generated queries and query mappings details for trial id: {trial_id}",
                    data=None
                )

    except Exception as e:
        traceback.print_exc()
        return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Error in generating queries and query mappings details for trial id: {trial_id}",
                    data=None
                )
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    request = IECQMGenerateRequestForm(
            user_id=33,
            trial_id="NCT06028230",
            criteria_id_list={
                "inclusion": [9],
                "exclusion": [19]
            },
            generate_all=True,
            batch_size=10,
            max_workers=5
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
