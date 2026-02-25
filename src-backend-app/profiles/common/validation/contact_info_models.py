"""
Contact info models for primary_contact_info / secondary_contact_info payloads.

Validates the UI format: {"0": { "name", "role", "email", "phone" }, "1": {...}, ...}
with per-field rules aligned to the frontend (Yup): max lengths, optional email/phone,
email format when present, phone digits-only when present.
"""
import re
from typing import Optional, Dict, Any

from pydantic import BaseModel, Field, field_validator


# Email: allow empty/null; if present and non-empty, must be valid format
_EMAIL_RE = re.compile(
    r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
)

# Phone: digits only when present
_PHONE_DIGITS_RE = re.compile(r"^\d*$")


class ContactEntry(BaseModel):
    """
    Single contact entry. All fields optional.
    Matches frontend contactEntrySchema: name max 50, role max 50,
    email max 50 + valid email if set, phone max 15 + digits only if set.
    """
    name: Optional[str] = Field(None, max_length=50, description="Contact name")
    role: Optional[str] = Field(None, max_length=50, description="Contact role/title")
    email: Optional[str] = Field(None, max_length=50, description="Contact email")
    phone: Optional[str] = Field(None, max_length=15, description="Contact phone")

    model_config = {"extra": "allow"}

    @field_validator("email")
    @classmethod
    def validate_email_if_present(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = v.strip()
        if not s:
            return None
        if not _EMAIL_RE.match(s):
            raise ValueError("Must be a valid email address")
        return s

    @field_validator("phone")
    @classmethod
    def validate_phone_if_present(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = str(v).strip()
        if not s:
            return None
        if len(s) > 15:
            raise ValueError("Phone must not exceed 15 digits")
        if not _PHONE_DIGITS_RE.match(s):
            raise ValueError("Phone must contain numbers only")
        return s

    @field_validator("name")
    @classmethod
    def validate_name_length(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = v.strip() if isinstance(v, str) else v
        if s and len(s) > 50:
            raise ValueError("Name must not exceed 50 characters")
        return s

    @field_validator("role")
    @classmethod
    def validate_role_length(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = v.strip() if isinstance(v, str) else v
        if s and len(s) > 50:
            raise ValueError("Role must not exceed 50 characters")
        return s


def contact_info_dict_to_serializable(
    value: Optional[Dict[str, ContactEntry]],
) -> Dict[str, Any]:
    """
    Convert validated primary_contact_info / secondary_contact_info to a
    JSON-serializable dict for DB storage (e.g. JSONB).
    """
    if not value:
        return {}
    return {
        k: v.model_dump(mode="json") if isinstance(v, ContactEntry) else v
        for k, v in value.items()
    }
