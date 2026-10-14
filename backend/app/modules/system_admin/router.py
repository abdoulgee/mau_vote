from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from app.core.schemas import ResponseModel
from app.modules.audit.models import AuditLog
from app.modules.audit.schemas import AuditLogOut
from app.modules.audit.service import build_log_query, page_logs
from app.modules.auth.deps import AdminPrincipal, DbSession, require_admin
from app.modules.departments.models import Department
from app.modules.elections import views
from app.modules.elections.models import Election, ElectionStatus
from app.modules.elections.schemas import ElectionSummary
from app.modules.users.models import User, UserRole


class AdminDashboardOut(ResponseModel):
    departments_total: int
    departments_active: int
    accounts_pending_setup: int
    accounts_disabled: int
    accounts_locked: int
    audit_entries: int
    elections_total: int
    # Scheduled, open, or closed and awaiting results.
    elections_in_progress: list[ElectionSummary]
    recent_activity: list[AuditLogOut]


IN_PROGRESS = (
    ElectionStatus.SCHEDULED,
    ElectionStatus.OPEN,
    ElectionStatus.CLOSED,
    ElectionStatus.RESULTS_PENDING,
    ElectionStatus.RESULTS_VERIFIED,
)

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/dashboard", response_model=AdminDashboardOut)
def dashboard(_: AdminPrincipal, db: DbSession) -> AdminDashboardOut:
    elcom = User.role == UserRole.DEPARTMENT_ELCOM

    def count(*where: object) -> int:
        return db.scalar(select(func.count()).select_from(User).where(elcom, *where)) or 0  # type: ignore[arg-type]

    recent = page_logs(
        db,
        build_log_query(
            department_id=None, action=None, actor_user_id=None, date_from=None, date_to=None
        ),
        page=1,
        page_size=10,
    )
    return AdminDashboardOut(
        departments_total=db.scalar(select(func.count()).select_from(Department)) or 0,
        departments_active=db.scalar(
            select(func.count()).select_from(Department).where(Department.is_active)
        )
        or 0,
        accounts_pending_setup=count(User.password_hash.is_(None)),
        accounts_disabled=count(User.is_active.is_(False)),
        accounts_locked=count(User.locked_until > datetime.now(UTC)),
        audit_entries=db.scalar(select(func.count()).select_from(AuditLog)) or 0,
        elections_total=db.scalar(select(func.count()).select_from(Election)) or 0,
        elections_in_progress=views.summaries(
            db,
            list(
                db.scalars(
                    select(Election)
                    .where(Election.status.in_(IN_PROGRESS))
                    .order_by(Election.opens_at)
                    .limit(20)
                )
            ),
        ),
        recent_activity=recent.items,
    )
