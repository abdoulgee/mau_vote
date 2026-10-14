import hashlib
import ipaddress
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.schemas import Page
from app.modules.audit.models import AuditActorType, AuditLog
from app.modules.audit.schemas import AuditLogOut
from app.modules.departments.models import Department
from app.modules.users.models import User

GENESIS_HASH = "0" * 64
# Arbitrary constant key for pg_advisory_xact_lock: serializes audit inserts so
# every row links to the row committed immediately before it.
_AUDIT_CHAIN_LOCK_KEY = 0x4D5641554454


@dataclass(frozen=True)
class AuditActor:
    actor_type: AuditActorType
    user_id: uuid.UUID | None = None
    session_id: uuid.UUID | None = None
    ip: str | None = None
    request_id: uuid.UUID | None = None


SYSTEM_ACTOR = AuditActor(AuditActorType.SYSTEM)


def clean_ip(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return None


def _json_ready(meta: dict[str, Any] | None) -> dict[str, Any]:
    # Round-trip through JSON so what we hash is exactly what JSONB stores.
    return json.loads(json.dumps(meta or {}, default=str))


def _opt(value: Any) -> str | None:
    return None if value is None else str(value)


def _hash_entry(prev_hash: str, entry: AuditLog) -> str:
    fields = {
        "occurred_at": entry.occurred_at.astimezone(UTC).isoformat(),
        "actor_type": str(entry.actor_type),
        "actor_user_id": _opt(entry.actor_user_id),
        "actor_session_id": _opt(entry.actor_session_id),
        "ip_address": _opt(entry.ip_address),
        "department_id": _opt(entry.department_id),
        "election_id": _opt(entry.election_id),
        "action": entry.action,
        "target_type": entry.target_type,
        "target_id": entry.target_id,
        "metadata": entry.meta,
        "request_id": _opt(entry.request_id),
    }
    canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256((prev_hash + canonical).encode()).hexdigest()


def record(
    db: Session,
    actor: AuditActor,
    action: str,
    *,
    department_id: uuid.UUID | None = None,
    election_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: uuid.UUID | str | None = None,
    meta: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an audit entry inside the caller's transaction.

    Call this in the same transaction as the change it describes, so the change
    and its audit row commit or roll back together.
    """
    db.execute(select(func.pg_advisory_xact_lock(_AUDIT_CHAIN_LOCK_KEY)))
    prev_hash = (
        db.scalar(select(AuditLog.hash).order_by(AuditLog.id.desc()).limit(1)) or GENESIS_HASH
    )
    entry = AuditLog(
        occurred_at=datetime.now(UTC),
        actor_type=actor.actor_type,
        actor_user_id=actor.user_id,
        actor_session_id=actor.session_id,
        ip_address=clean_ip(actor.ip),
        department_id=department_id,
        election_id=election_id,
        action=action,
        target_type=target_type,
        target_id=_opt(target_id),
        meta=_json_ready(meta),
        request_id=actor.request_id,
        prev_hash=prev_hash,
    )
    entry.hash = _hash_entry(prev_hash, entry)
    db.add(entry)
    db.flush()
    return entry


@dataclass(frozen=True)
class ChainVerification:
    ok: bool
    checked: int
    first_broken_id: int | None


def verify_chain(db: Session) -> ChainVerification:
    """Recompute every hash in order.

    Detects edited, inserted or removed rows anywhere except at the very end
    of the log: deleting the newest rows leaves a valid shorter chain. Phase 6
    adds periodic off-site anchoring of the latest hash to close that gap.
    """
    prev_hash = GENESIS_HASH
    checked = 0
    for entry in db.scalars(select(AuditLog).order_by(AuditLog.id)).yield_per(500):
        if entry.prev_hash != prev_hash or entry.hash != _hash_entry(prev_hash, entry):
            return ChainVerification(ok=False, checked=checked, first_broken_id=entry.id)
        prev_hash = entry.hash
        checked += 1
    return ChainVerification(ok=True, checked=checked, first_broken_id=None)


# ---------------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------------

# Rows of (entry, actor username, department code); the joins are outer, so the
# last two may be NULL.
LogQuery = Select[AuditLog, str, str]


def build_log_query(
    *,
    department_id: uuid.UUID | None,
    action: str | None,
    actor_user_id: uuid.UUID | None,
    date_from: datetime | None,
    date_to: datetime | None,
    election_id: uuid.UUID | None = None,
) -> LogQuery:
    stmt = (
        select(AuditLog, User.username, Department.code)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .outerjoin(Department, Department.id == AuditLog.department_id)
    )
    if department_id is not None:
        stmt = stmt.where(AuditLog.department_id == department_id)
    if election_id is not None:
        stmt = stmt.where(AuditLog.election_id == election_id)
    if action:
        stmt = stmt.where(AuditLog.action.startswith(action, autoescape=True))
    if actor_user_id is not None:
        stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
    if date_from is not None:
        stmt = stmt.where(AuditLog.occurred_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(AuditLog.occurred_at < date_to)
    return stmt


def page_logs(
    db: Session, stmt: LogQuery, page: int, page_size: int, *, hide_ip: bool = False
) -> Page[AuditLogOut]:
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.execute(
        stmt.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)
    )
    items = [
        AuditLogOut(
            id=entry.id,
            occurred_at=entry.occurred_at,
            actor_type=entry.actor_type,
            actor_user_id=entry.actor_user_id,
            actor_username=username,
            actor_session_id=entry.actor_session_id,
            ip_address=None if hide_ip or entry.ip_address is None else str(entry.ip_address),
            department_id=entry.department_id,
            department_code=code,
            election_id=entry.election_id,
            action=entry.action,
            target_type=entry.target_type,
            target_id=entry.target_id,
            metadata=entry.meta,
            hash=entry.hash,
        )
        for entry, username, code in rows
    ]
    return Page(items=items, total=total, page=page, page_size=page_size)
