import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CHAR, DateTime, Enum, ForeignKey, SmallInteger, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.modules.ballots.models import ChoiceKind


class ResultStatus(enum.StrEnum):
    DRAFT = "DRAFT"  # computed, awaiting ELCOM verification
    VERIFIED = "VERIFIED"  # re-tallied and confirmed; numbers frozen
    PUBLISHED = "PUBLISHED"  # public; immutable
    FAILED = "FAILED"  # integrity checks failed; not tallied


class ElectionResult(Base):
    __tablename__ = "election_results"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    election_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("elections.id", ondelete="RESTRICT"), unique=True
    )
    status: Mapped[ResultStatus] = mapped_column(Enum(ResultStatus, name="result_status"))
    total_ballots: Mapped[int]
    eligible_count: Mapped[int | None]
    consumed_count: Mapped[int]
    # SHA-256 over every ballot choice (sorted): proves the counted set did not
    # change between verification and publication.
    ballot_digest: Mapped[str | None] = mapped_column(CHAR(64))
    # SHA-256 of the canonical result document; shown publicly.
    result_hash: Mapped[str | None] = mapped_column(CHAR(64))
    snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    problems: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_note: Mapped[str | None] = mapped_column(Text)
    published_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ResultEntry(Base):
    __tablename__ = "result_entries"
    __table_args__ = (
        UniqueConstraint(
            "result_id",
            "position_id",
            "candidate_id",
            "kind",
            name="uq_result_entries_result_position_candidate_kind",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    result_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("election_results.id"), index=True)
    position_id: Mapped[uuid.UUID]
    candidate_id: Mapped[uuid.UUID | None]
    kind: Mapped[ChoiceKind] = mapped_column(Enum(ChoiceKind, name="ballot_choice_kind"))
    votes: Mapped[int]
    rank: Mapped[int | None] = mapped_column(SmallInteger)
    is_winner: Mapped[bool] = mapped_column(server_default=text("false"))
    is_tie: Mapped[bool] = mapped_column(server_default=text("false"))
