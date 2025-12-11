import re

def extract_criteria(s: str, r: re.Pattern):
    values = re.findall(r, s)
    c = []
    for value in values:
        if isinstance(value, tuple) and len(value) == 2:
            v = value[1].strip()
            if len(v) > 0:
                c.append(v)
        else:
            c.append(value)
    return '\n'.join(c)


def split_ie(criteria):

    re_delete_criterion = re.compile(r"(?i)([^\n]+meet inclusion criteria|[^\n]*inclusion/exclusion criteria)\W? *(\n|$)")
    re_match_inclusions = re.compile(r"(?is)inclusions?(?: *:| criteria(?:[^:\n]*?:| *\n))(.*?)(?:[^\n]*\bexclusions?(?: *:| criteria(?:[^:\n]*?:| *\n))|$)")
    re_match_exclusions = re.compile(r"(?is)exclusions?(?: *:| criteria(?:[^:\n]*?:| *\n))(.*?)(?:[^\n]*\binclusions?(?: *:| criteria(?:[^:\n]*?:| *\n))|$)")

    normalize_criteria = re_delete_criterion.sub("", criteria).strip()
    inclusion_criteria = extract_criteria(normalize_criteria, re_match_inclusions)
    exclusion_criteria = extract_criteria(normalize_criteria, re_match_exclusions)

    return inclusion_criteria, exclusion_criteria