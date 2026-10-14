"""Validation of form answers against the ELCOM-configured fields.

Everything here runs server-side; the browser's checks are only a convenience.
"""

import re
from dataclasses import dataclass
from typing import Any

from app.core.errors import AppError
from app.core.matric import MatricError, parse_matric
from app.modules.voter_registry.models import FieldType, SystemRole, VoterFormField

MATRIC_KEY = "matric"
FULL_NAME_KEY = "full_name"
LEVEL_KEY = "level"
RESERVED_KEYS = {MATRIC_KEY, FULL_NAME_KEY}

DEFAULT_MAX_LENGTH = {FieldType.TEXT: 200, FieldType.TEXTAREA: 1000}
CHOICE_TYPES = {FieldType.DROPDOWN, FieldType.RADIO, FieldType.CHECKBOX}
SENSITIVE_BY_DEFAULT = {FieldType.PHONE, FieldType.EMAIL}

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
_NON_DIGITS = re.compile(r"[^\d+]")


@dataclass
class CleanAnswers:
    matric_raw: str
    matric_normalized: str
    full_name: str
    level: str | None
    answers: dict[str, Any]


def default_fields() -> list[dict[str, Any]]:
    """The two reserved fields every form starts with."""
    return [
        {
            "field_key": MATRIC_KEY,
            "system_role": SystemRole.MATRIC,
            "field_type": FieldType.TEXT,
            "label": "Matric number",
            "placeholder": "e.g. IFT/23U/2032",
            "help_text": None,
            "required": True,
        },
        {
            "field_key": FULL_NAME_KEY,
            "system_role": SystemRole.FULL_NAME,
            "field_type": FieldType.TEXT,
            "label": "Full name",
            "placeholder": None,
            "help_text": "As it appears on your student ID.",
            "required": True,
        },
    ]


def normalize_phone(value: str) -> str | None:
    """Nigerian-friendly phone normalization: 0803… / 234803… / +234803… -> +234803…"""
    digits = _NON_DIGITS.sub("", value.strip())
    if digits.startswith("+"):
        body = digits[1:]
    elif digits.startswith("234"):
        body = digits
    elif digits.startswith("0") and len(digits) == 11:
        body = "234" + digits[1:]
    else:
        body = digits
    if not body.isdigit() or not 10 <= len(body) <= 15:
        return None
    return "+" + body


def _check_length(value: str, rules: dict[str, Any], default_max: int) -> str | None:
    max_length = int(rules.get("max_length") or default_max)
    min_length = int(rules.get("min_length") or 0)
    if len(value) > max_length:
        return f"Use at most {max_length} characters."
    if len(value) < min_length:
        return f"Use at least {min_length} characters."
    return None


def _clean_value(field: VoterFormField, value: Any) -> tuple[Any, str | None]:
    """Return (cleaned value, error message)."""
    kind = field.field_type
    rules = field.validation or {}
    option_values = {o["value"] for o in field.options or []}

    if kind in (FieldType.TEXT, FieldType.TEXTAREA):
        if not isinstance(value, str):
            return None, "Enter text."
        text = value.strip() if kind == FieldType.TEXT else value.strip("\n ")
        return text, _check_length(text, rules, DEFAULT_MAX_LENGTH[kind])
    if kind == FieldType.NUMBER:
        try:
            number = float(value) if not isinstance(value, bool) else None
        except (TypeError, ValueError):
            number = None
        if number is None or number != number:  # NaN
            return None, "Enter a number."
        if "min" in rules and number < float(rules["min"]):
            return None, f"Must be at least {rules['min']}."
        if "max" in rules and number > float(rules["max"]):
            return None, f"Must be at most {rules['max']}."
        return int(number) if number.is_integer() else number, None
    if kind == FieldType.PHONE:
        phone = normalize_phone(value) if isinstance(value, str) else None
        return phone, None if phone else "Enter a valid phone number."
    if kind == FieldType.EMAIL:
        email = value.strip().lower() if isinstance(value, str) else ""
        ok = len(email) <= 254 and _EMAIL.match(email)
        return email, None if ok else "Enter a valid email address."
    if kind in (FieldType.DROPDOWN, FieldType.RADIO):
        return value, None if value in option_values else "Choose one of the options."
    if kind == FieldType.CHECKBOX:
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            return None, "Choose from the options."
        chosen = list(dict.fromkeys(value))
        if not set(chosen) <= option_values:
            return None, "Choose from the options."
        return chosen, None
    return None, "Unsupported field."  # pragma: no cover


def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip()) or value == []


def validate_answers(
    fields: list[VoterFormField],
    answers: dict[str, Any],
    *,
    pattern: str,
    accepted_codes: list[str],
) -> CleanAnswers:
    """Validate a submission. Raises 422 with per-field messages."""
    by_key = {f.field_key: f for f in fields}
    errors: dict[str, str] = {}
    unknown = set(answers) - set(by_key)
    for key in unknown:
        errors[key] = "Unknown field."

    clean: dict[str, Any] = {}
    matric_raw = matric_normalized = full_name = ""
    for field in fields:
        value = answers.get(field.field_key)
        if _is_empty(value):
            if field.required:
                errors[field.field_key] = "This field is required."
            continue
        if field.system_role == SystemRole.MATRIC:
            if not isinstance(value, str):
                errors[field.field_key] = "Enter your matric number."
                continue
            try:
                parsed = parse_matric(value, pattern=pattern, accepted_codes=accepted_codes)
            except MatricError as exc:
                errors[field.field_key] = exc.message
                continue
            matric_raw, matric_normalized = value.strip()[:80], parsed.normalized
            continue
        cleaned, error = _clean_value(field, value)
        if error:
            errors[field.field_key] = error
        elif field.system_role == SystemRole.FULL_NAME:
            full_name = " ".join(str(cleaned).split())
        else:
            clean[field.field_key] = cleaned

    if errors:
        raise AppError(
            422,
            "INVALID_ANSWERS",
            "Please correct the highlighted fields.",
            {"fields": errors},
        )
    level = clean.get(LEVEL_KEY)
    return CleanAnswers(
        matric_raw=matric_raw,
        matric_normalized=matric_normalized,
        full_name=full_name,
        level=str(level)[:20] if level is not None else None,
        answers=clean,
    )


# ---------------------------------------------------------------------------
# Masking for dashboards and exports
# ---------------------------------------------------------------------------


def mask_value(field_type: FieldType, value: Any) -> str:
    text = str(value)
    if field_type == FieldType.EMAIL and "@" in text:
        local, domain = text.split("@", 1)
        return f"{local[:1]}***@{domain}"
    if len(text) <= 6:
        return "*" * len(text)
    return text[:4] + "*" * (len(text) - 6) + text[-2:]


def masked_answers(fields: list[VoterFormField], answers: dict[str, Any]) -> dict[str, Any]:
    sensitive = {f.field_key: f.field_type for f in fields if f.is_sensitive}
    return {
        key: mask_value(sensitive[key], value) if key in sensitive else value
        for key, value in answers.items()
    }
