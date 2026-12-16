import uuid
from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError, conflict, not_found
from app.core.matric import compile_matric_pattern
from app.core.schemas import Page, contains_pattern
from app.modules.audit import service as audit
from app.modules.audit.service import AuditActor
from app.modules.auth import service as auth_service
from app.modules.departments.models import Department
from app.modules.departments.schemas import (
    MAX_EXTRA_CODES,
    AccountOut,
    DepartmentCodesUpdate,
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
)
from app.modules.elections.models import Election
from app.modules.elections.service import LIVE_STATUSES
from app.modules.settings import service as settings_service
from app.modules.users.models import User, UserRole, UserSession

_UNIQUE_VIOLATIONS = {
    "uq_departments_code": ("DEPARTMENT_CODE_TAKEN", "A department with this code already exists."),
    "uq_departments_lower_name": (
        "DEPARTMENT_NAME_TAKEN",
        "A department with this name already exists.",
    ),
    "uq_users_username": ("USERNAME_TAKEN", "This username is already in use."),
}


def _raise_for_integrity(exc: IntegrityError) -> None:
    constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
    if constraint in _UNIQUE_VIOLATIONS:
        raise conflict(*_UNIQUE_VIOLATIONS[constraint]) from exc
    raise exc


def _now() -> datetime:
    return datetime.now(UTC)


def effective_matric_pattern(department: Department, default: str) -> str:
    """`default` is the platform default (app.modules.settings.service)."""
    return department.matric_pattern or default


# ---------------------------------------------------------------------------
# Reads
# ---------------------------------------------------------------------------


def get_department(
    db: Session, department_id: uuid.UUID, *, for_update: bool = False
) -> Department:
    stmt = select(Department).where(Department.id == department_id)
    if for_update:
        stmt = stmt.with_for_update()
    department = db.scalar(stmt)
    if department is None:
        raise not_found("Department")
    return department


def get_account(db: Session, department_id: uuid.UUID, *, for_update: bool = False) -> User:
    stmt = select(User).where(
        User.department_id == department_id, User.role == UserRole.DEPARTMENT_ELCOM
    )
    if for_update:
        stmt = stmt.with_for_update(of=User)
    account = db.scalar(stmt)
    if account is None:
        raise not_found("Department account")
    return account


