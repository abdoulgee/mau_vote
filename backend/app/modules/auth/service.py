import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core import totp
from app.core.config import get_settings
from app.core.crypto import decrypt, encrypt
from app.core.errors import AppError, not_found
from app.core.rate_limit import enforce
from app.core.security import (
    hash_password,
    hash_token,
    new_token,
    password_needs_rehash,
    validate_new_password,
    verify_password,
)
from app.modules.audit import service as audit
from app.modules.audit.models import AuditActorType
from app.modules.audit.service import AuditActor
from app.modules.users.models import PasswordResetToken, User, UserRole, UserSession

MAX_FAILURES_BEFORE_LOCK = 5
MAX_LOCK_MINUTES = 60
# Only refresh last_seen_at once a minute to avoid a write on every request.
LAST_SEEN_RESOLUTION = timedelta(seconds=60)

INVALID_CREDENTIALS = AppError(401, "INVALID_CREDENTIALS", "Incorrect username or password.")


def _now() -> datetime:
    return datetime.now(UTC)


def _idle_timeout(role: UserRole) -> timedelta:
    s = get_settings()
    minutes = (
        s.admin_idle_timeout_minutes
        if role == UserRole.SYSTEM_ADMIN
        else s.elcom_idle_timeout_minutes
    )
    return timedelta(minutes=minutes)


def _lock_duration(failures: int) -> timedelta:
    exponent = max(failures - MAX_FAILURES_BEFORE_LOCK, 0)
    return timedelta(minutes=min(2**exponent, MAX_LOCK_MINUTES))


def summarize_user_agent(user_agent: str | None) -> str | None:
    """Coarse device label for the active-sessions list ("Chrome on Android")."""
    if not user_agent:
        return None
    browser = next(
        (
            name
            for token, name in (
                ("Edg/", "Edge"),
                ("OPR/", "Opera"),
                ("Firefox/", "Firefox"),
                ("Chrome/", "Chrome"),
                ("Safari/", "Safari"),
            )
            if token in user_agent
        ),
        "Browser",
    )
    os_name = next(
        (
            name
            for pattern, name in (
                (r"Android", "Android"),
                (r"iPhone|iPad", "iOS"),
                (r"Windows", "Windows"),
                (r"Mac OS X|Macintosh", "macOS"),
                (r"Linux", "Linux"),
            )
            if re.search(pattern, user_agent)
        ),
        "unknown OS",
    )
    return f"{browser} on {os_name}"


def lock_user(db: Session, user_id: uuid.UUID) -> User:
    # FOR UPDATE OF users: the eager-loaded department is an outer join, which
    # PostgreSQL refuses to lock.
    user = db.scalar(select(User).where(User.id == user_id).with_for_update(of=User))
    if user is None:
        raise not_found("User")
    return user


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


def create_session(db: Session, user: User, user_agent: str | None) -> tuple[UserSession, str]:
    token = new_token()
    now = _now()
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        user_agent_summary=summarize_user_agent(user_agent),
        last_seen_at=now,
        expires_at=now + timedelta(hours=get_settings().session_absolute_timeout_hours),
    )
    db.add(session)
    db.flush()
    return session, token


def resolve_session(db: Session, token: str) -> UserSession:
    """Return the live session for a cookie token, or raise 401."""
    session = db.scalar(
        select(UserSession).where(
            UserSession.token_hash == hash_token(token), UserSession.revoked_at.is_(None)
        )
    )
    if session is None:
        raise AppError(401, "NOT_AUTHENTICATED", "Please sign in.")

    now = _now()
    user = session.user
    expired = session.expires_at <= now or session.last_seen_at + _idle_timeout(user.role) <= now
    inactive = (
        not user.is_active
        or user.password_hash is None
        or (user.department is not None and not user.department.is_active)
    )
    if expired or inactive:
        session.revoked_at = now
        db.commit()
        raise AppError(401, "SESSION_EXPIRED", "Your session has ended. Please sign in again.")

    if now - session.last_seen_at >= LAST_SEEN_RESOLUTION:
        session.last_seen_at = now
        db.commit()
    return session


def revoke_sessions(
    db: Session, user_id: uuid.UUID, *, except_session_id: uuid.UUID | None = None
) -> int:
    stmt = update(UserSession).where(
        UserSession.user_id == user_id, UserSession.revoked_at.is_(None)
    )
    if except_session_id is not None:
        stmt = stmt.where(UserSession.id != except_session_id)
    result = db.execute(stmt.values(revoked_at=_now()))
    return result.rowcount or 0  # type: ignore[attr-defined]


def list_active_sessions(db: Session, user_id: uuid.UUID) -> list[UserSession]:
    return list(
        db.scalars(
            select(UserSession)
            .where(
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > _now(),
            )
            .order_by(UserSession.last_seen_at.desc())
        )
    )


