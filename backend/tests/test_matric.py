import pytest

from app.core.errors import AppError
from app.core.matric import (
    DEFAULT_MATRIC_PATTERN,
    compile_matric_pattern,
    normalize_matric,
    parse_matric,
)

# Real samples supplied at architecture approval.
SAMPLES = [
    ("IFT/23U/1234", "IFT"),
    ("CSC/24U/1821", "CSC"),
    ("ACC/20D/1992", "ACC"),
    ("AGR/23U/21U/4174", "AGR"),
]


@pytest.mark.parametrize(("matric", "dept"), SAMPLES)
def test_default_pattern_accepts_real_samples(matric: str, dept: str) -> None:
    parsed = parse_matric(matric, accepted_codes=[dept])
    assert parsed.normalized == matric
    assert parsed.dept == dept


@pytest.mark.parametrize(
    "raw",
    [
        " ift/23u/1234 ",
        "IFT / 23U / 1234",
        "IFT\\23U\\1234",
        "ift|23u|1234",
        "IFT-23U-1234",
        "IFT.23U.1234",
        "IFT//23U///1234",
        "/IFT/23U/1234/",
        "ＩＦＴ/２３Ｕ/１２３４",  # full-width characters (NFKC)
    ],
)
def test_normalization_variants(raw: str) -> None:
    assert normalize_matric(raw) == "IFT/23U/1234"


def test_normalization_is_idempotent() -> None:
    for matric, _ in SAMPLES:
        once = normalize_matric(matric)
        assert normalize_matric(once) == once


def test_hyphen_can_be_kept_inside_segments() -> None:
    assert normalize_matric("IFT/23-U/1234", hyphen_is_separator=False) == "IFT/23-U/1234"


def test_wrong_department_is_rejected() -> None:
    with pytest.raises(AppError) as exc:
        parse_matric("CSC/23U/1234", accepted_codes=["IFT"])
    assert exc.value.code == "WRONG_DEPARTMENT"


def test_department_alias_is_accepted() -> None:
    assert parse_matric("INT/23U/1234", accepted_codes=["IFT", "INT"]).dept == "INT"


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "IFT",
        "IFT/1234",
        "IFT/23U",
        "IFT/23U/21U/20U/1234",
        "IFT/U23/1234",
        "123/23U/1234",
        "IFT/23U/20",
        "IFT/23U/1234X",
        "x" * 200,
    ],
)
def test_malformed_matrics_are_rejected(raw: str) -> None:
    with pytest.raises(AppError) as exc:
        parse_matric(raw, accepted_codes=["IFT"])
    assert exc.value.code == "BAD_MATRIC_FORMAT"


def test_custom_pattern_must_have_dept_group_and_anchors() -> None:
    compile_matric_pattern(DEFAULT_MATRIC_PATTERN)
    for bad in [r"^[A-Z]+/\d+$", r"(?P<dept>[A-Z]+)/\d+", r"^(?P<dept>[A-Z]+/$", "a" * 400]:
        with pytest.raises(AppError) as exc:
            compile_matric_pattern(bad)
        assert exc.value.code == "INVALID_MATRIC_PATTERN"
