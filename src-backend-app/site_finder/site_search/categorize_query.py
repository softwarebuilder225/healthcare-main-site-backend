import boto3
import json
from botocore.exceptions import ClientError
from typing import Dict, Optional

MODEL_ID = "anthropic.claude-3-sonnet-20240229-v1:0"


def get_prompt(query: str) -> str:
    return f"""Analyze the following query and categorize the terms based on their meaning and context. Match each term to the most relevant column, based on the following options:

Columns:
- **nct_id**: Unique trial identifier.
- **sponsors**: Organizations, Pharmaceutical companies, Research or academic institutions, universities or groups sponsoring the trial.
- **conditions**: Health conditions or diseases targeted in the trial.
- **facilities**: Specific hospitals, medical centers, or research institutions where the trial is conducted. Do not include general geographical locations here.
- **interventions**: Treatments, medications, or procedures tested in the trial.
- **use_local_coordinates**: Set to true if query indicates searching near user's location (e.g., "near me", "nearby", "close to me", "around me", "in my area", "closer to my location")
- **location**: If query includes a geographical location, include the complete location text
- **location_type**: Specify the type of location as one of: "zip", "city", "state", "country", or "address"
- **distance**: If query specifies a distance (e.g., "within 10 miles", "20 miles radius"), specify the distance in miles as a number.
- **gender**: Gender eligibility for the trial (e.g., MALE, FEMALE, ALL).
- **age groups** (respond with true/false only and do not include **age groups** as a key in the response json :
  - **adult**: Set to true if the query indicates adult participants 
  - **child**: Set to true if the query indicates child participants
  - **older_adult**: Set to true if the query indicates elderly/older adult participants

Query: '{query}'

For geographical searches, identify the type of location (zip, city, state, country, or address) in the location_type field.

Provide only the response as a dictionary in JSON format, with each column as a key and the corresponding term(s) as values. For age group fields, use only true/false values. Do not include values for any column if not mentioned in the query. Do not include any extra text or explanations, just the JSON."""


def invoke_model(client: boto3.client, prompt: str) -> Optional[Dict]:
    conversation = [
        {
            "role": "user",
            "content": [{"text": prompt}],
        }
    ]
    
    inference_config = {
        "maxTokens": 2000,
        "temperature": 0
    }
    
    try:
        response = client.converse(
            modelId=MODEL_ID,
            messages=conversation,
            inferenceConfig=inference_config,
            additionalModelRequestFields={"top_k": 250}
        )
        
        response_text = response["output"]["message"]["content"][0]["text"]
        return json.loads(response_text.strip())
    
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON response: {e}")
        return None
    except Exception as e:
        print(f"Error during model invocation: {e}")
        return None

def categorize_query(query: str, env_region: str = 'us-east-1') -> Optional[Dict]:

    try:
        client = boto3.client(service_name='bedrock-runtime', region_name=env_region)
        prompt = get_prompt(query)
        return invoke_model(client, prompt)
    
    except ClientError as e:
        print(f"AWS Client Error: {e}")
        return None
    except Exception as e:
        print(f"Unexpected error: {e}")
        return None