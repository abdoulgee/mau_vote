import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints, model_validator

from app.core.schemas import ResponseModel, StrictModel
from app.modules.elections.models import ElectionStatus, VotingMode
from app.modules.positions.models import UnopposedRule


def _upper_strip(value: Any) -> Any:
    return value.strip().upper() if isinstance(value, str) else value


def _aware(value: datetime | None) -> datetime | None:
    # Naive datetimes are ambiguous across time zones; the UI always sends an offset.
    if value is not None and value.tzinfo is None:
        raise ValueError("datetime must include a time zone offset")
    return value


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=150)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Year = Annotated[int, Field(ge=2000, le=2100)]
DeptCode = Annotated[
    str, BeforeValidator(_upper_strip), StringConstraints(pattern=r"^[A-Z]{2,10}$")
]
AwareDatetime = Annotated[datetime, AfterValidator(_aware)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


class ElectionCreate(StrictModel):
    title: Title
    year: Year
    description: Description | None = None


class ElectionUpdate(StrictModel):
    """Configuration changes; only accepted while the election is in DRAFT."""

    title: Title | None = None
    year: Year | None = None
    description: Description | None = None
    voting_mode: VotingMode | None = None
    opens_at: AwareDatetime | None = None
    closes_at: AwareDatetime | None = None
    # The department's own code plus up to 3 extra codes accepted for matric
    # numbers (e.g. a renamed department's old code).
    accepted_codes: Annotated[list[DeptCode], Field(min_length=1, max_length=4)] | None = None
    matric_pattern: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None
    ) = None

    @model_validator(mode="after")
    def _non_nullable(self) -> "ElectionUpdate":
        for field in ("title", "year", "accepted_codes"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ReasonRequest(StrictModel):
    reason: Reason


class CloseRequest(StrictModel):
    # Optional: voting is now ended by hand, so a reason is only needed when
    # the ELCOM wants one on record.
    reason: Reason | None = None


class ExtendRequest(StrictModel):
    closes_at: AwareDatetime


class ReadinessCheck(ResponseModel):
    code: str
    ok: bool
    message: str


class ReadinessOut(ResponseModel):
    ready: bool
    checks: list[ReadinessCheck]


class CandidateOut(ResponseModel):
    id: uuid.UUID
    position_id: uuid.UUID
    full_name: str
    ballot_name: str | None
    matric: str | None
    level: str | None
    photo_url: str | None
    manifesto: str | None
    display_order: int


class PositionOut(ResponseModel):
    id: uuid.UUID
    title: str
    description: str | None
    display_order: int
    max_selections: int
    allow_abstain: bool
    unopposed_rule: UnopposedRule
    candidates: list[CandidateOut]


class ElectionSummary(ResponseModel):
    id: uuid.UUID
    department_id: uuid.UUID
    department_code: str
    title: str
    year: int
    slug: str
    status: ElectionStatus
    voting_mode: VotingMode | None
    opens_at: datetime | None
    closes_at: datetime | None
    positions_count: int
    candidates_count: int
    # Eligible voters (REGISTRY; open mode counts people who voted) and votes cast.
    voters_count: int
    votes_count: int
    created_at: datetime
    updated_at: datetime


class ElectionDetail(ElectionSummary):
    department_name: str
    management_name: str
    description: str | None
    accepted_codes: list[str]
    matric_pattern: str | None
    effective_matric_pattern: str
    open_mode_ack_at: datetime | None
    scheduled_at: datetime | None
    opened_at: datetime | None
    closed_at: datetime | None
    published_at: datetime | None
    archived_at: datetime | None
    cancelled_at: datetime | None
    close_reason: str | None
    cancel_reason: str | None
    version: int
    public_path: str
    # Lifecycle actions the caller may perform right now (drives the UI;
    # the server re-checks every action when it is requested).
    allowed_actions: list[str]
    positions: list[PositionOut]


# ---------------------------------------------------------------------------
# Public (students) — no internal fields, no candidate matric numbers
# ---------------------------------------------------------------------------


class PublicCandidateOut(ResponseModel):
    id: uuid.UUID
    full_name: str
    ballot_name: str | None
    level: str | None
    photo_url: str | None
    manifesto: str | None


class PublicPositionOut(ResponseModel):
    id: uuid.UUID
    title: str
    description: str | None
    max_selections: int
    candidates: list[PublicCandidateOut]


class PublicElectionSummary(ResponseModel):
    slug: str
    title: str
    year: int
    department_code: str
    department_name: str
    management_name: str
    status: ElectionStatus
    voting_mode: VotingMode | None
    opens_at: datetime | None
    closes_at: datetime | None


class PublicElectionDetail(PublicElectionSummary):
    description: str | None
    cancel_reason: str | None
    positions: list[PublicPositionOut]