def _active_session_counts(db: Session, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not user_ids:
        return {}
    rows = db.execute(
        select(UserSession.user_id, func.count())
        .where(
            UserSession.user_id.in_(user_ids),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > _now(),
        )
        .group_by(UserSession.user_id)
    )
    return {user_id: count for user_id, count in rows}


def _account_out(account: User, active_sessions: int) -> AccountOut:
    return AccountOut(
        id=account.id,
        username=account.username,
        is_active=account.is_active,
        has_password=account.password_hash is not None,
        is_locked=account.locked_until is not None and account.locked_until > _now(),
        last_login_at=account.last_login_at,
        active_sessions=active_sessions,
    )


def _department_outs(db: Session, departments: list[Department]) -> list[DepartmentOut]:
    accounts = {
        a.department_id: a
        for a in db.scalars(
            select(User).where(
                User.department_id.in_([d.id for d in departments]),
                User.role == UserRole.DEPARTMENT_ELCOM,
            )
        )
    }
    sessions = _active_session_counts(db, [a.id for a in accounts.values()])
    result = []
    default_pattern = settings_service.default_matric_pattern(db)
    for d in departments:
        account = accounts.get(d.id)
        result.append(
            DepartmentOut(
                id=d.id,
                name=d.name,
                code=d.code,
                extra_codes=list(d.extra_codes),
                management_name=d.management_name,
                matric_pattern=d.matric_pattern,
                effective_matric_pattern=effective_matric_pattern(d, default_pattern),
                is_active=d.is_active,
                created_at=d.created_at,
                updated_at=d.updated_at,
                account=_account_out(account, sessions.get(account.id, 0)) if account else None,
            )
        )
    return result


def department_out(db: Session, department: Department) -> DepartmentOut:
    return _department_outs(db, [department])[0]


def list_departments(
    db: Session, *, q: str | None, is_active: bool | None, page: int, page_size: int
) -> Page[DepartmentOut]:
    stmt = select(Department)
    if q:
        like = contains_pattern(q)
        stmt = stmt.where(
            or_(
                Department.name.ilike(like, escape="\\"),
                Department.code.ilike(like, escape="\\"),
                Department.management_name.ilike(like, escape="\\"),
            )
        )
    if is_active is not None:
        stmt = stmt.where(Department.is_active.is_(is_active))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    departments = list(
        db.scalars(stmt.order_by(Department.code).offset((page - 1) * page_size).limit(page_size))
    )
    return Page(
        items=_department_outs(db, departments), total=total, page=page, page_size=page_size
    )


# ---------------------------------------------------------------------------
# Writes (System Admin)
# ---------------------------------------------------------------------------


def create_department(
    db: Session, actor: AuditActor, data: DepartmentCreate
) -> tuple[Department, str, datetime]:
    """Create a department and its single management (ELCOM) account.

    The account has no password; the returned one-time setup link lets the
    department set its own, so the System Admin never knows it.
    """
    if data.matric_pattern is not None:
        compile_matric_pattern(data.matric_pattern)
    if db.scalar(select(Department.id).where(Department.code == data.code)):
        raise conflict(*_UNIQUE_VIOLATIONS["uq_departments_code"])
    if db.scalar(select(Department.id).where(func.lower(Department.name) == data.name.lower())):
        raise conflict(*_UNIQUE_VIOLATIONS["uq_departments_lower_name"])
    if db.scalar(select(User.id).where(User.username == data.username)):
        raise conflict(*_UNIQUE_VIOLATIONS["uq_users_username"])

    department = Department(
        name=data.name,
        code=data.code,
        management_name=data.management_name,
        matric_pattern=data.matric_pattern,
    )
    db.add(department)
    try:
        db.flush()
        account = User(
            username=data.username,
            password_hash=None,
            role=UserRole.DEPARTMENT_ELCOM,
            department_id=department.id,
        )
        db.add(account)
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        _raise_for_integrity(exc)

    token, expires_at = auth_service.issue_reset_token(
        db, account, purpose="SETUP", created_by=actor.user_id
    )
    audit.record(
        db,
        actor,
        "department.created",
        department_id=department.id,
        target_type="department",
        target_id=department.id,
        meta={
            "name": department.name,
            "code": department.code,
            "management_name": department.management_name,
            "matric_pattern": department.matric_pattern,
        },
    )
    audit.record(
        db,
        actor,
        "account.created",
        department_id=department.id,
        target_type="user",
        target_id=account.id,
        meta={"username": account.username, "setup_link_expires_at": expires_at.isoformat()},
    )
    db.commit()
    return department, token, expires_at


def update_department(
    db: Session, actor: AuditActor, department_id: uuid.UUID, data: DepartmentUpdate
) -> Department:
    department = get_department(db, department_id, for_update=True)
    changes: dict[str, dict[str, str | None]] = {}
    for field in sorted(data.model_fields_set):
        new_value = getattr(data, field)
        old_value = getattr(department, field)
        if new_value == old_value:
            continue
        if field == "matric_pattern":
            if new_value is not None:
                compile_matric_pattern(new_value)
            _refuse_if_live_elections_use_pattern(db, department)
        if field == "code" and db.scalar(
            select(Department.id).where(
                Department.code == new_value, Department.id != department.id
            )
        ):
            raise conflict(*_UNIQUE_VIOLATIONS["uq_departments_code"])
        if field == "name" and db.scalar(
            select(Department.id).where(
                func.lower(Department.name) == new_value.lower(), Department.id != department.id
            )
        ):
            raise conflict(*_UNIQUE_VIOLATIONS["uq_departments_lower_name"])
        changes[field] = {"before": old_value, "after": new_value}
        setattr(department, field, new_value)
        if field == "code" and new_value in department.extra_codes:
            # The new code is now the department's own; it is no longer "extra".
            department.extra_codes = [c for c in department.extra_codes if c != new_value]

    if not changes:
        return department
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        _raise_for_integrity(exc)

    if "code" in changes:
        # Recorded separately because it is the most consequential change: it
        # alters which matric numbers future elections accept.
        audit.record(
            db,
            actor,
            "department.code_changed",
            department_id=department.id,
            target_type="department",
            target_id=department.id,
            meta=changes["code"],
        )
    audit.record(
        db,
        actor,
        "department.updated",
        department_id=department.id,
        target_type="department",
        target_id=department.id,
        meta={"changes": changes},
    )
    db.commit()
    return department


def update_extra_codes(
    db: Session, actor: AuditActor, department_id: uuid.UUID, data: DepartmentCodesUpdate
) -> Department:
    """The ELCOM's list of extra matric codes. New elections start with them."""
    department = get_department(db, department_id, for_update=True)
    codes = [c for c in dict.fromkeys(data.extra_codes) if c != department.code]
    if len(codes) > MAX_EXTRA_CODES:
        raise AppError(
            422, "EXTRA_CODES_INVALID", f"You can add at most {MAX_EXTRA_CODES} extra codes."
        )
    taken = db.scalar(
        select(Department.code)
        .where(Department.code.in_(codes), Department.id != department.id)
        .order_by(Department.code)
        .limit(1)
    )
    if taken:
        raise conflict(
            "CODE_BELONGS_TO_OTHER_DEPARTMENT",
            f"{taken} is another department's code, so it cannot be added here.",
        )
    before = list(department.extra_codes)
    if codes == before:
        return department
    department.extra_codes = codes
    db.flush()
    audit.record(
        db,
        actor,
        "department.extra_codes_changed",
        department_id=department.id,
        target_type="department",
        target_id=department.id,
        meta={"before": before, "after": codes},
    )
    db.commit()
    return department


def _refuse_if_live_elections_use_pattern(db: Session, department: Department) -> None:
    """Changing the format mid-election would change who can register or vote."""
    if db.scalar(
        select(Election.id).where(
            Election.department_id == department.id,
            Election.status.in_(LIVE_STATUSES),
            Election.matric_pattern.is_(None),
        )
    ):
        raise AppError(
            409,
            "DEPARTMENT_HAS_LIVE_ELECTION",
            "This department has a scheduled or open election that uses its matric format."
            " Change the format after that election has closed.",
        )


def set_department_active(
    db: Session, actor: AuditActor, department_id: uuid.UUID, *, active: bool
) -> Department:
    department = get_department(db, department_id, for_update=True)
    if department.is_active == active:
        return department
    if not active and db.scalar(
        select(Election.id).where(
            Election.department_id == department.id, Election.status.in_(LIVE_STATUSES)
        )
    ):
        raise AppError(
            409,
            "DEPARTMENT_HAS_LIVE_ELECTION",
            "This department has a scheduled or open election. Cancel it before deactivating.",
        )
    department.is_active = active
    revoked = 0
    if not active:
        revoked = auth_service.revoke_sessions(db, get_account(db, department.id).id)
    audit.record(
        db,
        actor,
        "department.activated" if active else "department.deactivated",
        department_id=department.id,
        target_type="department",
        target_id=department.id,
        meta={"sessions_revoked": revoked} if not active else {},
    )
    db.commit()
    return department


def issue_account_reset(
    db: Session, actor: AuditActor, department_id: uuid.UUID
) -> tuple[str, str, datetime]:
    """Admin-initiated reset (D10).

    The old password stops working immediately and every session is revoked,
    so a reset also works as an emergency lock-out of a compromised account.
    """
    get_department(db, department_id)
    account = get_account(db, department_id, for_update=True)
    purpose = "SETUP" if account.password_hash is None else "RESET"
    # A reset is also the recovery path for a lost authenticator phone.
    totp_cleared = account.totp_secret_enc is not None
    auth_service.clear_totp(account)
    account.password_hash = None
    account.failed_login_count = 0
    account.locked_until = None
    revoked = auth_service.revoke_sessions(db, account.id)
    token, expires_at = auth_service.issue_reset_token(
        db, account, purpose=purpose, created_by=actor.user_id
    )
    audit.record(
        db,
        actor,
        "account.password_reset_issued",
        department_id=department_id,
        target_type="user",
        target_id=account.id,
        meta={
            "purpose": purpose,
            "sessions_revoked": revoked,
            "two_factor_cleared": totp_cleared,
            "expires_at": expires_at.isoformat(),
        },
    )
    db.commit()
    return token, purpose, expires_at


def set_account_active(
    db: Session, actor: AuditActor, department_id: uuid.UUID, *, active: bool
) -> User:
    get_department(db, department_id)
    account = get_account(db, department_id, for_update=True)
    if account.is_active == active:
        return account
    account.is_active = active
    revoked = 0 if active else auth_service.revoke_sessions(db, account.id)
    audit.record(
        db,
        actor,
        "account.enabled" if active else "account.disabled",
        department_id=department_id,
        target_type="user",
        target_id=account.id,
        meta={} if active else {"sessions_revoked": revoked},
    )
    db.commit()
    return account


def revoke_account_sessions(db: Session, actor: AuditActor, department_id: uuid.UUID) -> int:
    get_department(db, department_id)
    account = get_account(db, department_id)
    revoked = auth_service.revoke_sessions(db, account.id)
    audit.record(
        db,
        actor,
        "account.sessions_revoked",
        department_id=department_id,
        target_type="user",
        target_id=account.id,
        meta={"sessions_revoked": revoked},
    )
    db.commit()
    return revoked
