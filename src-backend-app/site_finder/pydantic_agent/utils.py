import re


def extract_sql_query(text):
    pattern = r"```sql\s+(.*?)\s+```"
    match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else None
