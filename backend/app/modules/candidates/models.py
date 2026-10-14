import uuid

from sqlalchemy import (
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin


class Candidate(TimestampMixin, Base):
    __tablename__ = "candidates"
    __table_args__ = (
        # The composite key makes the database itself refuse a candidate whose
        # position belongs to a different election.
        ForeignKeyConstraint(
            ["position_id", "election_id"],
            ["positions.id", "positions.election_id"],
            name="fk_candidates_position_election",
            ondelete="RESTRICT",
        ),
        # Target for ballot choices (Phase 4): candidate must match the position.
        UniqueConstraint("id", "position_id"),
        # A student may stand for only one position per election.
        Index(
            "uq_candidates_election_matric",
            "election_id",
            "matric_normalized",
            unique=True,
            postgresql_where=text("matric_normalized IS NOT NULL"),
        ),
        Index("ix_candidates_position_id", "position_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    election_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("elections.id", ondelete="RESTRICT"))
    position_id: Mapped[uuid.UUID]
    full_name: Mapped[str] = mapped_column(Text)
    # Optional name shown on the ballot, e.g. a popular nickname.
    ballot_name: Mapped[str | None] = mapped_column(Text)
    matric_normalized: Mapped[str | None] = mapped_column(String(40))
    level: Mapped[str | None] = mapped_column(String(10))
    # Relative to settings.media_root, e.g. "candidates/3f2a….webp".
    photo_path: Mapped[str | None] = mapped_column(Text)
    manifesto: Mapped[str | None] = mapped_column(Text)
    display_order: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
