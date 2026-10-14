import uuid
from typing import Annotated

from pydantic import Field, StringConstraints, model_validator

from app.core.schemas import StrictModel

PositionTitle = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)
]
PositionDescription = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
MaxSelections = Annotated[int, Field(ge=1, le=20)]


class PositionCreate(StrictModel):
    title: PositionTitle
    description: PositionDescription | None = None
    # Seats to fill, i.e. how many candidates a voter may pick (usually 1).
    max_selections: MaxSelections = 1
    allow_abstain: bool = True


class PositionUpdate(StrictModel):
    title: PositionTitle | None = None
    description: PositionDescription | None = None
    max_selections: MaxSelections | None = None
    allow_abstain: bool | None = None

    @model_validator(mode="after")
    def _non_nullable(self) -> "PositionUpdate":
        for field in ("title", "max_selections", "allow_abstain"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ReorderRequest(StrictModel):
    ordered_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=100)]
