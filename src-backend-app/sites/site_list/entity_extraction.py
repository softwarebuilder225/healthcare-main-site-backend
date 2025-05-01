import json
import logging
from typing import Dict, List, Any, Optional
import os

import litellm
from litellm import completion

from sites.site_list.prompt_map_nlq import get_system_prompt, get_user_prompt


# Configure logging
logger = logging.getLogger(__name__)

class LLMEntityExtractor:
    """Helper class for extracting entities from natural language queries using various LLMs."""
    
    def __init__(self, model_name: Optional[str] = None):

        # Get model from param or environment, with a fallback default
        self.model_name = model_name or os.environ.get("WEBSITE_MAP_NLQ_LLM_MODEL", "groq/llama3-70b-8192")
        logger.info(f"Initialized LLMEntityExtractor with model: {self.model_name}")
    
    async def extract_entities(self, nlq_text: str) -> Dict[str, List[str]]:

        logger.info(f"Extracting entities from NLQ using model {self.model_name}: {nlq_text}")
        
        try:

            system_prompt = get_system_prompt()
            user_message = get_user_prompt(nlq_text)
            
            response = await litellm.acompletion(  
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message}
                ],
                temperature=0, 
                max_tokens=2000
            )
            
            # Extract the content from the response
            content = response.choices[0].message.content
            
            # Parse the JSON response
            try:
                extracted = json.loads(content)
                print("********** Extracted Entities  **********")
                print(extracted)
                print("**********  **********")
                
                # Ensure we have the expected keys with lists
                result = {
                    "conditions": extracted.get("conditions", []),
                    "sponsors": extracted.get("sponsors", []),
                    # Add location entities
                    "city": extracted.get("city", None),
                    "state": extracted.get("state", None),
                    "zip": extracted.get("zip", None),
                    "country": extracted.get("country", None)
                }
                
                logger.info(f"Successfully extracted entities: {result}")
                return result
                
            except json.JSONDecodeError:
                logger.warning(f"Failed to parse LLM response as JSON: {content}")
                # If JSON parsing fails, try to extract entities using fallback method
                return self._fallback_extraction(content)
                
        except Exception as e:
            logger.error(f"Error extracting entities from NLQ with {self.model_name}: {str(e)}", exc_info=True)
            # Return empty results on error
            return {"conditions": [], "sponsors": []}
    
    def _fallback_extraction(self, content: str) -> Dict[str, List[str]]:
        """Fallback extraction method if JSON parsing fails."""
        result = {
            "conditions": [], 
            "sponsors": [],
            "city": None,
            "state": None,
            "zip": None,
            "country": None
        }
        
        # Look for conditions section
        if "conditions" in content.lower():
            conditions_text = content.lower().split("conditions")[1].split("sponsors")[0] if "sponsors" in content.lower() else content.lower().split("conditions")[1]
            # Extract words that might be conditions
            words = [w.strip() for w in conditions_text.replace("[", "").replace("]", "").replace("\"", "").replace("'", "").split(",")]
            result["conditions"] = [w for w in words if w and w not in [":", "-", "none", "n/a"]]
        
        # Look for sponsors section
        if "sponsors" in content.lower():
            sponsors_text = content.lower().split("sponsors")[1]
            # Extract words that might be sponsors
            words = [w.strip() for w in sponsors_text.replace("[", "").replace("]", "").replace("\"", "").replace("'", "").split(",")]
            result["sponsors"] = [w for w in words if w and w not in [":", "-", "none", "n/a"]]
            
        # Extract location entities if present
        location_keys = ["city", "state", "zip", "country"]
        for key in location_keys:
            if key in content.lower():
                key_text = content.lower().split(key)[1].split("\n")[0]
                value = key_text.replace(":", "").strip().replace("\"", "").replace("'", "")
                if value and value.lower() not in ["none", "n/a", "-"]:
                    result[key] = value
            
        logger.info(f"Fallback extraction returned: {result}")
        return result

# Function to create a new extractor with a specific model
def create_extractor(model_name: str) -> LLMEntityExtractor:
    """Create a new extractor with a specific model"""
    return LLMEntityExtractor(model_name)

# Simple function for direct use without creating an instance
async def extract_nlq_entities(nlq_text: str, model_name: Optional[str] = None) -> Dict[str, List[str]]:

    import os
    
    # If model_name not provided, try to get from environment variables
    if not model_name:
        model_name = os.environ.get("WEBSITE_MAP_NLQ_LLM_MODEL", "groq/llama3-70b-8192")
        
    extractor = LLMEntityExtractor(model_name)
    return await extractor.extract_entities(nlq_text)