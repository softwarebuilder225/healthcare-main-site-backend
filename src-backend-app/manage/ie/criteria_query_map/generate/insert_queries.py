import traceback, re
from sqlalchemy                                      import select
from common.sqlalchemy_models.smart_match.ie         import KitsaIESplit, IEQueryMapping



async def insert_queries(db, trial_id, version_id, input_queries):
    try:    
                
        # Fetch existing records for the given trial_id and version_id to find the next available query_id
        existing_query_result = await db.execute(select(
                                IEQueryMapping.query_id
                                ))
        existing_query_ids = existing_query_result.all()
        
        # -----------------------------------------------
        # Make a list of new QueryIDs to be inserted
        # -----------------------------------------------

        # Extract query_ids into a set for quick lookup
        used_query_ids = {record[0] for record in existing_query_ids}

                # Count total queries to be inserted
        total_queries_to_insert = 0
        for criteria_type in ['inclusion', 'exclusion']:
            for criteria in input_queries.get(criteria_type, []):
                total_queries_to_insert += len(criteria['queries'])

        # Find all available query_ids at once
        available_query_ids = []
        query_id = 1
        while len(available_query_ids) < total_queries_to_insert:
            if query_id not in used_query_ids:
                available_query_ids.append(query_id)
            query_id += 1        

        print(" Total queries to insert: ", total_queries_to_insert)
        print(" Available query_ids: ", available_query_ids)

        # --------------------------------------------------------------
        # Initialize variables and find criteria_text from KitsaIESplit
        # --------------------------------------------------------------        

        # Initialize index to track which available query_id to use next
        available_id_index = 0

        # Dictionary to store old query_id to new query_id mapping
        query_id_mapping = {}
        
        # Dictionary to store criteria_id to criteria_text mapping from KitsaIESplit
        criteria_text_mapping = {}
        
        # Fetch criteria_text from KitsaIESplit
        for criteria_type in ['inclusion', 'exclusion']:
            for criteria in input_queries.get(criteria_type, []):
                criteria_id = criteria['criteria_id']

                ie_split_record = (await db.execute(select(KitsaIESplit).where(
                    KitsaIESplit.trial_id          == trial_id,
                    KitsaIESplit.version_id      == version_id,
                    KitsaIESplit.criteria_type   == criteria_type,
                    KitsaIESplit.criteria_id     == criteria_id
                ))).scalar_one_or_none()
                
                if ie_split_record:
                    criteria_text_mapping[(criteria_type, criteria_id)] = ie_split_record.criteria_text

        # -----------------------------------------------
        # Process Input Query JSON
        # -----------------------------------------------           

        # Process and insert records
        for criteria_type in ['inclusion', 'exclusion']:
            for criteria in input_queries.get(criteria_type, []):
                criteria_id             = criteria['criteria_id']
                queries                 = criteria['queries']
                query_mapping_relation  = criteria['query_mapping_relation']
                
                # Get criteria_text from KitsaIESplit
                criteria_text = criteria_text_mapping.get((criteria_type, criteria_id), "")

               
                # Create a local mapping of old query_id to new query_id for this criteria
                local_query_id_mapping = {}
                
                # Insert each query into IEQueryMapping
                for query in queries:
                    old_query_id = query['query_id']
                    new_query_id = available_query_ids[available_id_index]
                    available_id_index += 1
                    
                    # Update the mapping
                    local_query_id_mapping[old_query_id]                         = new_query_id
                    query_id_mapping[(criteria_type, criteria_id, old_query_id)] = new_query_id
                    
                    # Insert the record
                    query_mapping = IEQueryMapping(
                        trial_id          = trial_id,
                        version_id      = version_id,
                        criteria_type   = criteria_type,
                        criteria_id     = criteria_id,
                        criteria_text   = criteria_text,
                        query_id        = new_query_id,
                        query_heading   = query['query_heading'],
                        query_text      = " ".join(filter(None, [query['query_text'], f"(HINT: {query['hint']})" if query.get('hint') else None]))
                    )
                    
                    db.add(query_mapping)
                
                # Rederive query_mapping_relation using the new query_ids
                new_query_mapping_relation = query_mapping_relation
                for old_id, new_id in local_query_id_mapping.items():
                    # Replace exactly matching old_id with new_id
                    pattern = r'\b' + str(old_id) + r'\b'
                    new_query_mapping_relation = re.sub(pattern, str(new_id), new_query_mapping_relation)
                
                # Create query_mapping_description by substituting query_id with query_heading
                query_mapping_description = new_query_mapping_relation
                for query in queries:
                    new_id = local_query_id_mapping[query['query_id']]
                    # Replace exactly matching new_id with query_heading
                    pattern = r'\b' + str(new_id) + r'\b'
                    query_mapping_description = re.sub(pattern, f'"{query["query_heading"]}"', query_mapping_description)
                
                # Update KitsaIESplit with the new query_mapping_relation and query_mapping_description
                ie_split_record = (await db.execute(select(KitsaIESplit).where(
                    KitsaIESplit.trial_id          == trial_id,
                    KitsaIESplit.version_id      == version_id,
                    KitsaIESplit.criteria_type   == criteria_type,
                    KitsaIESplit.criteria_id     == criteria_id
                ))).scalar_one_or_none()
                
                if ie_split_record:
                    ie_split_record.query_mapping_relation      = new_query_mapping_relation
                    ie_split_record.query_mapping_description   = query_mapping_description
        
        return True
    
    except Exception as ex:
        print(f"Error: {str(ex)}")
        print(traceback.format_exc())
        return False
    