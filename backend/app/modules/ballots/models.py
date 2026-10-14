"""Ballots: what was chosen — never who chose it (docs/ARCHITECTURE.md §10).

There is deliberately no column linking a ballot to a voter, entitlement,
session or IP, and no timestamp of any kind; ids are random UUIDv4. The app
database role may only INSERT and SELECT these tables, and triggers reject
inserts unless the election is OPEN and reject every UPDATE/DELETE.
"""

import enum
import uuid

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class ChoiceKind(enum.StrEnum):
    CANDIDATE = "CANDIDATE"  # a vote for a candidate (also "YES" for an unopposed one)
    ABSTAIN = "ABSTAIN"  # the voter skipped this position (if allowed)
    NO = "NO"  # a vote against an unopposed candidate (D5)


class Ballot(Base):
    __tablename__ = "ballots"
    __table_args__ = (UniqueConstraint("id", "election_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    election_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("elections.id", ondelete="RESTRICT"), index=True
    )


class BallotChoice(Base):
    __tablename__ = "ballot_choices"
    __table_args__ = (
        # Composite keys: the database itself refuses a choice whose position or
        # candidate belongs to another election, or a candidate of another position.
        ForeignKeyConstraint(
            ["ballot_id", "election_id"],
            ["ballots.id", "ballots.election_id"],
            name="fk_ballot_choices_ballot_election",
        ),
        ForeignKeyConstraint(
            ["position_id", "election_id"],
            ["positions.id", "positions.election_id"],
            name="fk_ballot_choices_position_election",
        ),
        ForeignKeyConstraint(
            ["candidate_id", "position_id"],
            ["candidates.id", "candidates.position_id"],
            name="fk_ballot_choices_candidate_position",
        ),
        CheckConstraint("(kind = 'ABSTAIN') = (candidate_id IS NULL)", name="kind_candidate"),
        UniqueConstraint(
            "ballot_id",
            "position_id",
            "candidate_id",
            name="uq_ballot_choices_ballot_position_candidate",
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_ballot_choices_election_position", "election_id", "position_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    ballot_id: Mapped[uuid.UUID]
    election_id: Mapped[uuid.UUID]
    position_id: Mapped[uuid.UUID]
    candidate_id: Mapped[uuid.UUID | None]
    kind: Mapped[ChoiceKind] = mapped_column(Enum(ChoiceKind, name="ballot_choice_kind"))
