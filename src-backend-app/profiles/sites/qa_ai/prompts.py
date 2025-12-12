"""
Prompt templates for extracting site capabilities from trial data.
These templates guide the LLM to make accurate inferences.
"""

# Field-specific extraction guidelines
FIELD_EXTRACTION_RULES = {
    "phase_capabilities": {
        "description": "Clinical trial phases the site can conduct",
        "inference_rules": [
            "Look at the 'phase' field in trials",
            "Include all phases seen in the trial data",
            "Phase 1: Early safety studies, often mention dose-escalation",
            "Phase 2: Efficacy studies, moderate patient numbers",
            "Phase 3: Large comparative effectiveness trials",
            "Phase 4: Post-marketing surveillance"
        ],
        "confidence_factors": [
            "Multiple trials in a phase = high confidence",
            "Recent trials = higher confidence",
            "Single trial = medium confidence"
        ]
    },
    
    "imaging_equipment_standard": {
        "description": "Imaging equipment available at the site",
        "inference_rules": [
            "Look for imaging requirements in eligibility criteria",
            "Check intervention types for imaging-guided procedures",
            "Common mentions: 'MRI', 'CT scan', 'PET', 'ultrasound', 'X-ray'",
            "Advanced imaging: '3T MRI', 'PET-CT', 'functional MRI'",
            "Specialized: 'cone beam CT', 'digital mammography'"
        ],
        "confidence_factors": [
            "Explicit mention in criteria = high confidence",
            "Multiple trials requiring same imaging = high confidence",
            "Inferred from intervention = medium confidence"
        ]
    },
    
    "lab_capabilities": {
        "description": "Laboratory capabilities and testing facilities",
        "inference_rules": [
            "Check intervention types: 'Biological', 'Genetic', 'Diagnostic Test'",
            "Look for biomarker testing in eligibility",
            "Common labs: 'PCR', 'ELISA', 'flow cytometry', 'immunohistochemistry'",
            "Advanced: 'next-gen sequencing', 'liquid biopsy', 'CRISPR'",
            "Check for 'laboratory' or 'testing' in trial descriptions"
        ],
        "confidence_factors": [
            "Biomarker-driven trials = high confidence",
            "Multiple molecular testing requirements = high confidence",
            "General laboratory mention = medium confidence"
        ]
    },
    
    "additional_capabilities": {
        "description": "Additional site capabilities beyond basic research",
        "inference_rules": [
            "Look for special populations: pediatric, geriatric, rare diseases",
            "24/7 support: emergency trials, acute conditions",
            "Multi-language: international trials, diverse populations",
            "Specialized units: ICU trials, surgical trials",
            "Patient services: transportation, lodging assistance"
        ],
        "confidence_factors": [
            "Explicit requirements in trial = high confidence",
            "Pattern across multiple trials = high confidence",
            "Single mention = low-medium confidence"
        ]
    },
    
    "essential_capabilities": {
        "description": "Core capabilities required for conducting clinical research",
        "inference_rules": [
            "GCP certification: required for most trials",
            "Dedicated research space: multiple concurrent trials suggest this",
            "Onsite pharmacy: drug trials, especially Phase 1-2",
            "IRB/Ethics committee: all human subjects research",
            "Data management systems: multi-site or large trials",
            "Quality assurance: FDA-regulated trials"
        ],
        "confidence_factors": [
            "Multiple complex trials = high confidence in advanced capabilities",
            "Sponsor type (industry) = high confidence in GCP/regulatory",
            "Single simple trial = medium confidence in basic capabilities"
        ]
    }
}


# Evidence extraction patterns
EVIDENCE_PATTERNS = {
    "imaging": [
        r"MRI|magnetic resonance",
        r"CT scan|computed tomography",
        r"PET|positron emission",
        r"ultrasound|sonography",
        r"x-ray|radiograph",
        r"mammography",
        r"fluoroscopy",
        r"DEXA|bone density"
    ],
    
    "laboratory": [
        r"PCR|polymerase chain reaction",
        r"ELISA|enzyme.+linked",
        r"flow cytometry",
        r"immunohistochemistry|IHC",
        r"western blot",
        r"sequencing|NGS",
        r"biomarker|molecular testing",
        r"pathology|histology"
    ],
    
    "specialized_equipment": [
        r"infusion|IV therapy",
        r"dialysis",
        r"ventilator|respiratory support",
        r"cardiac catheterization",
        r"endoscopy",
        r"bronchoscopy",
        r"colonoscopy"
    ],
    
    "support_services": [
        r"24.?7|twenty-four hour|around.+clock",
        r"emergency|urgent care",
        r"interpreter|translation|multi.?language",
        r"transportation|travel",
        r"housing|lodging|accommodation",
        r"financial assistance|stipend"
    ]
}


