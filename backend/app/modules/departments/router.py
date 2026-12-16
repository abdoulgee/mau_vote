import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, select

from app.core.schemas import Page
from app.modules.auth.deps import (
    Actor,
    AdminPrincipal,
    DbSession,
    ElcomPrincipal,
    require_admin,
    require_elcom,
)
from app.modules.auth.service import reset_link
from app.modules.departments import service
from app.modules.departments.models import Department
from app.modules.departments.schemas import (
    DepartmentCodesUpdate,
    DepartmentCreate,
    DepartmentCreatedOut,
    DepartmentOut,
    DepartmentUpdate,
    ElcomAccountSummary,
    ElcomDashboardOut,
    ElcomDepartmentOut,
    SessionsRevokedOut,
    SetupLinkOut,
)
from app.modules.elections import views
from app.modules.elections.models import Election
from app.modules.elections.service import current_election
from app.modules.settings import service as settings_service

# ---------------------------------------------------------------------------
# System Admin
# ---------------------------------------------------------------------------

admin_router = APIRouter(
    prefix="/admin/departments", tags=["admin: departments"], dependencies=[Depends(require_admin)]
)


def _no_store(response: Response) -> None:
    # Setup/reset links are bearer secrets: keep them out of every cache.
    response.headers["Cache-Control"] = "no-store"


@admin_router.get("", response_model=Page[DepartmentOut])
def list_departments(
    _: AdminPrincipal,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    is_active: bool | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[DepartmentOut]:
    return service.list_departments(db, q=q, is_active=is_active, page=page, page_size=page_size)


@admin_router.post("", response_model=DepartmentCreatedOut, status_code=status.HTTP_201_CREATED)
def create_department(
    body: DepartmentCreate, actor: Actor, db: DbSession, response: Response
) -> DepartmentCreatedOut:
    _no_store(response)
    department, token, expires_at = service.create_department(db, actor, body)
    return DepartmentCreatedOut(
        department=service.department_out(db, department),
        setup_link=SetupLinkOut(link=reset_link(token), purpose="SETUP", expires_at=expires_at),
    )


@admin_router.get("/{department_id}", response_model=DepartmentOut)
def get_department(department_id: uuid.UUID, _: AdminPrincipal, db: DbSession) -> DepartmentOut:
    return service.department_out(db, service.get_department(db, department_id))


@admin_router.patch("/{department_id}", response_model=DepartmentOut)
def update_department(
    department_id: uuid.UUID, body: DepartmentUpdate, actor: Actor, db: DbSession
) -> DepartmentOut:
    department = service.update_department(db, actor, department_id, body)
    return service.department_out(db, department)


@admin_router.post("/{department_id}/deactivate", response_model=DepartmentOut)
def deactivate_department(department_id: uuid.UUID, actor: Actor, db: DbSession) -> DepartmentOut:
    department = service.set_department_active(db, actor, department_id, active=False)
    return service.department_out(db, department)


@admin_router.post("/{department_id}/activate", response_model=DepartmentOut)
def activate_department(department_id: uuid.UUID, actor: Actor, db: DbSession) -> DepartmentOut:
    department = service.set_department_active(db, actor, department_id, active=True)
    return service.department_out(db, department)


@admin_router.post("/{department_id}/account/reset-password", response_model=SetupLinkOut)
def reset_account_password(
    department_id: uuid.UUID, actor: Actor, db: DbSession, response: Response
) -> SetupLinkOut:
    _no_store(response)
    token, purpose, expires_at = service.issue_account_reset(db, actor, department_id)
    return SetupLinkOut(link=reset_link(token), purpose=purpose, expires_at=expires_at)


@admin_router.post("/{department_id}/account/disable", response_model=DepartmentOut)
def disable_account(department_id: uuid.UUID, actor: Actor, db: DbSession) -> DepartmentOut:
    service.set_account_active(db, actor, department_id, active=False)
    return service.department_out(db, service.get_department(db, department_id))


@admin_router.post("/{department_id}/account/enable", response_model=DepartmentOut)
def enable_account(department_id: uuid.UUID, actor: Actor, db: DbSession) -> DepartmentOut:
    service.set_account_active(db, actor, department_id, active=True)
    return service.department_out(db, service.get_department(db, department_id))


@admin_router.post("/{department_id}/account/revoke-sessions", response_model=SessionsRevokedOut)
def revoke_account_sessions(
    department_id: uuid.UUID, actor: Actor, db: DbSession
) -> SessionsRevokedOut:
    return SessionsRevokedOut(revoked=service.revoke_account_sessions(db, actor, department_id))


# ---------------------------------------------------------------------------
# Department ELCOM — the department is always the caller's own.
# ---------------------------------------------------------------------------

elcom_router = APIRouter(prefix="/elcom", tags=["elcom"], dependencies=[Depends(require_elcom)])


def _elcom_department_out(db: DbSession, department: Department) -> ElcomDepartmentOut:
    return ElcomDepartmentOut(
        id=department.id,
        name=department.name,
        code=department.code,
        extra_codes=list(department.extra_codes),
        management_name=department.management_name,
        effective_matric_pattern=service.effective_matric_pattern(
            department, settings_service.default_matric_pattern(db)
        ),
    )


@elcom_router.get("/dashboard", response_model=ElcomDashboardOut)
def elcom_dashboard(principal: ElcomPrincipal, db: DbSession) -> ElcomDashboardOut:
    department = service.get_department(db, principal.own_department_id)
    account = service.get_account(db, principal.own_department_id)
    current = current_election(db, department.id)
    return ElcomDashboardOut(
        department=_elcom_department_out(db, department),
        account=ElcomAccountSummary(username=account.username, last_login_at=account.last_login_at),
        current_election=views.summaries(db, [current])[0] if current else None,
        elections_total=db.scalar(
            select(func.count())
            .select_from(Election)
            .where(Election.department_id == department.id)
        )
        or 0,
    )


@elcom_router.get("/department", response_model=ElcomDepartmentOut)
def elcom_department(principal: ElcomPrincipal, db: DbSession) -> ElcomDepartmentOut:
    return _elcom_department_out(db, service.get_department(db, principal.own_department_id))


@elcom_router.put("/department/codes", response_model=ElcomDepartmentOut)
def update_department_codes(
    body: DepartmentCodesUpdate, principal: ElcomPrincipal, actor: Actor, db: DbSession
) -> ElcomDepartmentOut:
    department = service.update_extra_codes(db, actor, principal.own_department_id, body)
    return _elcom_department_out(db, department)
