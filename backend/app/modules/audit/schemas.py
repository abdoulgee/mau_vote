import uuid
from datetime import datetime
from typing import Any

from pydantic import Field

from app.core.schemas import ResponseModel
from app.modules.audit.models import AuditActorType


class AuditLogOut(ResponseModel):
    id: int
    occurred_at: datetime
    actor_type: AuditActorType
    actor_user_id: uuid.UUID | None
    actor_username: str | None
    actor_session_id: uuid.UUID | None
    ip_address: str | None
    department_id: uuid.UUID | None
    department_code: str | None
    election_id: uuid.UUID | None
    action: str
    target_type: str | None
    target_id: str | None
    metadata: dict[str, Any] = Field(default_factory=dict)
    hash: str


class ChainVerificationOut(ResponseModel):
    ok: bool
    checked: int
    first_broken_id: int | None
    # Record this somewhere off the server (e.g. print it): if the newest
    # entries were ever deleted, the chain would end before this hash.
    latest_id: int | None = None
    latest_hash: str | None = None
