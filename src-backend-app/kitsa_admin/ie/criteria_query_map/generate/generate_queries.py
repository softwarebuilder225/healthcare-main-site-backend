import re
import json
import concurrent.futures
from typing                                  import Dict, Optional

from common.utils.utils_litellm              import LiteLLMClient

from kitsa_admin.ie.criteria_query_map.generate.prompt_generate_queries import get_prompt


MODEL_NAME    = "bedrock/us.anthropic.claude-sonnet-4-5-20250929-v1:0"

def extract_json_string(response_text):
    cleaned_text = re.sub(r'<analysis_workbench>.*?</analysis_workbench>', '', response_text, flags=re.DOTALL)
    cleaned_text = re.sub(r'<criteria_breakdown>.*?</criteria_breakdown>', '', response_text, flags=re.DOTALL)

    json_match = re.search(r'(\{.*\})', cleaned_text, re.DOTALL)
    
    if json_match:
        json_string = json_match.group(1)

        try:
            json.loads(json_string)
            return json_string, None
        except json.JSONDecodeError as e:
            return None, f"Error: Extracted text is not valid JSON: {str(e)}"
    else:
        return None, "Error: No JSON found in the response"


def create_batch(criteria_dict, batch_size=10):
    """Split the criteria into batches of specified size."""
    try:
        batches = []
        
        # Create a copy of the criteria to work with
        criteria_types = ['inclusion', 'exclusion']
        
        # Count total criteria
        total_criteria = 0
        for ctype in criteria_types:
            if ctype in criteria_dict:
                total_criteria += len(criteria_dict[ctype])
        
        # If total criteria is less than batch size, return the whole thing as one batch
        if total_criteria <= batch_size:
            return [criteria_dict]
        
        # Otherwise, split into batches
        current_batch = {'inclusion': [], 'exclusion': []}
        current_count = 0
        
        # Process each criteria type
        for ctype in criteria_types:
            if ctype not in criteria_dict:
                continue
                
            for criteria in criteria_dict[ctype]:
                # If adding this criteria would exceed batch size, finalize the current batch
                if current_count >= batch_size:
                    # Add the current batch to our list of batches if it has any criteria
                    if current_count > 0:
                        batches.append(current_batch)
                    
                    # Start a new batch
                    current_batch = {'inclusion': [], 'exclusion': []}
                    current_count = 0
                
                # Add criteria to the current batch
                if ctype not in current_batch:
                    current_batch[ctype] = []
                
                current_batch[ctype].append(criteria)
                current_count += 1
        
        # Add the last batch if it has any criteria
        if current_count > 0:
            batches.append(current_batch)
        
        return batches
    except Exception as err:
        print(f"Unexpected error in creating batch: {err}")
        return None

def process_batch(variable_name, api_key, batch, batch_num):
    """Process a single batch of criteria."""
    try:
        print(f"NOTE: Processing batch {batch_num} with {sum(len(batch.get(t, [])) for t in ['inclusion', 'exclusion'])} criteria")

        llm = LiteLLMClient(variable_name, MODEL_NAME, api_key, temperature=0, max_tokens=8192)

        prompt = get_prompt(json.dumps(batch))
        claude_response = llm.generate_response(prompt)
        
        json_string, error = extract_json_string(claude_response)
        
        if error:
            print(f"Error in batch {batch_num}: {error}")
            return None
        else:
            batch_results = json.loads(json_string)
            print(f"NOTE: Successfully processed batch {batch_num}")
            return batch_results

    except Exception as e:
        print(f"Unexpected error in processing batch {batch_num}: {e}")
        return None

def merge_results(batch_results):
    """Merge results from multiple batches."""
    try:
        merged = {'inclusion': [], 'exclusion': []}
        
        for result in batch_results:
            if not result:
                continue
                
            for criteria_type in ['inclusion', 'exclusion']:
                if criteria_type in result:
                    merged[criteria_type].extend(result[criteria_type])
        
        return merged
    except Exception as e:
        print(f"Error in merging processed batch results: {e}")
        return None


def generate_queries(variable_name: str,
                    api_key: str,
                    final_criteria_ids: dict,
                    batch_size=10,
                    max_workers=5) -> Optional[Dict]:
    """
    Process criteria in batches with multithreading to avoid token limits.
    
    Args:
        anthropic_api_key: API key for Claude
        final_criteria_ids: Dictionary of criteria to process
        batch_size: Number of criteria to include in each batch
        max_workers: Maximum number of threads to use
        
    Returns:
        Merged results from all batches or None if processing failed
    """
    try:
        print("NOTE: Preparing to generate queries with batching")
        
        # Create batches of criteria
        batches = create_batch(final_criteria_ids, batch_size)
        print(f"NOTE: Split into {len(batches)} batches")

        if not batches:
            return None

        batch_results = []

        # Process batches in parallel using a thread pool
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all batch processing tasks
            future_to_batch = {
                executor.submit(process_batch, variable_name, api_key, batch, i): i
                for i, batch in enumerate(batches)
            }
            
            # Collect results as they complete
            for future in concurrent.futures.as_completed(future_to_batch):
                batch_num = future_to_batch[future]
                try:
                    result = future.result()
                    if result:
                        batch_results.append(result)
                    else:
                        print(f"WARNING: Batch {batch_num} returned no results")
                except Exception as e:
                    print(f"ERROR: Batch {batch_num} generated an exception: {e}")


        # Check if we have any successful results
        if not batch_results:
            print("ERROR: All batches failed to process")
            return None

        # Merge results from all batches
        merged_results = merge_results(batch_results)
        
        # Verify we have all criteria in the merged results
        total_original_criteria = 0
        for ctype in ['inclusion', 'exclusion']:
            if ctype in final_criteria_ids:
                total_original_criteria += len(final_criteria_ids[ctype])
                
        total_processed_criteria = 0
        for ctype in ['inclusion', 'exclusion']:
            if ctype in merged_results:
                total_processed_criteria += len(merged_results[ctype])
        
        if total_processed_criteria < total_original_criteria:
            print(f"WARNING: Not all criteria were processed. Original: {total_original_criteria}, Processed: {total_processed_criteria}")
        
        return merged_results

    except Exception as e:
        print(f"Unexpected error: {e}")
        return None