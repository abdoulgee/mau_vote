import uuid
from typing import Annotated

from pydantic import StringConstraints, model_validator

from app.core.schemas import StrictModel

FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
BallotName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
Matric = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]
Level = Annotated[str, StringConstraints(strip_whitespace=True, max_length=10)]
# Plain text only: the UI never renders it as HTML.
Manifesto = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]


class CandidateCreate(StrictModel):
    position_id: uuid.UUID
    full_name: FullName
    ballot_name: BallotName | None = None
    matric: Matric | None = None
    level: Level | None = None
    manifesto: Manifesto | None = None


class CandidateUpdate(StrictModel):
    position_id: uuid.UUID | None = None
    full_name: FullName | None = None
    ballot_name: BallotName | None = None
    matric: Matric | None = None
    level: Level | None = None
    manifesto: Manifesto | None = None

    @model_validator(mode="after")
    def _non_nullable(self) -> "CandidateUpdate":
        for field in ("position_id", "full_name"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self
