import re
import json
from typing import Dict, Optional

from common.utils.utils_litellm     import LiteLLMClient
from common.utils.config_settings   import get_settings

from kitsa_admin.ie.split.generate.prompt_split_source_criteria            import get_prompt


def extract_json_string(response_text):
    cleaned_text = re.sub(r'<analysis_workbench>.*?</analysis_workbench>', '', response_text, flags=re.DOTALL)
    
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


def split_source_criteria(criteria_text: str) -> Optional[Dict]:
    try:

        prompt              = get_prompt(criteria_text)
        settings            = get_settings()
        llm                 = LiteLLMClient(model_name=settings.DEFAULT_LLM_MODEL, temperature=0, max_tokens=8000)
        claude_response     = llm.generate_response(prompt)
        json_string, error  = extract_json_string(claude_response)

        if error:
            split_criteria_details = None
        else:
            split_criteria_details = json.loads(json_string)

        return split_criteria_details

    except Exception as e:
        print(f"Unexpected error: {e}")
        return None