"""Voter registry: per-election registration form, submissions and voting entitlements.

A voter exists only inside one election (no student accounts). Each eligible
submission gets exactly one VotingEntitlement — the one-vote token that the
voting module consumes in the same transaction that stores the (unlinked) ballot.
"""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin


class FormStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class FieldType(enum.StrEnum):
    TEXT = "TEXT"
    NUMBER = "NUMBER"
    PHONE = "PHONE"
    EMAIL = "EMAIL"
    DROPDOWN = "DROPDOWN"
    RADIO = "RADIO"
    CHECKBOX = "CHECKBOX"
    TEXTAREA = "TEXTAREA"


class SystemRole(enum.StrEnum):
    # Reserved fields the platform itself relies on.
    MATRIC = "MATRIC"
    FULL_NAME = "FULL_NAME"


class SubmissionSource(enum.StrEnum):
    REGISTRY_FORM = "REGISTRY_FORM"
    OPEN_CHECKIN = "OPEN_CHECKIN"


class SubmissionStatus(enum.StrEnum):
    PENDING = "PENDING"
    ELIGIBLE = "ELIGIBLE"
    REJECTED = "REJECTED"


class EntitlementStatus(enum.StrEnum):
    AVAILABLE = "AVAILABLE"
    CONSUMED = "CONSUMED"
    REVOKED = "REVOKED"


class VoterForm(TimestampMixin, Base):
    """One per election. In REGISTRY mode it is the registration form; in
    OPEN mode the same fields are asked at check-in."""

    __tablename__ = "voter_forms"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    election_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("elections.id", ondelete="RESTRICT"), unique=True
    )
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[FormStatus] = mapped_column(
        Enum(FormStatus, name="voter_form_status"),
        default=FormStatus.DRAFT,
        server_default=text("'DRAFT'"),
    )
    # Optional registration window inside which an OPEN form accepts submissions.
    opens_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # D4: manual review by default; when true, valid submissions are ELIGIBLE at once.
    auto_approve: Mapped[bool] = mapped_column(server_default=text("false"))
    # Set by the first submission; afterwards existing fields cannot change type
    # or become required, so every stored answer stays valid.
    schema_locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # D14(b): show eligible matric numbers publicly (before voting) so anyone
    # can object to a registration they believe is fake.
    public_register: Mapped[bool] = mapped_column(server_default=text("false"))


class VoterFormField(Base):
    __tablename__ = "voter_form_fields"
    __table_args__ = (UniqueConstraint("form_id", "field_key"),)

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    form_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("voter_forms.id", ondelete="CASCADE"), index=True
    )
    field_key: Mapped[str] = mapped_column(String(40))
    system_role: Mapped[SystemRole | None] = mapped_column(
        Enum(SystemRole, name="form_system_role")
    )
    field_type: Mapped[FieldType] = mapped_column(Enum(FieldType, name="form_field_type"))
    label: Mapped[str] = mapped_column(Text)
    placeholder: Mapped[str | None] = mapped_column(Text)
    help_text: Mapped[str | None] = mapped_column(Text)
    required: Mapped[bool] = mapped_column(server_default=text("false"))
    options: Mapped[list[dict[str, str]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    validation: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    # Masked in dashboards and exports unless explicitly revealed (audited).
    is_sensitive: Mapped[bool] = mapped_column(server_default=text("false"))
    display_order: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))


class VoterSubmission(TimestampMixin, Base):
    """A voter's identity record inside one election. Never referenced by a ballot."""

    __tablename__ = "voter_submissions"
    __table_args__ = (
        # One live registration per matric per election. Rejected rows do not
        # count, so the real student can re-register after an impostor's entry
        # is rejected.
        Index(
            "uq_voter_submissions_live_matric",
            "election_id",
            "matric_normalized",
            unique=True,
            postgresql_where=text("status <> 'REJECTED'"),
        ),
        Index("ix_voter_submissions_election_status", "election_id", "status"),
        Index(
            "ix_voter_submissions_full_name_trgm",
            func.lower(text("full_name")),
            postgresql_using="gin",
            postgresql_ops={"lower(full_name)": "gin_trgm_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    election_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("elections.id", ondelete="RESTRICT"))
    source: Mapped[SubmissionSource] = mapped_column(
        Enum(SubmissionSource, name="submission_source")
    )
    matric_raw: Mapped[str] = mapped_column(String(80))
    matric_normalized: Mapped[str] = mapped_column(String(40))
    full_name: Mapped[str] = mapped_column(Text)
    level: Mapped[str | None] = mapped_column(String(20))
    # Custom fields keyed by field_key (system fields live in the columns above).
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    status: Mapped[SubmissionStatus] = mapped_column(
        Enum(SubmissionStatus, name="submission_status")
    )
    disputed: Mapped[bool] = mapped_column(server_default=text("false"))
    dispute_reason: Mapped[str | None] = mapped_column(Text)
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # HMAC of the voting code shown once at registration (D1). NULL in OPEN mode.
    voting_code_hmac: Mapped[bytes | None] = mapped_column(LargeBinary)
    code_reissue_count: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))


class VotingEntitlement(Base):
    """The one-vote token. Records *that* a voter voted — deliberately with no
    timestamp of *when*, so it cannot be lined up with ballots."""

    __tablename__ = "voting_entitlements"
    __table_args__ = (
        Index(
            "uq_voting_entitlements_live_matric",
            "election_id",
            "matric_normalized",
            unique=True,
            postgresql_where=text("status <> 'REVOKED'"),
        ),
        Index("ix_voting_entitlements_election_status", "election_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    election_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("elections.id", ondelete="RESTRICT"))
    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("voter_submissions.id", ondelete="RESTRICT"), unique=True
    )
    matric_normalized: Mapped[str] = mapped_column(String(40))
    status: Mapped[EntitlementStatus] = mapped_column(
        Enum(EntitlementStatus, name="entitlement_status")
    )
    # Time of eligibility — not of voting.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
