import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints, model_validator

from app.core.schemas import ResponseModel, StrictModel
from app.modules.elections.models import ElectionStatus, VotingMode
from app.modules.elections.schemas import AwareDatetime
from app.modules.voter_registry.models import (
    FieldType,
    FormStatus,
    SubmissionSource,
    SubmissionStatus,
    SystemRole,
)

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=300)]


class FieldOption(StrictModel):
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class FieldValidation(StrictModel):
    min_length: Annotated[int, Field(ge=0, le=5000)] | None = None
    max_length: Annotated[int, Field(ge=1, le=5000)] | None = None
    min: float | None = None
    max: float | None = None


class FieldIn(StrictModel):
    field_key: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,39}$")]
    field_type: FieldType
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    required: bool = False
    placeholder: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = (
        None
    )
    help_text: ShortText | None = None
    options: Annotated[list[FieldOption], Field(max_length=50)] = []
    validation: FieldValidation = FieldValidation()
    # Defaults to true for PHONE and EMAIL.
    is_sensitive: bool | None = None


class FormUpdate(StrictModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=150)]
    description: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None
    ) = None
    auto_approve: bool = False
    public_register: bool = False
    opens_at: AwareDatetime | None = None
    closes_at: AwareDatetime | None = None
    fields: Annotated[list[FieldIn], Field(min_length=2, max_length=30)]

    @model_validator(mode="after")
    def _window(self) -> "FormUpdate":
        if self.opens_at and self.closes_at and self.closes_at <= self.opens_at:
            raise ValueError("closes_at must be after opens_at")
        keys = [f.field_key for f in self.fields]
        if len(keys) != len(set(keys)):
            raise ValueError("field keys must be unique")
        return self


class FieldOut(ResponseModel):
    field_key: str
    system_role: SystemRole | None
    field_type: FieldType
    label: str
    placeholder: str | None
    help_text: str | None
    required: bool
    options: list[dict[str, str]]
    validation: dict[str, Any]
    is_sensitive: bool


class FormOut(ResponseModel):
    id: uuid.UUID
    election_id: uuid.UUID
    title: str
    description: str | None
    status: FormStatus
    opens_at: datetime | None
    closes_at: datetime | None
    auto_approve: bool
    public_register: bool
    locked: bool
    # Whether students can register right now (status, window and election state).
    accepting: bool
    registration_path: str
    fields: list[FieldOut]


class PublicFormOut(ResponseModel):
    election_title: str
    department_name: str
    management_name: str
    voting_mode: VotingMode | None
    election_status: ElectionStatus
    title: str
    description: str | None
    accepting: bool
    opens_at: datetime | None
    closes_at: datetime | None
    fields: list[FieldOut]


class RegistrationRequest(StrictModel):
    answers: Annotated[dict[str, Any], Field(max_length=40)]
    turnstile_token: Annotated[str, StringConstraints(max_length=2048)] | None = None


class RegistrationOut(ResponseModel):
    status: SubmissionStatus
    matric: str
    full_name: str
    # Shown once; only its HMAC is stored.
    voting_code: str


class StatusLookupRequest(StrictModel):
    matric: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)]
    voting_code: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=8, max_length=30)
    ]


class StatusLookupOut(ResponseModel):
    status: SubmissionStatus
    full_name: str
    rejection_reason: str | None
    has_voted: bool


class VoterOut(ResponseModel):
    id: uuid.UUID
    source: SubmissionSource
    matric: str
    full_name: str
    level: str | None
    status: SubmissionStatus
    voted: bool
    disputed: bool
    dispute_reason: str | None
    rejection_reason: str | None
    code_reissue_count: int
    answers: dict[str, Any]
    created_at: datetime
    reviewed_at: datetime | None


class RegistrySummary(ResponseModel):
    total: int
    pending: int
    eligible: int
    rejected: int
    disputed: int
    voted: int
    not_voted: int


class ReasonRequest(StrictModel):
    reason: Reason


class BulkReviewRequest(StrictModel):
    action: Literal["approve", "reject"]
    ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=500)]
    reason: Reason | None = None

    @model_validator(mode="after")
    def _reason(self) -> "BulkReviewRequest":
        if self.action == "reject" and not self.reason:
            raise ValueError("a reason is required to reject")
        return self


class BulkReviewOut(ResponseModel):
    updated: int
    skipped: list[dict[str, str]]


class ReissueOut(ResponseModel):
    voting_code: str


class RevealOut(ResponseModel):
    answers: dict[str, Any]


class PublicRegisterOut(ResponseModel):
    """D14(b): eligible matric numbers, published so anyone can object to a
    registration they believe is fake. Matric numbers only — no names."""

    election_title: str
    matrics: list[str]
