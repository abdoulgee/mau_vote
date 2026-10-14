import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin


class ElectionStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    SCHEDULED = "SCHEDULED"
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    RESULTS_PENDING = "RESULTS_PENDING"
    RESULTS_VERIFIED = "RESULTS_VERIFIED"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"
    CANCELLED = "CANCELLED"


class VotingMode(enum.StrEnum):
    REGISTRY = "REGISTRY"
    OPEN = "OPEN"


class Election(TimestampMixin, Base):
    """An election belongs to exactly one department.

    `status` is changed only by app.modules.elections.lifecycle; it is never
    accepted from a request body.
    """

    __tablename__ = "elections"
    __table_args__ = (
        CheckConstraint("closes_at > opens_at", name="window_order"),
        CheckConstraint("year BETWEEN 2000 AND 2100", name="year_range"),
        Index("ix_elections_department_id_year", "department_id", "year"),
        Index("ix_elections_status_opens_at", "status", "opens_at"),
        Index("ix_elections_status_closes_at", "status", "closes_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    # Always taken from the authenticated principal, never from the client.
    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT")
    )
    # Snapshot of the department code at creation: a later code change by the
    # System Admin must not change which matric numbers this election accepts.
    department_code: Mapped[str] = mapped_column(String(10))
    accepted_codes: Mapped[list[str]] = mapped_column(ARRAY(String(10)))
    # NULL means "use the department's pattern" (which may itself be the default).
    matric_pattern: Mapped[str | None] = mapped_column(Text)

    title: Mapped[str] = mapped_column(Text)
    year: Mapped[int] = mapped_column(SmallInteger)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    description: Mapped[str | None] = mapped_column(Text)

    voting_mode: Mapped[VotingMode | None] = mapped_column(Enum(VotingMode, name="voting_mode"))
    # When the ELCOM acknowledged the OPEN-mode limitation warning.
    open_mode_ack_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    status: Mapped[ElectionStatus] = mapped_column(
        Enum(ElectionStatus, name="election_status"),
        default=ElectionStatus.DRAFT,
        server_default=text("'DRAFT'"),
    )
    opens_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set by mv_seal_election() after voting closes (ballot order scrubbed).
    sealed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # D12 retention: contact/custom answers removed, then identities anonymised.
    pii_purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    identities_purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    close_reason: Mapped[str | None] = mapped_column(Text)
    cancel_reason: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # Incremented by SQLAlchemy on every UPDATE; clients send it back as
    # If-Match to avoid overwriting someone else's edit on the shared account.
    version: Mapped[int] = mapped_column(server_default=text("1"))

    __mapper_args__ = {"version_id_col": version}
