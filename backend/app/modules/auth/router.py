import uuid

from fastapi import APIRouter, Request, Response, status

from app.core.config import get_settings
from app.core.security import csrf_token_for
from app.modules.auth import service
from app.modules.auth.deps import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    Actor,
    CurrentPrincipal,
    DbSession,
    client_ip,
    request_id,
)
from app.modules.auth.schemas import (
    ChangePasswordRequest,
    DepartmentSummary,
    LoginRequest,
    MeResponse,
    ResetPasswordRequest,
    SessionOut,
    TotpConfirmRequest,
    TotpDisableRequest,
    TotpSetupOut,
    TotpSetupRequest,
)
from app.modules.users.models import User

router = APIRouter(prefix="/auth", tags=["auth"])


def _me(user: User) -> MeResponse:
    return MeResponse(
        id=user.id,
        username=user.username,
        role=user.role,
        department=DepartmentSummary.model_validate(user.department) if user.department else None,
        totp_enabled=user.totp_secret_enc is not None,
        totp_required=service.totp_required_for(user),
    )


def _set_auth_cookies(response: Response, token: str, session_id: uuid.UUID) -> None:
    s = get_settings()
    max_age = s.session_absolute_timeout_hours * 3600
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=max_age,
        httponly=True,
        secure=s.cookie_secure,
        samesite="strict",
        path="/",
    )
    # Readable by the frontend so it can echo it in the X-CSRF-Token header.
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token_for(session_id),
        max_age=max_age,
        httponly=False,
        secure=s.cookie_secure,
        samesite="strict",
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    s = get_settings()
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.delete_cookie(name, path="/", secure=s.cookie_secure, samesite="strict")


@router.post("/login", response_model=MeResponse)
def login(body: LoginRequest, request: Request, response: Response, db: DbSession) -> MeResponse:
    user, session, token = service.login(
        db,
        username=body.username.strip(),
        password=body.password,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
        request_id=request_id(request),
        totp_code=body.totp_code,
    )
    _set_auth_cookies(response, token, session.id)
    return _me(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(principal: CurrentPrincipal, response: Response, db: DbSession) -> None:
    service.logout(db, principal.session_id)
    _clear_auth_cookies(response)


@router.get("/me", response_model=MeResponse)
def me(principal: CurrentPrincipal, db: DbSession) -> MeResponse:
    return _me(db.get_one(User, principal.user_id))


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: ChangePasswordRequest, principal: CurrentPrincipal, actor: Actor, db: DbSession
) -> None:
    service.change_password(
        db,
        actor,
        user_id=principal.user_id,
        session_id=principal.session_id,
        current_password=body.current_password,
        new_password=body.new_password,
    )


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(body: ResetPasswordRequest, request: Request, db: DbSession) -> None:
    service.complete_password_reset(
        db,
        token=body.token,
        new_password=body.new_password,
        ip=client_ip(request),
        request_id=request_id(request),
    )


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(principal: CurrentPrincipal, db: DbSession) -> list[SessionOut]:
    return [
        SessionOut(
            id=s.id,
            device=s.user_agent_summary,
            created_at=s.created_at,
            last_seen_at=s.last_seen_at,
            expires_at=s.expires_at,
            is_current=s.id == principal.session_id,
        )
        for s in service.list_active_sessions(db, principal.user_id)
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(
    session_id: uuid.UUID, principal: CurrentPrincipal, actor: Actor, db: DbSession
) -> None:
    service.revoke_own_session(db, actor, principal.user_id, session_id)


@router.post("/totp/setup", response_model=TotpSetupOut)
def totp_setup(
    body: TotpSetupRequest,
    principal: CurrentPrincipal,
    actor: Actor,
    db: DbSession,
    response: Response,
) -> TotpSetupOut:
    response.headers["Cache-Control"] = "no-store"
    secret, uri = service.start_totp_setup(db, actor, principal.user_id, body.current_password)
    return TotpSetupOut(secret=secret, otpauth_uri=uri)


@router.post("/totp/confirm", status_code=status.HTTP_204_NO_CONTENT)
def totp_confirm(
    body: TotpConfirmRequest, principal: CurrentPrincipal, actor: Actor, db: DbSession
) -> None:
    service.confirm_totp(db, actor, principal.user_id, body.code)


@router.post("/totp/disable", status_code=status.HTTP_204_NO_CONTENT)
def totp_disable(
    body: TotpDisableRequest, principal: CurrentPrincipal, actor: Actor, db: DbSession
) -> None:
    service.disable_totp(db, actor, principal.user_id, body.current_password, body.code)
