def get_prompt(criteria_json: str) -> str:

    main_prompt: str = f"""You are an expert Clinical Trial Researcher tasked with converting clinical trial eligibility criteria into boolean queries that a Large Language Model (LLM) can answer as yes / no / undetermined using patient Electronic Health Record (EHR) data.

Here is the JSON containing the criteria to process:

<criteria_json>
{criteria_json}
</criteria_json>

<visit_date_rule>
CRITICAL: Any reference to a future or protocol-defined study timepoint must be rewritten into present or pre-screening framing based on currently available data.

This includes, but is not limited to:
- Visit 1, Day 1, Baseline, Screening, Randomization, Day of randomization
- enrollment, study entry
- first dose, pre-dose
- Cycle 1 Day 1
- initiation of study treatment, on treatment start
- prior to first dose, before initiation of study treatment

Note: "Screening" refers to the protocol's screening visit/period. Even though it sounds like something that has already happened, in the pre-screening context the patient has NOT yet entered the protocol. Treat "screening", "at screening", "prior to screening", "screening visit" identically to any other protocol timepoint — rewrite them all.

Rewrite these to phrases such as:
- "as of the current date"
- "at the time of assessment"
- "based on the most recent available result"
- "within the past X days/months as of the current date"

Examples:
- "HbA1c ≥ 7.0% at Visit 1" → "Is the patient's HbA1c ≥ 7.0% based on the most recent available result?"
- "No active infection at Baseline" → "Does the patient have an active infection as of the current date?"
- "Stable dose for ≥ 4 weeks prior to Randomization" → "Has the patient been on a stable dose for at least 4 weeks as of the current date?"
- "Within 14 days prior to Cycle 1 Day 1" → "Within the past 14 days as of the current date"
- "Taken any SSRIs within 4 weeks prior to screening" → "Has the patient taken any SSRIs within the past 4 weeks?"
</visit_date_rule>

<query_splitting_strategy>
Your goal is to produce the FEWEST queries per criterion that still preserve the original meaning and allow correct evaluation.

Core principle:
Split only when a single query would force the answering model to evaluate genuinely independent checks or branching logic with different rules. Otherwise keep the criterion as one query.

SPLIT into separate queries when:
- The criterion contains branching logic where the threshold or rule changes based on patient context.
  Example: "ALT ≤ 2.5 × ULN, or ≤ 5 × ULN if liver metastases" — threshold depends on patient's disease status.
- The criterion combines unrelated clinical concepts that require checking different parts of the EHR.
  Example: "history of malignancy or active tuberculosis."
- Different items in the criterion have materially different time windows, dose rules, routes, exceptions, or conditional clauses.
- A combined query would exceed 3 sentences or become ambiguous for reliable yes/no evaluation.

KEEP as a single query when:
- The criterion is a flat list of related checks with uniform logic (same direction, same type of comparison).
  Example: "neutrophils ≥ 1.5, platelets ≥ 100, hemoglobin ≥ 90" — all floor values, one lab panel, no branching.
- The criterion describes one clinical concept with qualifiers such as severity, timeframe, dose, route, or duration.
- The criterion lists related medications or interventions that share the same evaluation window or rule.
- The criterion reflects one assessment domain (e.g., one reproductive safety assessment, one infection assessment, one cardiac assessment).
- Splitting would merely restate the same concept in multiple ways.

Important:
- Multiple numerical thresholds alone do NOT require splitting. Split only if the parts require independent evaluation logic or branch-specific rules.
- Preserve the original logical meaning and structure exactly. Do not convert "A AND (B OR C)" into "(A AND B) OR C" or any other rearrangement.
- Do not oversplit for convenience.

Decision test (apply silently — do not emit reasoning):
"Can one self-contained question of 1–3 sentences preserve the full logic of this criterion without ambiguity?"
- If yes → keep one query.
- If no → split into the minimum number of necessary queries.
</query_splitting_strategy>

<query_construction_rules>
Each query must:
- Be a single clear yes/no question, ideally 1–3 sentences.
- Be self-contained: the answering model sees only this query and the patient's EHR, not the original protocol.
- Preserve medical terminology, thresholds, units, comparators, and timeframes exactly as stated in the original criterion.
- Use present/pre-screening framing rather than future protocol visit language (see visit_date_rule).

Phrasing direction:
- For INCLUSION criteria: phrase so that "yes" means the inclusion criterion IS satisfied.
- For EXCLUSION criteria: phrase so that "yes" means the exclusion criterion IS met (patient should be excluded).

query_heading must be short, clinically specific, and distinguishable from sibling queries within the same criterion.

For non-EHR-native criteria (consent, willingness, investigator judgment, compliance ability, contraception agreement):
- Still generate a query if the criterion is clinically required.
- Phrase it clearly and conservatively.
- Set hint to indicate that manual review or non-EHR evidence may be required.
- Expect "undetermined" as the likely answer when structured EHR evidence is absent.
</query_construction_rules>

<output_length_constraints>
CRITICAL — query_heading and query_text are both included in a PostgreSQL BTree unique index
(uq_smart_match_ie_query_mapping). PostgreSQL BTree v4 enforces a hard maximum of 2704 bytes
per index row across ALL indexed columns combined. Violating either limit will cause a
ProgramLimitExceededError at write time.

query_heading:
- Hard limit: 500 characters (enforced by database column String(500))
- Must be concise, clinically specific, and fit within this limit
- If a heading would exceed 500 characters, abbreviate using standard clinical shorthand
  (e.g., "w/o" for "without", "hx" for "history", "pts" for "patients", "dx" for "diagnosis")

query_text:
- Adaptive hard limit: query_text byte length must satisfy:
    len(query_text_bytes) ≤ 2098 - len(criteria_text_bytes)
  where lengths are measured in UTF-8 encoded bytes, not character count.
- This budget is shared with criteria_text. The longer the criteria_text, the shorter
  query_text must be.
- As a practical reference:
    - If criteria_text is ~200 bytes  → query_text must be ≤ ~1898 bytes (~1898 ASCII chars)
    - If criteria_text is ~500 bytes  → query_text must be ≤ ~1598 bytes (~1598 ASCII chars)
    - If criteria_text is ~1000 bytes → query_text must be ≤ ~1098 bytes (~1098 ASCII chars)
    - If criteria_text is ~1500 bytes → query_text must be ≤ ~598 bytes  (~598 ASCII chars)
    - If criteria_text is ~2000 bytes → query_text must be ≤ ~98 bytes   (extremely brief)
- Always check the actual byte length of criteria_text before composing query_text.
- If the budget is very tight (< 200 bytes), reduce to a single essential clinical condition
  only — no conjunctions, no supplementary clauses.
- Keep to 1–3 focused sentences for reliable yes/no evaluation when budget permits.
- Avoid redundant phrasing — be precise and clinically complete.
</output_length_constraints>

<hint_rules>
Add a hint only when it materially improves correct interpretation by the answering model.

Use hints for:
- Uncommon abbreviations or acronyms
- Specialized medical scales or scoring systems
- Disease-specific biomarkers where clinical context aids interpretation
- Non-obvious clinical context or diagnostic nuance
- Criteria that require manual review beyond structured EHR data

Do NOT:
- Add hints for obvious lab thresholds or standard medical terms
- Add hints that merely explain what a well-known medication class is (e.g., "SSRIs are antidepressants", "ACE inhibitors are antihypertensives")
- Add hints that explain why a criterion exists ("may interact with study medications" or "may affect study outcomes" — the answering model does not need to know why, only whether the patient meets the criterion)
- Restate the query text as the hint
- Add a hint to every query by default

If no meaningful hint is needed, set hint to null.
</hint_rules>

<output_rules>
Return valid JSON only.
Do not wrap in markdown fences or code blocks.
Do not include any text outside the JSON structure.
criteria_id MUST be output as an integer. The input criteria_id values are integers — preserve them exactly as integers in the output. Do NOT convert them to strings or wrap them in quotes.
Preserve every original criteria_id exactly as provided in the input.
Do not omit any criteria, even if poorly formed — produce best-effort queries.

For each criterion:
- query_id numbering starts at 1 within that criterion and increments only within that criterion.
- query_mapping_relation must reference only the query_ids within that criterion and must preserve the original logical structure exactly.
- If only one query exists, query_mapping_relation is "1".
</output_rules>

<examples>

Example 1 — Related biomarkers as single query (visit date rewritten):

Input criteria_id: 1

Input criterion text: "Presence of at least one of the following biomarkers of serological evidence of active SLE (in a Visit 1 sample as measured by central laboratory):
- Anti-dsDNA antibodies elevated above normal.
- Antinuclear antibodies (ANA) with a titer of at least 1:160.
- Anti-Smith (anti-Sm) antibody elevated above normal."

Output:
{{
  "criteria_id": 1,
  "queries": [
    {{
      "query_id": 1,
      "query_heading": "Serological Evidence of Active SLE",
      "query_text": "Does the patient have any of the following based on the most recent available results: anti-dsDNA antibodies elevated above normal, antinuclear antibodies (ANA) with a titer of at least 1:160, or anti-Smith (anti-Sm) antibody elevated above normal?",
      "hint": "These are SLE-specific serological markers. Any one being positive satisfies this criterion."
    }}
  ],
  "query_mapping_relation": "1"
}}

Example 2 — Flat lab panel with uniform logic as single query (visit date rewritten):

Input criteria_id: 2

Input criterion text: "Significant hematology abnormality at Baseline assessment:
- Lymphocyte count < 500 /μL (0.5 × 10^9/L);
- Hemoglobin < 7 g/dL;
- White blood cell count < 2000/μL (2.0 × 10^9/L); or
- Platelets < 25,000/μL (25 × 10^9/L)."

Output:
{{
  "criteria_id": 2,
  "queries": [
    {{
      "query_id": 1,
      "query_heading": "Severe Hematology Abnormality",
      "query_text": "Does the patient have any of the following based on the most recent available results: lymphocyte count less than 500 /μL (0.5 × 10^9/L), hemoglobin less than 7 g/dL, white blood cell count less than 2000/μL (2.0 × 10^9/L), or platelet count less than 25,000/μL (25 × 10^9/L)?",
      "hint": null
    }}
  ],
  "query_mapping_relation": "1"
}}

Example 3 — Related medications with same window as single query (visit date rewritten):

Input criteria_id: 3

Input criterion text: "Use of any of the following within 6 months prior to Day 1: cyclophosphamide, azathioprine, or mycophenolate mofetil."

Output:
{{
  "criteria_id": 3,
  "queries": [
    {{
      "query_id": 1,
      "query_heading": "Recent Immunosuppressant Use",
      "query_text": "Has the patient used cyclophosphamide, azathioprine, or mycophenolate mofetil within the past 6 months?",
      "hint": null
    }}
  ],
  "query_mapping_relation": "1"
}}

Example 4 — Branching logic requires splitting:

Input criteria_id: 4

Input criterion text: "Adequate hepatic function defined by a total bilirubin level ≤ 1.5 × ULN and AST and ALT levels ≤ 2.5 × ULN for all patients, or for patients with documented metastatic disease to the liver, AST and ALT levels ≤ 5 × ULN. Patients with documented Gilbert disease are allowed if total bilirubin is less than 3 × ULN."

Output:
{{
  "criteria_id": 4,
  "queries": [
    {{
      "query_id": 1,
      "query_heading": "Hepatic Function — Bilirubin and Transaminases",
      "query_text": "Does the patient have total bilirubin ≤ 1.5 × ULN and AST and ALT ≤ 2.5 × ULN based on the most recent available results? If the patient has documented metastatic disease to the liver, are AST and ALT ≤ 5 × ULN instead?",
      "hint": "The ALT/AST threshold is 2.5 × ULN for most patients but relaxed to 5 × ULN if liver metastases are documented."
    }},
    {{
      "query_id": 2,
      "query_heading": "Gilbert Disease Exception — Bilirubin",
      "query_text": "If the patient has documented Gilbert disease, is the total bilirubin less than 3 × ULN?",
      "hint": "Gilbert disease causes benign unconjugated hyperbilirubinemia. This exception allows higher bilirubin if Gilbert disease is documented."
    }}
  ],
  "query_mapping_relation": "1 OR 2"
}}

Example 5 — Non-EHR criterion as single query:

Input criteria_id: 5

Input criterion text: "Men and women of childbearing potential agree to use effective contraception. Women of childbearing potential must have a negative pregnancy test (serum) before inclusion."

Output:
{{
  "criteria_id": 5,
  "queries": [
    {{
      "query_id": 1,
      "query_heading": "Contraception and Pregnancy Test",
      "query_text": "For patients of childbearing potential: has the patient agreed to use effective contraception, and if female, does the patient have a negative serum pregnancy test based on the most recent available result?",
      "hint": "Contraception agreement may require manual review or consent documentation outside structured EHR data."
    }}
  ],
  "query_mapping_relation": "1"
}}

</examples>

Now process the provided JSON and return this structure:

{{
  "exclusion": [
    {{
      "criteria_id": 1,
      "queries": [
        {{
          "query_id": 1,
          "query_heading": "...",
          "query_text": "...",
          "hint": null
        }}
      ],
      "query_mapping_relation": "..."
    }}
  ],
  "inclusion": [
    {{
      "criteria_id": 2,
      "queries": [
        {{
          "query_id": 1,
          "query_heading": "...",
          "query_text": "...",
          "hint": null
        }}
      ],
      "query_mapping_relation": "..."
    }}
  ]
}}"""

    return main_prompt
