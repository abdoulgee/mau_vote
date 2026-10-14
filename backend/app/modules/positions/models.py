import enum
import uuid

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin


class UnopposedRule(enum.StrEnum):
    # D5: a lone candidate faces a YES/NO vote rather than being elected unopposed.
    YES_NO = "YES_NO"
    AUTO_ELECT = "AUTO_ELECT"


class Position(TimestampMixin, Base):
    """An office on one election's ballot (e.g. President).

    Positions are election-scoped (D2) and frozen once the election leaves
    DRAFT; a database trigger enforces this as well as the service layer.
    """

    __tablename__ = "positions"
    __table_args__ = (
        # Target of composite foreign keys from candidates (and ballot choices
        # in Phase 4): guarantees a child row belongs to the same election.
        UniqueConstraint("id", "election_id"),
        Index(
            "uq_positions_election_lower_title",
            "election_id",
            func.lower(text("title")),
            unique=True,
        ),
        CheckConstraint("max_selections BETWEEN 1 AND 20", name="max_selections_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    election_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("elections.id", ondelete="RESTRICT"), index=True
    )
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    display_order: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    max_selections: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"))
    allow_abstain: Mapped[bool] = mapped_column(server_default=text("true"))
    unopposed_rule: Mapped[UnopposedRule] = mapped_column(
        Enum(UnopposedRule, name="unopposed_rule"),
        default=UnopposedRule.YES_NO,
        server_default=text("'YES_NO'"),
    )
