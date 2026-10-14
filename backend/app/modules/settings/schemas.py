from typing import Annotated

from pydantic import Field, StringConstraints

from app.core.schemas import ResponseModel, StrictModel


class SettingsOut(ResponseModel):
    default_matric_pattern: str
    default_matric_pattern_is_builtin: bool
    builtin_matric_pattern: str
    pii_retention_days: int
    identity_retention_days: int


class SettingsUpdate(StrictModel):
    # Empty string or null restores the built-in format.
    default_matric_pattern: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None
    ) = None
    pii_retention_days: Annotated[int, Field(ge=30, le=3650)] | None = None
    identity_retention_days: Annotated[int, Field(ge=30, le=3650)] | None = None
