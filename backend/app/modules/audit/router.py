import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.schemas import Page
from app.modules.audit.models import AuditLog
from app.modules.audit.schemas import AuditLogOut, ChainVerificationOut
from app.modules.audit.service import build_log_query, page_logs, verify_chain
from app.modules.auth.deps import (
    AdminPrincipal,
    DbSession,
    ElcomPrincipal,
    require_admin,
    require_elcom,
)

Pagination = tuple[int, int]


def _pagination(
    page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 50
) -> Pagination:
    return page, page_size


admin_router = APIRouter(
    prefix="/admin/audit-logs", tags=["admin: audit"], dependencies=[Depends(require_admin)]
)


@admin_router.get("", response_model=Page[AuditLogOut])
def list_audit_logs(
    _: AdminPrincipal,
    db: DbSession,
    pagination: Annotated[Pagination, Depends(_pagination)],
    department_id: uuid.UUID | None = None,
    election_id: uuid.UUID | None = None,
    action: Annotated[str | None, Query(max_length=80)] = None,
    actor_user_id: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> Page[AuditLogOut]:
    stmt = build_log_query(
        department_id=department_id,
        election_id=election_id,
        action=action,
        actor_user_id=actor_user_id,
        date_from=date_from,
        date_to=date_to,
    )
    return page_logs(db, stmt, *pagination)


@admin_router.get("/verify", response_model=ChainVerificationOut)
def verify_audit_chain(_: AdminPrincipal, db: DbSession) -> ChainVerificationOut:
    result = verify_chain(db)
    latest = db.execute(
        select(AuditLog.id, AuditLog.hash).order_by(AuditLog.id.desc()).limit(1)
    ).first()
    return ChainVerificationOut(
        ok=result.ok,
        checked=result.checked,
        first_broken_id=result.first_broken_id,
        latest_id=latest[0] if latest else None,
        latest_hash=latest[1] if latest else None,
    )


elcom_router = APIRouter(
    prefix="/elcom/audit-logs", tags=["elcom"], dependencies=[Depends(require_elcom)]
)


@elcom_router.get("", response_model=Page[AuditLogOut])
def list_own_audit_logs(
    principal: ElcomPrincipal,
    db: DbSession,
    pagination: Annotated[Pagination, Depends(_pagination)],
    action: Annotated[str | None, Query(max_length=80)] = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> Page[AuditLogOut]:
    # Scoped to the caller's department; IP addresses (which may belong to the
    # System Admin) are not shown to departments.
    stmt = build_log_query(
        department_id=principal.own_department_id,
        action=action,
        actor_user_id=None,
        date_from=date_from,
        date_to=date_to,
    )
    return page_logs(db, stmt, *pagination, hide_ip=True)
