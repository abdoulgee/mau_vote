import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CHAR, BigInteger, DateTime, Enum, Identity, Index, String, Text, text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class AuditActorType(enum.StrEnum):
    SYSTEM_ADMIN = "SYSTEM_ADMIN"
    DEPARTMENT_ELCOM = "DEPARTMENT_ELCOM"
    SYSTEM = "SYSTEM"


class AuditLog(Base):
    """Append-only, hash-chained record of administrative actions.

    Append-only is enforced twice: the app DB role has only INSERT/SELECT, and
    a trigger rejects UPDATE/DELETE for every role. Each row's hash covers the
    previous row's hash, so editing or removing a row breaks the chain.

    Must never contain ballot choices, voting codes, passwords or tokens.
    Voters never produce audit rows.
    """

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_department_occurred", "department_id", "occurred_at"),
        Index("ix_audit_logs_action", "action"),
        Index("ix_audit_logs_actor_user_id", "actor_user_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor_type: Mapped[AuditActorType] = mapped_column(
        Enum(AuditActorType, name="audit_actor_type")
    )
    # No foreign keys on purpose: the audit trail must not constrain, or be
    # constrained by, the lifecycle of the rows it describes.
    actor_user_id: Mapped[uuid.UUID | None]
    actor_session_id: Mapped[uuid.UUID | None]
    ip_address: Mapped[str | None] = mapped_column(INET)
    department_id: Mapped[uuid.UUID | None]
    election_id: Mapped[uuid.UUID | None]
    action: Mapped[str] = mapped_column(String(80))
    target_type: Mapped[str | None] = mapped_column(String(40))
    target_id: Mapped[str | None] = mapped_column(Text)
    meta: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, server_default=text("'{}'::jsonb")
    )
    request_id: Mapped[uuid.UUID | None]
    prev_hash: Mapped[str] = mapped_column(CHAR(64))
    hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
