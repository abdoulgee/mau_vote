import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints

from app.core.schemas import ResponseModel, StrictModel
from app.modules.elections.models import ElectionStatus, VotingMode
from app.modules.voter_registry.schemas import FieldOut


class CheckInRequest(StrictModel):
    """REGISTRY mode: matric + voting_code. OPEN mode: answers to the check-in form."""

    matric: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None
    voting_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=30)] | None = (
        None
    )
    answers: Annotated[dict[str, Any], Field(max_length=40)] | None = None
    turnstile_token: Annotated[str, StringConstraints(max_length=2048)] | None = None


class SelectionIn(StrictModel):
    position_id: uuid.UUID
    candidate_ids: Annotated[list[uuid.UUID], Field(max_length=20)] = []
    abstain: bool = False
    decision: Literal["YES", "NO"] | None = None


class CastRequest(StrictModel):
    selections: Annotated[list[SelectionIn], Field(min_length=1, max_length=50)]


class BallotCandidateOut(ResponseModel):
    id: uuid.UUID
    full_name: str
    ballot_name: str | None
    level: str | None
    photo_url: str | None


class BallotPositionOut(ResponseModel):
    id: uuid.UUID
    title: str
    description: str | None
    max_selections: int
    allow_abstain: bool
    unopposed: bool
    candidates: list[BallotCandidateOut]


class BallotOut(ResponseModel):
    election_title: str
    voter_name: str
    expires_at: datetime
    positions: list[BallotPositionOut]


class VotingInfoOut(ResponseModel):
    """What the check-in page needs before the voter identifies themselves."""

    election_title: str
    department_name: str
    management_name: str
    status: ElectionStatus
    voting_mode: VotingMode | None
    open: bool
    opens_at: datetime | None
    closes_at: datetime | None
    # OPEN mode: the fields to fill in at check-in.
    fields: list[FieldOut]


class CastOut(ResponseModel):
    # Deliberately no ballot id: a receipt that identifies the ballot would let
    # voters prove how they voted (vote buying / coercion).
    status: Literal["RECORDED"] = "RECORDED"


class TurnoutPoint(ResponseModel):
    taken_at: datetime
    voted: int


class TurnoutOut(ResponseModel):
    status: ElectionStatus
    voting_mode: VotingMode | None
    eligible: int | None
    voted: int
    turnout_percent: float | None
    rejections: dict[str, int]
    timeline: list[TurnoutPoint]
