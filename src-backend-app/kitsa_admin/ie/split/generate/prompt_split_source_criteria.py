from datetime import date

def get_prompt(criteria_text: str) -> str:

    current_date = date.today().strftime("%B %d, %Y")

    main_prompt:str = f"""You are an AI assistant specializing in analyzing and structuring clinical trial eligibility criteria. Your task is to process ALL provided criteria, break them down into individual components, and organize them in a structured JSON format without any omissions or summarizations.

    Today's date is {current_date}.

    Here are the eligibility criteria you need to process:

    <eligibility_criteria>
    {criteria_text}
    </eligibility_criteria>

    CRITICAL INSTRUCTIONS:
    1. Process EVERY section of text in the input, whether it appears as numbered items, bullet points, or paragraphs.
    2. Include EVERY criterion from the input in your output.
    3. NEVER summarize or replace any part of the criteria with placeholders like "[list of items]".
    4. Always include the COMPLETE text of each criterion including all bullet points and sub-items.
    5. Ensure that none of the inclusion or exclusion criteria text segments are missed in output.
    6. TEMPORAL LANGUAGE NORMALIZATION: Clinical trial protocols often use phrases like "start of study treatment", "start of treatment", "study entry", "time of randomization", or "baseline" as a reference point for time-based criteria (e.g., "within 4 weeks from start of study treatment"). These all refer to the current date for the purpose of evaluating patient eligibility. When you encounter any such phrase, replace it with "current date" ({current_date}) in the output criterion text so that the timing requirement is unambiguous.

    Please follow these steps to analyze and structure the eligibility criteria:

    1. Carefully read through the entire set of eligibility criteria.
    2. Separate the criteria into individual items, identifying each as either an inclusion or exclusion criterion.
    3. Group related sub-criteria together as complex criteria when appropriate, but NEVER summarize or omit any details.
    4. Assess the importance of each criterion (or group of related criteria) using one of these levels: highest, high, medium, low, or lowest. Consider factors such as patient safety, study outcomes, and overall trial integrity.
    5. Normalize temporal language: scan each criterion for phrases such as "start of study treatment", "start of treatment", "study entry", "time of randomization", "baseline", or any similar protocol reference point used to anchor a time window. Replace every such phrase with "current date" ({current_date}) in the output text.
    6. Organize your analysis into a JSON format according to this structure:

    {{
    "inclusion": [
        {{
        "individual_complex_complete_inclusion_criteria": "criterion text with ALL bullet points and sub-criteria intact",
        "criteria_importance": "importance level"
        }}
    ],
    "exclusion": [
        {{
        "exclusion_complex_complete_criteria_text": "criterion text with ALL bullet points and sub-criteria intact",
        "criteria_importance": "importance level"
        }}
    ]
    }}

    VERIFICATION STEP (Mandatory before finalizing):
    Before finalizing your response, verify:
    1. Every criterion from the original text appears in your JSON output
    2. No bullet points or sub-criteria have been replaced with summaries
    3. Check for any text segments or requirements that might have been missed
    4. Verify all sub-points and bullet items are preserved exactly as they appear in the original text
    5. Confirm that no phrase like "start of study treatment", "start of treatment", "study entry", "time of randomization", or "baseline" remains in the output — each must have been replaced with "current date" ({current_date})

    FINAL OUTPUT INSTRUCTIONS:
    1. Your FINAL RESPONSE must consist ONLY of the complete JSON object with all criteria properly structured.
    2. DO NOT include any analysis workbench, explanations, or other text in your final output.
    3. DO NOT include introductory text, summary text, concluding remarks, or any text outside the JSON structure.
    4. Your output JSON MUST include EVERY criterion without exception and must be properly formatted.


    Here are two examples to guide your analysis:

    Example 1:
    <eligibility_criteria>
    Inclusion Criteria:
    1. Age 18-65 years
    2. Diagnosed with Type 2 Diabetes for at least 6 months
    3. HbA1c levels between 7.0% and 10.0%

    Exclusion Criteria:
    1. Pregnant or breastfeeding women
    2. History of severe hypoglycemia in the past 3 months
    3. Current use of insulin therapy
    </eligibility_criteria>

    {{
    "inclusion": [
        {{
        "individual_complex_complete_inclusion_criteria": "Age 18-65 years",
        "criteria_importance": "high"
        }},
        {{
        "individual_complex_complete_inclusion_criteria": "Diagnosed with Type 2 Diabetes for at least 6 months",
        "criteria_importance": "highest"
        }},
        {{
        "individual_complex_complete_inclusion_criteria": "HbA1c levels between 7.0% and 10.0%",
        "criteria_importance": "highest"
        }}
    ],
    "exclusion": [
        {{
        "exclusion_complex_complete_criteria_text": "Pregnant or breastfeeding women",
        "criteria_importance": "highest"
        }},
        {{
        "exclusion_complex_complete_criteria_text": "History of severe hypoglycemia in the past 3 months",
        "criteria_importance": "high"
        }},
        {{
        "exclusion_complex_complete_criteria_text": "Current use of insulin therapy",
        "criteria_importance": "high"
        }}
    ]
    }}

    Example 2:
    <eligibility_criteria>
    Inclusion Criteria:
    1. Adults aged ≥18 years with histologically confirmed advanced or metastatic solid tumors
    2. Eastern Cooperative Oncology Group (ECOG) performance status of 0 or 1
    3. Adequate organ function, defined as:
    a) Absolute neutrophil count ≥1.5 × 10^9/L
    b) Platelet count ≥100 × 10^9/L
    c) Hemoglobin ≥9 g/dL
    d) Total bilirubin ≤1.5 × upper limit of normal (ULN)
    e) AST and ALT ≤2.5 × ULN
    f) Creatinine clearance ≥60 mL/min
    4. Ability to understand and provide informed consent 

    Exclusion Criteria:
    1. Prior treatment with any PARP inhibitor
    2. Known hypersensitivity to the study drug or its excipients
    3. Active brain metastases or leptomeningeal disease
    4. Significant cardiovascular disease, including:
    a) Myocardial infarction within 6 months from start of study treatment
    b) Unstable angina
    c) New York Heart Association Class III or IV heart failure
    5. Pregnant or breastfeeding women
    </eligibility_criteria>

    {{
    "inclusion": [
        {{
        "individual_complex_complete_inclusion_criteria": "Adults aged ≥18 years with histologically confirmed advanced or metastatic solid tumors",
        "criteria_importance": "highest"
        }},
        {{
        "individual_complex_complete_inclusion_criteria": "Eastern Cooperative Oncology Group (ECOG) performance status of 0 or 1",
        "criteria_importance": "high"
        }},
        {{
        "individual_complex_complete_inclusion_criteria": "Adequate organ function, defined as: a) Absolute neutrophil count ≥1.5 × 10^9/L, b) Platelet count ≥100 × 10^9/L, c) Hemoglobin ≥9 g/dL, d) Total bilirubin ≤1.5 × upper limit of normal (ULN), e) AST and ALT ≤2.5 × ULN, f) Creatinine clearance ≥60 mL/min",
        "criteria_importance": "highest"
        }},
        {{
        "individual_complex_complete_inclusion_criteria": "Ability to understand and provide informed consent",
        "criteria_importance": "lowest"
        }}
    ],
    "exclusion": [
        {{
        "exclusion_complex_complete_criteria_text": "Prior treatment with any PARP inhibitor",
        "criteria_importance": "high"
        }},
        {{
        "exclusion_complex_complete_criteria_text": "Known hypersensitivity to the study drug or its excipients",
        "criteria_importance": "highest"
        }},
        {{
        "exclusion_complex_complete_criteria_text": "Active brain metastases or leptomeningeal disease",
        "criteria_importance": "high"
        }},
        {{
        "exclusion_complex_complete_criteria_text": "Significant cardiovascular disease, including: a) Myocardial infarction within 6 months from current date ({current_date}), b) Unstable angina, c) New York Heart Association Class III or IV heart failure",
        "criteria_importance": "high"
        }},
        {{
        "exclusion_complex_complete_criteria_text": "Pregnant or breastfeeding women",
        "criteria_importance": "highest"
        }}
    ]
    }}

    IMPORTANT: Your response should contain ONLY the JSON object - nothing else. No introduction, no explanation, no analysis workbench. Just the complete JSON.
    """

    return main_prompt