# Quality indicators for confidence scoring
QUALITY_INDICATORS = {
    "high_confidence": [
        "Multiple trials with consistent requirements",
        "Recent trials (within 2 years)",
        "Explicit mentions in eligibility criteria",
        "Industry-sponsored trials (higher regulatory requirements)",
        "Phase 2-3 trials (more established capabilities needed)"
    ],
    
    "medium_confidence": [
        "Single trial with clear requirements",
        "Older trials (2-5 years)",
        "Implied capabilities from intervention types",
        "Academic-sponsored trials",
        "Phase 1 or 4 trials"
    ],
    
    "low_confidence": [
        "Very old trials (>5 years)",
        "Vague trial descriptions",
        "Capabilities inferred indirectly",
        "Observational or registry studies",
        "Single early-phase trial only"
    ]
}


def get_field_guidance(field_name: str) -> str:
    """Get specific guidance for extracting a particular field."""
    if field_name not in FIELD_EXTRACTION_RULES:
        return ""
    
    rules = FIELD_EXTRACTION_RULES[field_name]
    
    guidance = f"""
## {field_name}
**Description**: {rules['description']}

**How to Infer**:
{chr(10).join(f"- {rule}" for rule in rules['inference_rules'])}

**Confidence Factors**:
{chr(10).join(f"- {factor}" for factor in rules['confidence_factors'])}
"""
    return guidance


def get_all_field_guidance() -> str:
    """Get guidance for all fields."""
    return "\n".join(
        get_field_guidance(field_name) 
        for field_name in FIELD_EXTRACTION_RULES.keys()
    )


# Reasoning templates
REASONING_TEMPLATES = {
    "phase_capabilities": "Based on {count} trials across {phases}, the site has demonstrated capability in {phase_list}.",
    
    "imaging_equipment": "Imaging equipment inferred from {count} trials requiring {modalities}. {additional_context}",
    
    "lab_capabilities": "Laboratory capabilities identified from {biomarker_count} biomarker-driven trials and {intervention_count} trials with molecular interventions.",
    
    "additional_capabilities": "Additional capabilities identified: {capabilities}. Evidence from {evidence_sources}.",
    
    "essential_capabilities": "Essential capabilities confirmed based on {trial_complexity} and {regulatory_requirements}."
}


# Validation prompts
VALIDATION_PROMPT = """
Before finalizing your extraction, please verify:

1. **Consistency**: Do the inferred capabilities align across multiple trials?
2. **Specificity**: Are custom values specific and professional (not generic)?
3. **Conservativeness**: When in doubt, prefer standard values over custom ones
4. **Evidence**: Can each capability be traced back to specific trial attributes?
5. **Completeness**: Have you checked all relevant trial fields?

Adjust your confidence score based on these validation checks.
"""


# Example extraction for few-shot learning
EXAMPLE_EXTRACTION = """
## Example Analysis

**Trial Data**:
- Trial 1: NCT12345, Phase 2, Oncology, requires "PET-CT imaging at baseline and week 12"
- Trial 2: NCT67890, Phase 3, Cardiology, mentions "echocardiography and cardiac MRI"
- Trial 3: NCT11111, Phase 1, Neurology, "3T MRI for neuroimaging"

**Extraction**:
```json
{
  "phase_capabilities": ["phase_1", "phase_2", "phase_3"],
  "imaging_equipment_standard": {
    "standard": ["mri", "pet_ct", "ultrasound"],
    "custom": ["3T MRI for advanced neuroimaging", "Cardiac MRI protocols"]
  },
  "confidence_score": 0.9,
  "reasoning": "High confidence based on 3 trials spanning multiple phases with explicit imaging requirements. 3T MRI and cardiac protocols are specific to trial needs."
}
```

**Key Points**:
- Used all three phases seen in trials
- Matched "MRI" and "PET-CT" to standard values
- Added custom values for specialized capabilities (3T, cardiac)
- High confidence due to explicit requirements across multiple trials
"""
