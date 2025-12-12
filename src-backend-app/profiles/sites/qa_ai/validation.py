"""
Validation and post-processing utilities for AI-extracted site Q&A data.
Ensures extracted data meets quality standards before saving.
"""

import logging
from typing import Dict, Any, List, Optional, Tuple

logger = logging.getLogger(__name__)


class ExtractionValidator:
    """Validates AI-extracted site Q&A data."""
    
    def __init__(self, question_config: Dict[str, Dict[str, Any]]):
        """
        Initialize validator with question configuration.
        
        Args:
            question_config: Configuration for each question from registry
        """
        self.question_config = question_config
        self.validation_warnings = []
        self.validation_errors = []
    
    def validate_field(self, field_name: str, field_value: Any) -> Tuple[bool, Optional[Any]]:
        """
        Validate a single field's value.
        
        Args:
            field_name: Name of the field
            field_value: Extracted value for the field
            
        Returns:
            Tuple of (is_valid, corrected_value)
        """
        if field_name not in self.question_config:
            self.validation_errors.append(f"Unknown field: {field_name}")
            return False, None
        
        config = self.question_config[field_name]
        form_field_type = config.get('form_field_type')
        allowed_values = config.get('allowed_values', {})
        
        # Handle multiselect_with_other
        if form_field_type == 'multiselect_with_other':
            return self._validate_multiselect_with_other(field_name, field_value, allowed_values)
        
        # Handle regular array/multiselect
        elif form_field_type in ['multiselect', 'checkbox']:
            return self._validate_array(field_name, field_value, allowed_values)
        
        # Handle boolean
        elif form_field_type == 'checkbox':
            return self._validate_boolean(field_name, field_value)
        
        # Handle numeric
        elif form_field_type in ['number', 'range']:
            return self._validate_numeric(field_name, field_value)
        
        # Default validation
        return True, field_value
    
    def _validate_multiselect_with_other(
        self, 
        field_name: str, 
        field_value: Any, 
        allowed_values: Dict
    ) -> Tuple[bool, Optional[Any]]:
        """Validate multiselect_with_other field format."""
        
        if not isinstance(field_value, dict):
            self.validation_errors.append(
                f"{field_name}: Expected dict with 'standard' and 'custom' keys, got {type(field_value)}"
            )
            return False, None
        
        # Check for required keys
        standard = field_value.get('standard', [])
        custom = field_value.get('custom', [])
        
        # Validate standard is a list
        if not isinstance(standard, list):
            self.validation_errors.append(f"{field_name}: 'standard' must be a list")
            return False, None
        
        # Validate custom is a list
        if not isinstance(custom, list):
            self.validation_errors.append(f"{field_name}: 'custom' must be a list")
            return False, None
        
        # Get valid standard values
        options = allowed_values.get('options', [])
        if options and isinstance(options[0], dict):
            valid_values = [opt['value'] for opt in options]
        else:
            valid_values = options
        
        # Check each standard value is allowed
        corrected_standard = []
        for value in standard:
            if value in valid_values:
                corrected_standard.append(value)
            else:
                self.validation_warnings.append(
                    f"{field_name}: Invalid standard value '{value}', removing. "
                    f"Allowed: {valid_values}"
                )
        
        # Validate custom values are non-empty strings
        corrected_custom = []
        for value in custom:
            if isinstance(value, str) and value.strip():
                corrected_custom.append(value.strip())
            else:
                self.validation_warnings.append(
                    f"{field_name}: Invalid custom value '{value}', removing"
                )
        
        corrected_value = {
            'standard': corrected_standard,
            'custom': corrected_custom
        }
        
        return True, corrected_value
    
    def _validate_array(
        self, 
        field_name: str, 
        field_value: Any, 
        allowed_values: Dict
    ) -> Tuple[bool, Optional[Any]]:
        """Validate array/multiselect field."""
        
        if not isinstance(field_value, list):
            self.validation_errors.append(
                f"{field_name}: Expected list, got {type(field_value)}"
            )
            return False, None
        
        # Get valid values
        options = allowed_values.get('options', [])
        if options and isinstance(options[0], dict):
            valid_values = [opt['value'] for opt in options]
        else:
            valid_values = options
        
        # Check each value
        corrected_values = []
        for value in field_value:
            if not valid_values or value in valid_values:
                corrected_values.append(value)
            else:
                self.validation_warnings.append(
                    f"{field_name}: Invalid value '{value}', removing. "
                    f"Allowed: {valid_values}"
                )
        
        return True, corrected_values
    
    def _validate_boolean(self, field_name: str, field_value: Any) -> Tuple[bool, Optional[Any]]:
        """Validate boolean field."""
        
        if not isinstance(field_value, bool):
            self.validation_warnings.append(
                f"{field_name}: Expected boolean, got {type(field_value)}. Converting."
            )
            # Try to convert
            if isinstance(field_value, str):
                field_value = field_value.lower() in ['true', 'yes', '1', 'on']
            else:
                field_value = bool(field_value)
        
        return True, field_value
    
    def _validate_numeric(self, field_name: str, field_value: Any) -> Tuple[bool, Optional[Any]]:
        """Validate numeric field."""
        
        if not isinstance(field_value, (int, float)):
            try:
                field_value = float(field_value) if '.' in str(field_value) else int(field_value)
                self.validation_warnings.append(
                    f"{field_name}: Converted to numeric type"
                )
            except (ValueError, TypeError):
                self.validation_errors.append(
                    f"{field_name}: Could not convert '{field_value}' to number"
                )
                return False, None
        
        return True, field_value
    
    def validate_all(self, extracted_data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], List[str], List[str]]:
        """
        Validate all extracted fields.
        
        Args:
            extracted_data: Dictionary of extracted field values
            
        Returns:
            Tuple of (is_valid, corrected_data, warnings, errors)
        """
        self.validation_warnings = []
        self.validation_errors = []
        
        corrected_data = {}
        
        # Validate each field
        for field_name, field_value in extracted_data.items():
            # Skip metadata fields
            if field_name in ['confidence_score', 'reasoning']:
                corrected_data[field_name] = field_value
                continue
            
            is_valid, corrected_value = self.validate_field(field_name, field_value)
            
            if is_valid:
                corrected_data[field_name] = corrected_value
            else:
                logger.warning(f"Field {field_name} failed validation")
        
        is_all_valid = len(self.validation_errors) == 0
        
        return is_all_valid, corrected_data, self.validation_warnings, self.validation_errors


