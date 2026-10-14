"""Identity-free voting statistics."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Enum, ForeignKey, Identity, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class RejectionReason(enum.StrEnum):
    NOT_OPEN = "NOT_OPEN"
    WRONG_DEPARTMENT = "WRONG_DEPARTMENT"
    BAD_MATRIC_FORMAT = "BAD_MATRIC_FORMAT"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    BAD_CODE = "BAD_CODE"
    ALREADY_VOTED = "ALREADY_VOTED"
    INVALID_BALLOT = "INVALID_BALLOT"
    SESSION_EXPIRED = "SESSION_EXPIRED"


class VoteRejectionEvent(Base):
    """A refused check-in or ballot. No matric, no IP, no session — just why."""

    __tablename__ = "vote_rejection_events"
    __table_args__ = (Index("ix_vote_rejection_events_election_id", "election_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    election_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("elections.id", ondelete="RESTRICT"))
    reason: Mapped[RejectionReason] = mapped_column(
        Enum(RejectionReason, name="vote_rejection_reason")
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TurnoutSnapshot(Base):
    """Periodic turnout sample (every few minutes while voting is open). This
    gives a turnout timeline without storing when any individual voted."""

    __tablename__ = "turnout_snapshots"
    __table_args__ = (Index("ix_turnout_snapshots_election_taken", "election_id", "taken_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    election_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("elections.id", ondelete="RESTRICT"))
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    eligible_count: Mapped[int | None]
    voted_count: Mapped[int]