def revoke_own_session(
    db: Session, actor: AuditActor, user_id: uuid.UUID, session_id: uuid.UUID
) -> None:
    session = db.scalar(
        select(UserSession).where(
            UserSession.id == session_id,
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
    )
    if session is None:
        raise not_found("Session")
    session.revoked_at = _now()
    audit.record(
        db,
        actor,
        "auth.session_revoked",
        department_id=session.user.department_id,
        target_type="session",
        target_id=session.id,
    )
    db.commit()


def logout(db: Session, session_id: uuid.UUID) -> None:
    db.execute(
        update(UserSession)
        .where(UserSession.id == session_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    db.commit()


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------


def _actor_for(user: User, ip: str | None, request_id: uuid.UUID | None) -> AuditActor:
    return AuditActor(
        actor_type=AuditActorType(user.role.value),
        user_id=user.id,
        ip=ip,
        request_id=request_id,
    )


def login(
    db: Session,
    *,
    username: str,
    password: str,
    ip: str | None,
    user_agent: str | None,
    request_id: uuid.UUID | None,
    totp_code: str | None = None,
) -> tuple[User, UserSession, str]:
    enforce(f"login:ip:{ip}", limit=30, window_seconds=60)
    enforce(f"login:user:{username.lower()}", limit=10, window_seconds=60)

    user = db.scalar(select(User).where(User.username == username).with_for_update(of=User))
    if user is None:
        verify_password(None, password)  # equalize timing with the real path
        raise INVALID_CREDENTIALS

    now = _now()
    if user.locked_until is not None and user.locked_until > now:
        verify_password(None, password)
        raise AppError(
            423,
            "ACCOUNT_LOCKED",
            "Too many failed sign-in attempts. Try again in a few minutes.",
        )

    if not verify_password(user.password_hash, password):
        _record_failure(db, user, ip, request_id, now)
        raise INVALID_CREDENTIALS

    # The password is correct, so it is safe to say *why* sign-in is refused.
    if not user.is_active:
        raise AppError(
            403, "ACCOUNT_DISABLED", "This account is disabled. Contact the system administrator."
        )
    if user.department is not None and not user.department.is_active:
        raise AppError(
            403,
            "DEPARTMENT_INACTIVE",
            "This department is deactivated. Contact the system administrator.",
        )

    if user.totp_secret_enc is not None:
        if not totp_code:
            raise AppError(
                401, "TOTP_REQUIRED", "Enter the 6-digit code from your authenticator app."
            )
        counter = totp.verify(
            decrypt(user.totp_secret_enc, context=str(user.id)),
            totp_code,
            last_counter=user.totp_last_counter,
        )
        if counter is None:
            _record_failure(db, user, ip, request_id, now)
            raise AppError(
                401, "INVALID_TOTP", "That code is not valid. Use the newest code in your app."
            )
        user.totp_last_counter = counter

    if user.password_hash and password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    session, token = create_session(db, user, user_agent)
    audit.record(
        db,
        AuditActor(
            actor_type=AuditActorType(user.role.value),
            user_id=user.id,
            session_id=session.id,
            ip=ip,
            request_id=request_id,
        ),
        "auth.login_succeeded",
        department_id=user.department_id,
        target_type="session",
        target_id=session.id,
        meta={"device": session.user_agent_summary, "two_factor": user.totp_secret_enc is not None},
    )
    db.commit()
    return user, session, token


def _record_failure(
    db: Session, user: User, ip: str | None, request_id: uuid.UUID | None, now: datetime
) -> None:
    """Count a failed password or second-factor attempt (progressive lockout)."""
    user.failed_login_count += 1
    locked = user.failed_login_count >= MAX_FAILURES_BEFORE_LOCK
    if locked:
        user.locked_until = now + _lock_duration(user.failed_login_count)
    audit.record(
        db,
        _actor_for(user, ip, request_id),
        "auth.login_failed",
        department_id=user.department_id,
        target_type="user",
        target_id=user.id,
        meta={"consecutive_failures": user.failed_login_count, "locked": locked},
    )
    db.commit()


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------


def change_password(
    db: Session,
    actor: AuditActor,
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    current_password: str,
    new_password: str,
) -> None:
    enforce(f"change-password:{user_id}", limit=5, window_seconds=900)
    user = lock_user(db, user_id)
    if not verify_password(user.password_hash, current_password):
        raise AppError(400, "INVALID_CURRENT_PASSWORD", "Your current password is incorrect.")
    if current_password == new_password:
        raise AppError(422, "PASSWORD_POLICY", "Choose a password you have not used here.")
    validate_new_password(new_password, username=user.username)

    user.password_hash = hash_password(new_password)
    user.password_changed_at = _now()
    revoked = revoke_sessions(db, user.id, except_session_id=session_id)
    audit.record(
        db,
        actor,
        "auth.password_changed",
        department_id=user.department_id,
        target_type="user",
        target_id=user.id,
        meta={"other_sessions_revoked": revoked},
    )
    db.commit()


def issue_reset_token(
    db: Session, user: User, *, purpose: str, created_by: uuid.UUID | None
) -> tuple[str, datetime]:
    """Create a one-time setup/reset link token, replacing any outstanding one."""
    db.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None)
        )
    )
    token = new_token()
    expires_at = _now() + timedelta(hours=get_settings().password_reset_ttl_hours)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(token),
            purpose=purpose,
            created_by_user_id=created_by,
            expires_at=expires_at,
        )
    )
    db.flush()
    return token, expires_at


