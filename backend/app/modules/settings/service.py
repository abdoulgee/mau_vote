"""Platform settings the System Admin can change at runtime (§6.18).

Only settings that are safe to change from the UI live here. Secrets, rate
limits and anything the production validator checks stay in the environment.
Every change is audited with its before and after values.
"""

from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.matric import DEFAULT_MATRIC_PATTERN, compile_matric_pattern
from app.modules.audit import service as audit
from app.modules.audit.service import AuditActor
from app.modules.departments.models import Department
from app.modules.elections.models import Election, ElectionStatus
from app.modules.settings.models import SystemSetting
from app.modules.settings.schemas import SettingsOut, SettingsUpdate

DEFAULT_MATRIC_PATTERN_KEY = "default_matric_pattern"
PII_RETENTION_KEY = "pii_retention_days"
IDENTITY_RETENTION_KEY = "identity_retention_days"
_LOCK_ID = 0x4D56_5345  # serialises concurrent edits by two admins
_LIVE = (ElectionStatus.SCHEDULED, ElectionStatus.OPEN)


def _stored(db: Session) -> dict[str, Any]:
    return {row.key: row.value for row in db.scalars(select(SystemSetting))}


def default_matric_pattern(db: Session) -> str:
    """The matric format used when neither the election nor the department sets one."""
    value = db.scalar(
        select(SystemSetting.value).where(SystemSetting.key == DEFAULT_MATRIC_PATTERN_KEY)
    )
    return value or DEFAULT_MATRIC_PATTERN


def read(db: Session) -> SettingsOut:
    stored = _stored(db)
    env = get_settings()
    return SettingsOut(
        default_matric_pattern=stored.get(DEFAULT_MATRIC_PATTERN_KEY) or DEFAULT_MATRIC_PATTERN,
        default_matric_pattern_is_builtin=DEFAULT_MATRIC_PATTERN_KEY not in stored,
        builtin_matric_pattern=DEFAULT_MATRIC_PATTERN,
        pii_retention_days=stored.get(PII_RETENTION_KEY, env.pii_retention_days),
        identity_retention_days=stored.get(IDENTITY_RETENTION_KEY, env.identity_retention_days),
    )


def retention_days(db: Session) -> tuple[int, int]:
    current = read(db)
    return current.pii_retention_days, current.identity_retention_days


def _elections_using_default_pattern(db: Session) -> list[str]:
    return list(
        db.scalars(
            select(Election.title)
            .join(Department, Department.id == Election.department_id)
            .where(
                Election.status.in_(_LIVE),
                Election.matric_pattern.is_(None),
                or_(Department.matric_pattern.is_(None), Department.matric_pattern == ""),
            )
        )
    )


def update(db: Session, actor: AuditActor, data: SettingsUpdate) -> SettingsOut:
    db.execute(select(func.pg_advisory_xact_lock(_LOCK_ID)))
    before = read(db)
    changes: dict[str, dict[str, Any]] = {}
    fields = data.model_fields_set

    if "default_matric_pattern" in fields:
        new = data.default_matric_pattern or None  # empty/None = back to the built-in format
        if new is not None:
            compile_matric_pattern(new)
            if new == DEFAULT_MATRIC_PATTERN:
                new = None
        old = None if before.default_matric_pattern_is_builtin else before.default_matric_pattern
        if new != old:
            live = _elections_using_default_pattern(db)
            if live:
                raise AppError(
                    409,
                    "SETTING_IN_USE",
                    "A scheduled or open election uses the default matric format, so changing it"
                    " now would change who can vote mid-election. Wait until it has closed.",
                    {"elections": live},
                )
            _put(db, actor, DEFAULT_MATRIC_PATTERN_KEY, new)
            changes[DEFAULT_MATRIC_PATTERN_KEY] = {
                "before": before.default_matric_pattern,
                "after": new or DEFAULT_MATRIC_PATTERN,
            }

    pii = data.pii_retention_days if "pii_retention_days" in fields else None
    identity = data.identity_retention_days if "identity_retention_days" in fields else None
    new_pii = pii if pii is not None else before.pii_retention_days
    new_identity = identity if identity is not None else before.identity_retention_days
    if new_identity < new_pii:
        raise AppError(
            422,
            "INVALID_RETENTION",
            "Names and matric numbers cannot be kept for less time than contact details.",
        )
    for key, new_value, old_value in (
        (PII_RETENTION_KEY, new_pii, before.pii_retention_days),
        (IDENTITY_RETENTION_KEY, new_identity, before.identity_retention_days),
    ):
        if new_value != old_value:
            _put(db, actor, key, new_value)
            changes[key] = {"before": old_value, "after": new_value}

    if changes:
        audit.record(
            db, actor, "settings.updated", target_type="settings", meta={"changes": changes}
        )
    db.commit()
    return read(db)


def _put(db: Session, actor: AuditActor, key: str, value: Any) -> None:
    row = db.get(SystemSetting, key)
    if value is None:
        if row is not None:
            db.delete(row)
        return
    if row is None:
        db.add(SystemSetting(key=key, value=value, updated_by=actor.user_id))
    else:
        row.value = value
        row.updated_by = actor.user_id
    db.flush()
