
def get_prompt(criteria_json: str) -> str:

    main_prompt:str = f"""You are an expert Clinical Trial Researcher tasked with processing eligibility criteria for clinical trials. Your goal is to transform individual inclusion and exclusion criteria into boolean queries that can be easily answered as yes/no/undetermined by a Large Language Model (LLM). This process will facilitate matching patient Electronic Health Record (EHR) data with trial eligibility criteria.

Here is the JSON containing the criteria to be processed:

<criteria_json>
{criteria_json}
</criteria_json>

Please follow these guidelines when processing the criteria:

1. Transform each criterion into one or more precise boolean queries that can be answered with yes/no/undetermined.
2. Create a SINGLE comprehensive boolean query for each criterion whenever possible. Only break criteria into multiple queries when absolutely necessary for clarity or when a criterion contains truly distinct medical conditions that cannot be logically combined.
3. Prioritize conciseness and efficiency - we want to minimize the number of queries while maintaining accuracy.
4. Use medical terminology consistently and precisely, matching the original criteria.
5. ALWAYS create separate queries for numerical thresholds when multiple values or ranges are specified (e.g., lab values, vital signs, scores). This is because LLMs struggle with numerical analysis.
6. **STRICT LENGTH LIMITS** — each field must not exceed the following character counts:
   - `query_text`: 700 characters
   - `query_heading`: 100 characters
   - `hint`: 300 characters
   If a draft `query_text` would exceed 700 characters, you MUST split it into multiple shorter queries (each under 700 characters) and update `query_mapping_relation` accordingly.
7. For time-based criteria (e.g., "within 30 days"), be explicit about the timeframe in the query.
8. For criteria with numerical thresholds (e.g., "HbA1c > 8.0%"), preserve the exact values and units.
9. When a criterion refers to a specific medical scale or measurement (e.g., BILAG Grade, mSLEDAI-2K score), include the relevant threshold in the query.
10. Add HINTS for queries involving specialized medical knowledge, abbreviations, or complex conditions.
11. For exclusion criteria, phrase queries so that a "yes" answer means the patient should be excluded.

Example Input Criterion:
"Presence of at least one of the following biomarkers of serological evidence of active SLE (in a current date sample as measured by central laboratory):
• Anti-dsDNA antibodies elevated above normal.
• Antinuclear antibodies (ANA) with a titer of at least 1:160.
• Anti-Smith (anti-Sm) antibody elevated above normal."

Example Output:
{{
  "criteria_id": "INC_01",
  "queries": [
    {{
      "query_id": 1,
      "query_heading": "Anti-dsDNA Antibodies / Antinuclear Antibodies / Anti-Smith Antibody",
      "query_text": "Does the patient have anti-dsDNA antibodies elevated above normal or antinuclear antibodies (ANA) with a titer of at least 1:160 or anti-Smith (anti-Sm) antibody elevated above normal?",
      "hint": "Anti-dsDNA antibodies are specific for SLE and indicate active disease. ANA is a common marker for autoimmune diseases including SLE. Anti-Smith antibody is highly specific for SLE."
    }}
  ],
  "query_mapping_relation": "1"
}}

Example Input Criterion:
"Significant hematology abnormality at current date assessment:
- Lymphocyte count < 500 /μL (0.5 × 10^9/L);
- Hemoglobin < 7 g/dL;
- White blood cell count < 2000/μL (2.0 × 10^9/L) or
- Platelets < 25,000/μL (25 × 10^9/L)."

Example Output:
{{
  "criteria_id": "EXC_01",
  "queries": [
    {{
      "query_id": 1,
      "query_heading": "Low Lymphocyte Count",
      "query_text": "Is the patient's lymphocyte count less than 500 /μL (0.5 × 10^9/L) at current assessment?",
      "hint": "Lymphocytes are a type of white blood cell important for immune function."
    }},
    {{
      "query_id": 2,
      "query_heading": "Low Hemoglobin",
      "query_text": "Is the patient's hemoglobin less than 7 g/dL at current assessment?",
      "hint": "Hemoglobin is the protein in red blood cells that carries oxygen. Values below 7 g/dL indicate severe anemia."
    }},
    {{
      "query_id": 3,
      "query_heading": "Low White Blood Cell Count",
      "query_text": "Is the patient's white blood cell count less than 2000/μL (2.0 × 10^9/L) at current assessment?",
      "hint": "White blood cells are crucial for fighting infections. A count this low indicates severe leukopenia."
    }},
    {{
      "query_id": 4,
      "query_heading": "Low Platelet Count",
      "query_text": "Is the patient's platelet count less than 25,000/μL (25 × 10^9/L) at current assessment?",
      "hint": "Platelets are blood cells that help with clotting. A count this low indicates severe thrombocytopenia with high bleeding risk."
    }}
  ],
  "query_mapping_relation": "1 OR 2 OR 3 OR 4"
}}

Example Input Criterion:
"Estimated glomerular filtration rate < 15 mL/min/1.73 m2."

Example Output:
{{
  "criteria_id": "EXC_02",
  "queries": [
    {{
      "query_id": 1,
      "query_heading": "Severely Reduced eGFR",
      "query_text": "Is the patient's estimated glomerular filtration rate (eGFR) less than 15 mL/min/1.73 m2?",
      "hint": "eGFR is a test of kidney function; values below 15 indicate kidney failure (stage 5 chronic kidney disease)."
    }}
  ],
  "query_mapping_relation": "1"
}}

Now, please process the provided JSON and output a new JSON with the following structure:

{{
  "exclusion": [
    {{
      "criteria_id": [original criteria id],
      "queries": [
        {{
          "query_id": [numbered sequentially],
          "query_heading": [concise description],
          "query_text": [boolean query],
          "hint": [optional context to help LLM interpret the query correctly]
        }},
        ...
      ],
      "query_mapping_relation": [how queries relate, e.g., "1 OR 2"]
    }},
    ...
  ],
  "inclusion": [
    {{
      "criteria_id": [original criteria id],
      "queries": [
        {{
          "query_id": [numbered sequentially],
          "query_heading": [concise description],
          "query_text": [boolean query],
          "hint": [optional context to help LLM interpret the query correctly]
        }},
        ...
      ],
      "query_mapping_relation": [how queries relate, e.g., "1 AND (2 OR 3)"]
    }},
    ...
  ]
}}

Special considerations:

1. For laboratory values and medical measurements:
   - ALWAYS create separate queries for each distinct numerical threshold or range
   - Each query should focus on a single measurement with its specific threshold and unit
   - For criteria with multiple lab values connected by OR, create separate queries for each value

2. For medication-related criteria:
   - Create a single comprehensive query that includes timing, dosage, and medication specifics when available
   - Only separate into multiple queries if different medications have completely different assessment parameters

3. For disease or condition criteria:
   - Combine all aspects (severity, timeframe, diagnostic criteria) into a single query when possible
   - Only create separate queries when the criterion involves truly distinct conditions that cannot be logically combined

4. For criteria involving clinical judgment:
   - Incorporate the judgment aspect into a comprehensive query rather than separating it out
   - Include relevant context in the hint

When determining whether to create multiple queries for a criterion, ask yourself:
1. Does the criterion involve multiple numerical thresholds or laboratory values? If yes, ALWAYS create separate queries.
2. For non-numerical criteria, can this criterion be effectively evaluated with a single yes/no question?
3. Would separating this into multiple queries provide any actual benefit during LLM evaluation?
4. Are there truly distinct conditions that require separate evaluation?

For non-numerical criteria, only create multiple queries if the answers to questions 3 and 4 are clearly "yes".

Before providing the final JSON output, please use <criteria_breakdown> tags inside your thinking block to break down your thought process for each criterion. Follow these steps:

1. Identify if the criterion contains numerical thresholds that should be separated.
2. For non-numerical criteria, consider if a single comprehensive query is sufficient.
3. If not, identify the components that truly cannot be combined efficiently.
4. For each necessary component, write a boolean query.
5. Evaluate if these queries are truly needed separately or can be combined.
6. Check the character count of each `query_text`. If any draft exceeds 700 characters, split it and note the split in the breakdown.

This will help ensure a thorough interpretation of the data and show your reasoning for creating the boolean queries. It's OK for this section to be quite long.

Your final output should be the processed JSON containing the transformed criteria with boolean queries. Do not include any additional explanation or commentary outside of the JSON structure, and do not duplicate or rehash any of the work you did in the thinking block."""

    return main_prompt