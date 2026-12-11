"""Property tests for matric normalisation and parsing (docs/ARCHITECTURE.md §19).

The one-vote and one-registration guarantees rest on every spelling of a matric
number collapsing to one canonical key, so these properties are checked over
many generated inputs rather than a handful of examples.
"""

import re

from hypothesis import given, settings
from hypothesis import strategies as st

from app.core.matric import MatricError, normalize_matric, parse_matric

LETTERS = st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ", min_size=2, max_size=6)
DIGITS = "0123456789"
ENTRY = st.builds(
    lambda year, suffix: year + suffix,
    st.text(alphabet=DIGITS, min_size=2, max_size=2),
    st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ", min_size=1, max_size=2),
)


@st.composite
def canonical_matrics(draw: st.DrawFn) -> tuple[str, str]:
    """A matric number in canonical form, e.g. IFT/23U/1234 or AGR/23U/21U/4174."""
    dept = draw(LETTERS)
    entries = draw(st.lists(ENTRY, min_size=1, max_size=2))
    serial = draw(st.text(alphabet=DIGITS, min_size=3, max_size=6))
    return "/".join([dept, *entries, serial]), dept


@st.composite
def spellings(draw: st.DrawFn) -> tuple[str, str, str]:
    """(how a student might type it, canonical form, department code)."""
    canonical, dept = draw(canonical_matrics())
    separator = st.sampled_from(["/", "\\", "|", ".", "-", " / ", "//", " - "])
    parts = canonical.split("/")
    typed = parts[0]
    for part in parts[1:]:
        typed += draw(separator) + part
    typed = "".join(c.lower() if draw(st.booleans()) else c for c in typed)
    pad = st.sampled_from(["", " ", "  ", "\t", "/"])
    return draw(pad) + typed + draw(pad), canonical, dept


@given(st.text(max_size=60))
def test_normalisation_is_idempotent(raw: str) -> None:
    once = normalize_matric(raw)
    assert normalize_matric(once) == once


@given(st.text(max_size=60))
def test_normalised_form_has_no_whitespace_or_stray_separators(raw: str) -> None:
    value = normalize_matric(raw)
    assert not re.search(r"\s", value)
    assert "//" not in value
    assert not value.startswith("/") and not value.endswith("/")


@given(canonical_matrics())
def test_canonical_matrics_parse_to_themselves(sample: tuple[str, str]) -> None:
    canonical, dept = sample
    parsed = parse_matric(canonical, accepted_codes=[dept])
    assert (parsed.normalized, parsed.dept) == (canonical, dept)


@given(spellings())
def test_every_spelling_collapses_to_one_key(sample: tuple[str, str, str]) -> None:
    typed, canonical, dept = sample
    assert parse_matric(typed, accepted_codes=[dept]).normalized == canonical


@given(canonical_matrics(), LETTERS)
def test_other_departments_are_refused(sample: tuple[str, str], other: str) -> None:
    canonical, dept = sample
    if other == dept:
        return
    try:
        parse_matric(canonical, accepted_codes=[other])
    except MatricError as exc:
        assert exc.code == "WRONG_DEPARTMENT"
    else:
        raise AssertionError("a matric number from another department was accepted")


@settings(max_examples=300)
@given(st.text(max_size=120))
def test_arbitrary_input_never_crashes(raw: str) -> None:
    # Anything a student can type either parses or is refused with a clean 422.
    try:
        parsed = parse_matric(raw, accepted_codes=["IFT"])
    except MatricError as exc:
        assert exc.code in {"BAD_MATRIC_FORMAT", "WRONG_DEPARTMENT"}
    else:
        assert parsed.dept == "IFT"
