"""Authentication and authorization dependencies.

The department a DEPARTMENT_ELCOM account may act on comes from the server-side
session (Principal.department_id), never from the request. Routers mount
require_admin / require_elcom at router level so no endpoint can be added
without an authorization check.
"""

import contextlib
import hmac
import ipaddress
import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError, forbidden
from app.core.security import csrf_token_valid
from app.modules.audit.models import AuditActorType
from app.modules.audit.service import AuditActor
from app.modules.auth import service as auth_service
from app.modules.users.models import UserRole

SESSION_COOKIE = "mv_session"
CSRF_COOKIE = "mv_csrf"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    username: str
    role: UserRole
    department_id: uuid.UUID | None
    session_id: uuid.UUID
    # D11: a System Admin without two-factor sign-in may only reach /auth/*
    # (to turn it on) while it is required.
    totp_enrollment_pending: bool = False

    @property
    def is_admin(self) -> bool:
        return self.role == UserRole.SYSTEM_ADMIN

    @property
    def own_department_id(self) -> uuid.UUID:
        """The department a DEPARTMENT_ELCOM account acts on. Always use this,
        never a department id taken from the request."""
        if self.role != UserRole.DEPARTMENT_ELCOM or self.department_id is None:
            raise forbidden()
        return self.department_id


def get_principal(request: Request, db: Annotated[Session, Depends(get_db)]) -> Principal:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise AppError(401, "NOT_AUTHENTICATED", "Please sign in.")

    session = auth_service.resolve_session(db, token)

    if request.method not in SAFE_METHODS and not csrf_token_valid(
        session.id, request.headers.get(CSRF_HEADER)
    ):
        raise AppError(403, "CSRF_FAILED", "Security check failed. Reload the page and retry.")

    user = session.user
    return Principal(
        user_id=user.id,
        username=user.username,
        role=user.role,
        department_id=user.department_id,
        session_id=session.id,
        totp_enrollment_pending=(
            auth_service.totp_required_for(user) and user.totp_secret_enc is None
        ),
    )


def require_admin(principal: Annotated[Principal, Depends(get_principal)]) -> Principal:
    if principal.role != UserRole.SYSTEM_ADMIN:
        raise forbidden()
    if principal.totp_enrollment_pending:
        raise AppError(
            403,
            "TOTP_ENROLLMENT_REQUIRED",
            "Turn on two-factor sign-in (Profile & security) before using the admin area.",
        )
    return principal


def require_elcom(principal: Annotated[Principal, Depends(get_principal)]) -> Principal:
    if principal.role != UserRole.DEPARTMENT_ELCOM or principal.department_id is None:
        raise forbidden()
    return principal


CLIENT_IP_HEADER = "x-mv-client-ip"
PROXY_SECRET_HEADER = "x-mv-proxy-secret"  # noqa: S105 (a header name)


def client_ip(request: Request) -> str | None:
    # Frontend on another host (Cloudflare): its proxy sends the visitor's IP with
    # the shared secret. Without a matching secret the header is ignored, so a
    # caller cannot pick their own IP to dodge rate limits.
    secret = get_settings().proxy_secret
    if secret:
        sent = request.headers.get(PROXY_SECRET_HEADER, "")
        if hmac.compare_digest(sent.encode(), secret.encode()):
            forwarded = request.headers.get(CLIENT_IP_HEADER, "").strip()
            with contextlib.suppress(ValueError):
                return str(ipaddress.ip_address(forwarded))
    # Behind Nginx, uvicorn's --proxy-headers (restricted to the proxy's address
    # via --forwarded-allow-ips) makes request.client the real client.
    return request.client.host if request.client else None


def request_id(request: Request) -> uuid.UUID | None:
    return getattr(request.state, "request_id", None)


def get_audit_actor(
    request: Request, principal: Annotated[Principal, Depends(get_principal)]
) -> AuditActor:
    return AuditActor(
        actor_type=AuditActorType(principal.role.value),
        user_id=principal.user_id,
        session_id=principal.session_id,
        ip=client_ip(request),
        request_id=request_id(request),
    )


DbSession = Annotated[Session, Depends(get_db)]
CurrentPrincipal = Annotated[Principal, Depends(get_principal)]
AdminPrincipal = Annotated[Principal, Depends(require_admin)]
ElcomPrincipal = Annotated[Principal, Depends(require_elcom)]
Actor = Annotated[AuditActor, Depends(get_audit_actor)]