def reset_link(token: str) -> str:
    return f"{get_settings().app_origin.rstrip('/')}/reset-password/{token}"


def complete_password_reset(
    db: Session,
    *,
    token: str,
    new_password: str,
    ip: str | None,
    request_id: uuid.UUID | None,
) -> None:
    enforce(f"reset:ip:{ip}", limit=10, window_seconds=900)
    record = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == hash_token(token))
        .with_for_update()
    )
    if record is None or record.used_at is not None or record.expires_at <= _now():
        raise AppError(
            400,
            "INVALID_RESET_TOKEN",
            "This link is invalid or has expired. Ask the system administrator for a new one.",
        )
    user = lock_user(db, record.user_id)
    if not user.is_active:
        raise AppError(
            403, "ACCOUNT_DISABLED", "This account is disabled. Contact the system administrator."
        )
    validate_new_password(new_password, username=user.username)

    now = _now()
    record.used_at = now
    user.password_hash = hash_password(new_password)
    user.password_changed_at = now
    user.failed_login_count = 0
    user.locked_until = None
    revoke_sessions(db, user.id)
    audit.record(
        db,
        _actor_for(user, ip, request_id),
        "auth.password_set" if record.purpose == "SETUP" else "auth.password_reset_completed",
        department_id=user.department_id,
        target_type="user",
        target_id=user.id,
    )
    db.commit()


# ---------------------------------------------------------------------------
# Two-factor sign-in (D11)
# ---------------------------------------------------------------------------


def totp_required_for(user: User) -> bool:
    return user.role == UserRole.SYSTEM_ADMIN and get_settings().admin_totp_required


def start_totp_setup(
    db: Session, actor: AuditActor, user_id: uuid.UUID, password: str
) -> tuple[str, str]:
    enforce(f"totp-setup:{user_id}", limit=5, window_seconds=900)
    user = lock_user(db, user_id)
    if not verify_password(user.password_hash, password):
        raise AppError(400, "INVALID_CURRENT_PASSWORD", "Your current password is incorrect.")
    if user.totp_secret_enc is not None:
        raise AppError(409, "TOTP_ALREADY_ENABLED", "Two-factor sign-in is already on.")
    secret = totp.new_secret()
    user.totp_pending_enc = encrypt(secret, context=str(user.id))
    db.commit()
    return secret, totp.provisioning_uri(secret, account=user.username)


def confirm_totp(db: Session, actor: AuditActor, user_id: uuid.UUID, code: str) -> None:
    enforce(f"totp-confirm:{user_id}", limit=10, window_seconds=900)
    user = lock_user(db, user_id)
    if user.totp_pending_enc is None:
        raise AppError(409, "TOTP_NOT_STARTED", "Start the set-up again.")
    secret = decrypt(user.totp_pending_enc, context=str(user.id))
    counter = totp.verify(secret, code, last_counter=None)
    if counter is None:
        raise AppError(
            400, "INVALID_TOTP", "That code is not valid. Check your phone's time and try again."
        )
    user.totp_secret_enc = user.totp_pending_enc
    user.totp_pending_enc = None
    user.totp_enabled_at = _now()
    user.totp_last_counter = counter
    audit.record(
        db,
        actor,
        "auth.totp_enabled",
        department_id=user.department_id,
        target_type="user",
        target_id=user.id,
    )
    db.commit()


def disable_totp(
    db: Session, actor: AuditActor, user_id: uuid.UUID, password: str, code: str
) -> None:
    enforce(f"totp-disable:{user_id}", limit=5, window_seconds=900)
    user = lock_user(db, user_id)
    if totp_required_for(user):
        raise AppError(
            409, "TOTP_REQUIRED_FOR_ROLE", "Two-factor sign-in is required for this account."
        )
    if user.totp_secret_enc is None:
        raise AppError(409, "TOTP_NOT_ENABLED", "Two-factor sign-in is not on.")
    if not verify_password(user.password_hash, password):
        raise AppError(400, "INVALID_CURRENT_PASSWORD", "Your current password is incorrect.")
    if (
        totp.verify(
            decrypt(user.totp_secret_enc, context=str(user.id)),
            code,
            last_counter=user.totp_last_counter,
        )
        is None
    ):
        raise AppError(400, "INVALID_TOTP", "That code is not valid.")
    clear_totp(user)
    audit.record(
        db,
        actor,
        "auth.totp_disabled",
        department_id=user.department_id,
        target_type="user",
        target_id=user.id,
    )
    db.commit()


def clear_totp(user: User) -> None:
    user.totp_secret_enc = None
    user.totp_pending_enc = None
    user.totp_enabled_at = None
    user.totp_last_counter = None