class ConfidenceScorer:
    """Scores the confidence of AI extractions based on evidence quality."""
    
    @staticmethod
    def score_phase_capabilities(phases: List[str], trials_data: List[Dict]) -> float:
        """Score confidence for phase capabilities."""
        
        if not phases or not trials_data:
            return 0.0
        
        # Count trials for each phase
        phase_counts = {}
        for trial in trials_data:
            phase = trial.get('phase', '')
            if phase:
                phase_counts[phase] = phase_counts.get(phase, 0) + 1
        
        # Multiple trials per phase = higher confidence
        min_trials_per_phase = min(phase_counts.values()) if phase_counts else 0
        
        if min_trials_per_phase >= 3:
            return 0.95
        elif min_trials_per_phase >= 2:
            return 0.85
        elif min_trials_per_phase >= 1:
            return 0.75
        else:
            return 0.5
    
    @staticmethod
    def score_equipment(equipment: Dict, trials_data: List[Dict]) -> float:
        """Score confidence for equipment capabilities."""
        
        standard = equipment.get('standard', [])
        custom = equipment.get('custom', [])
        
        if not standard and not custom:
            return 0.0
        
        # Check how many trials mention equipment
        trials_with_equipment = 0
        for trial in trials_data:
            criteria = (trial.get('eligibility_criteria') or '').lower()
            summary = (trial.get('brief_summary') or '').lower()
            
            # Check for imaging/equipment keywords
            equipment_keywords = ['imaging', 'scan', 'mri', 'ct', 'pet', 'ultrasound', 
                                'laboratory', 'test', 'assay', 'biomarker']
            
            if any(keyword in criteria or keyword in summary for keyword in equipment_keywords):
                trials_with_equipment += 1
        
        proportion = trials_with_equipment / len(trials_data) if trials_data else 0
        
        # Confidence based on proportion of trials mentioning equipment
        if proportion >= 0.5:
            return 0.9
        elif proportion >= 0.3:
            return 0.8
        elif proportion >= 0.1:
            return 0.7
        else:
            return 0.6
    
    @staticmethod
    def calculate_overall_confidence(
        extracted_data: Dict[str, Any], 
        trials_data: List[Dict]
    ) -> float:
        """Calculate overall confidence score for extraction."""
        
        field_scores = []
        
        # Score phase capabilities
        if 'phase_capabilities' in extracted_data:
            score = ConfidenceScorer.score_phase_capabilities(
                extracted_data['phase_capabilities'], 
                trials_data
            )
            field_scores.append(score)
        
        # Score equipment fields
        for field in ['imaging_equipment_standard', 'lab_capabilities']:
            if field in extracted_data:
                score = ConfidenceScorer.score_equipment(
                    extracted_data[field], 
                    trials_data
                )
                field_scores.append(score)
        
        # Base confidence on number of trials
        trial_count_score = min(len(trials_data) / 10.0, 1.0)
        field_scores.append(trial_count_score)
        
        # Return average score
        return sum(field_scores) / len(field_scores) if field_scores else 0.5


def post_process_extraction(
    extracted_data: Dict[str, Any],
    trials_data: List[Dict],
    question_config: Dict[str, Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Post-process and validate extracted data.
    
    Args:
        extracted_data: Raw extraction from LLM
        trials_data: Original trial data used for extraction
        question_config: Question registry configuration
        
    Returns:
        Processed and validated extraction result
    """
    
    # Validate the data
    validator = ExtractionValidator(question_config)
    is_valid, corrected_data, warnings, errors = validator.validate_all(extracted_data)
    
    # Calculate confidence if not provided or recalculate
    if 'confidence_score' not in corrected_data or corrected_data['confidence_score'] is None:
        confidence = ConfidenceScorer.calculate_overall_confidence(corrected_data, trials_data)
        corrected_data['confidence_score'] = confidence
        logger.info(f"Calculated confidence score: {confidence}")
    
    # Add processing metadata
    result = {
        'extracted_data': corrected_data,
        'validation': {
            'is_valid': is_valid,
            'warnings': warnings,
            'errors': errors
        },
        'metadata': {
            'trials_analyzed': len(trials_data),
            'fields_extracted': len([k for k in corrected_data.keys() 
                                   if k not in ['confidence_score', 'reasoning']])
        }
    }
    
    return result
