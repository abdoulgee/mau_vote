"""Matric number normalization and department-code validation.

A matching department code proves only that a matric is *well-formed for this
department*. It does not prove that the student exists or is enrolled. The
platform has no access to the university's student records.

Formats seen at MAU (approved samples):
    IFT/23U/1234        dept / entry / serial
    ACC/20D/1992
    AGR/23U/21U/4174    dept / entry / entry / serial
"""

import re
import unicodedata
from dataclasses import dataclass

from app.core.errors import AppError

DEFAULT_MATRIC_PATTERN = (
    r"^(?P<dept>[A-Z]{2,6})(?P<entry>(?:/[0-9]{2}[A-Z]{1,2}){1,2})/(?P<serial>[0-9]{3,6})$"
)
MAX_PATTERN_LENGTH = 300
MAX_MATRIC_LENGTH = 40

_SEPARATORS = re.compile(r"\s*[\\|./]\s*")
_SEPARATORS_WITH_HYPHEN = re.compile(r"\s*[\\|./-]\s*")
_WHITESPACE = re.compile(r"\s+")
_REPEATED_SLASH = re.compile(r"/{2,}")


@dataclass(frozen=True)
class ParsedMatric:
    normalized: str
    dept: str


def normalize_matric(raw: str, *, hyphen_is_separator: bool = True) -> str:
    """Canonical form used for comparison and uniqueness.

    ' ift \\ 23u-1234 '  ->  'IFT/23U/1234'

    The steps repeat until nothing changes: removing a space can leave a
    combining mark that NFKC then joins to the letter before it (e.g. 'A' + U+00B4),
    and the key must be the same however many times it is normalised.
    """
    separators = _SEPARATORS_WITH_HYPHEN if hyphen_is_separator else _SEPARATORS
    value = raw
    for _ in range(5):
        previous = value
        value = unicodedata.normalize("NFKC", value).strip().upper()
        value = separators.sub("/", value)
        value = _WHITESPACE.sub("", value)
        value = _REPEATED_SLASH.sub("/", value)
        value = value.strip("/")
        if value == previous:
            break
    return value


def compile_matric_pattern(pattern: str) -> re.Pattern[str]:
    """Validate an admin/ELCOM-supplied pattern. Raises AppError(422) if unusable."""
    if len(pattern) > MAX_PATTERN_LENGTH:
        raise AppError(422, "INVALID_MATRIC_PATTERN", "Matric pattern is too long.")
    try:
        compiled = re.compile(pattern)
    except re.error as exc:
        raise AppError(
            422, "INVALID_MATRIC_PATTERN", f"Matric pattern is not a valid expression: {exc}."
        ) from exc
    if "dept" not in compiled.groupindex:
        raise AppError(
            422,
            "INVALID_MATRIC_PATTERN",
            "Matric pattern must contain a named group (?P<dept>...) for the department code.",
        )
    if not pattern.startswith("^") or not pattern.endswith("$"):
        raise AppError(
            422, "INVALID_MATRIC_PATTERN", "Matric pattern must be anchored with ^ and $."
        )
    return compiled


class MatricError(AppError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(422, code, message)


def parse_matric(
    raw: str,
    *,
    pattern: str | None = None,
    accepted_codes: list[str] | tuple[str, ...],
    hyphen_is_separator: bool = True,
) -> ParsedMatric:
    if len(raw) > MAX_MATRIC_LENGTH * 2:
        raise MatricError("BAD_MATRIC_FORMAT", "Matric number is not in a recognised format.")
    normalized = normalize_matric(raw, hyphen_is_separator=hyphen_is_separator)
    if not normalized or len(normalized) > MAX_MATRIC_LENGTH:
        raise MatricError("BAD_MATRIC_FORMAT", "Matric number is not in a recognised format.")

    match = compile_matric_pattern(pattern or DEFAULT_MATRIC_PATTERN).fullmatch(normalized)
    if match is None:
        raise MatricError("BAD_MATRIC_FORMAT", "Matric number is not in a recognised format.")

    dept = match.group("dept")
    if dept not in {code.upper() for code in accepted_codes}:
        raise MatricError(
            "WRONG_DEPARTMENT", "This matric number does not belong to this department."
        )
    return ParsedMatric(normalized=normalized, dept=dept)
