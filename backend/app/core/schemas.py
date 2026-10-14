from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    """Base for every request body.

    extra="forbid" is a security control, not style: it turns a smuggled field
    such as {"department_id": ...} into a 422 instead of silently ignoring it,
    so mass-assignment attempts are visible and tested.
    """

    model_config = ConfigDict(extra="forbid")


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


def contains_pattern(term: str) -> str:
    """ILIKE pattern matching `term` literally (use with escape="\\")."""
    escaped = term.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
