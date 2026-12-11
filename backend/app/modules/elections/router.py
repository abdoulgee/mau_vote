import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Query, Response, status
from sqlalchemy import func, or_, select

from app.core.errors import not_found
from app.core.schemas import Page, contains_pattern
from app.modules.auth.deps import (
    Actor,
    AdminPrincipal,
    DbSession,
    ElcomPrincipal,
    require_admin,
    require_elcom,
)
from app.modules.candidates.models import Candidate
from app.modules.elections import lifecycle, service, views
from app.modules.elections.lifecycle import Action
from app.modules.elections.models import Election, ElectionStatus
from app.modules.elections.schemas import (
    CandidateOut,
    CloseRequest,
    ElectionCreate,
    ElectionDetail,
    ElectionSummary,
    ElectionUpdate,
    ExtendRequest,
    PublicElectionDetail,
    PublicElectionSummary,
    ReadinessOut,
    ReasonRequest,
)
from app.modules.positions.models import Position
from app.modules.users.models import UserRole

PageNumber = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


def _page(db: DbSession, stmt, page: int, page_size: int) -> Page[ElectionSummary]:  # type: ignore[no-untyped-def]
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    elections = list(
        db.scalars(
            stmt.order_by(Election.year.desc(), Election.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return Page(items=views.summaries(db, elections), total=total, page=page, page_size=page_size)


# ---------------------------------------------------------------------------
# Department ELCOM — the department is always the caller's own
# ---------------------------------------------------------------------------

elcom_router = APIRouter(
    prefix="/elcom/elections", tags=["elcom: elections"], dependencies=[Depends(require_elcom)]
)


@elcom_router.get("", response_model=Page[ElectionSummary])
def list_elections(
    principal: ElcomPrincipal,
    db: DbSession,
    status_: Annotated[ElectionStatus | None, Query(alias="status")] = None,
    page: PageNumber = 1,
    page_size: PageSize = 50,
) -> Page[ElectionSummary]:
    stmt = select(Election).where(Election.department_id == principal.own_department_id)
    if status_ is not None:
        stmt = stmt.where(Election.status == status_)
    return _page(db, stmt, page, page_size)


@elcom_router.post("", response_model=ElectionDetail, status_code=status.HTTP_201_CREATED)
def create_election(
    body: ElectionCreate, principal: ElcomPrincipal, actor: Actor, db: DbSession
) -> ElectionDetail:
    election = service.create_election(db, actor, principal, body)
    return views.detail(db, election, UserRole.DEPARTMENT_ELCOM)


@elcom_router.get("/{election_id}", response_model=ElectionDetail)
def get_election(
    election_id: uuid.UUID, principal: ElcomPrincipal, db: DbSession
) -> ElectionDetail:
    election = service.get_owned_election(db, principal, election_id)
    return views.detail(db, election, UserRole.DEPARTMENT_ELCOM)


@elcom_router.patch("/{election_id}", response_model=ElectionDetail)
def update_election(
    election_id: uuid.UUID,
    body: ElectionUpdate,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
    if_match: Annotated[str | None, Header()] = None,
) -> ElectionDetail:
    election = service.get_owned_election(db, principal, election_id, for_update=True)
    service.update_election(db, actor, election, body, if_match=if_match)
    return views.detail(db, election, UserRole.DEPARTMENT_ELCOM)


@elcom_router.delete("/{election_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_election(
    election_id: uuid.UUID, principal: ElcomPrincipal, actor: Actor, db: DbSession
) -> Response:
    election = service.get_owned_election(db, principal, election_id, for_update=True)
    service.delete_election(db, actor, election)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@elcom_router.get("/{election_id}/readiness", response_model=ReadinessOut)
def readiness(election_id: uuid.UUID, principal: ElcomPrincipal, db: DbSession) -> ReadinessOut:
    election = service.get_owned_election(db, principal, election_id)
    checks = service.readiness(db, election, service.db_now(db))
    return ReadinessOut(ready=all(c.ok for c in checks), checks=checks)


@elcom_router.post("/{election_id}/acknowledge-open-mode", response_model=ElectionDetail)
def acknowledge_open_mode(
    election_id: uuid.UUID, principal: ElcomPrincipal, actor: Actor, db: DbSession
) -> ElectionDetail:
    election = service.get_owned_election(db, principal, election_id, for_update=True)
    service.acknowledge_open_mode(db, actor, election)
    return views.detail(db, election, UserRole.DEPARTMENT_ELCOM)


def _elcom_transition(
    db: DbSession,
    principal: ElcomPrincipal,
    actor: Actor,
    election_id: uuid.UUID,
    action: Action,
    payload: dict | None = None,
) -> ElectionDetail:
    election = lifecycle.transition(
        db,
        election_id,
        action,
        actor,
        role=UserRole.DEPARTMENT_ELCOM,
        department_id=principal.own_department_id,
        payload=payload,
    )
    return views.detail(db, election, UserRole.DEPARTMENT_ELCOM)


@elcom_router.post("/{election_id}/schedule", response_model=ElectionDetail)
def schedule(
    election_id: uuid.UUID, principal: ElcomPrincipal, actor: Actor, db: DbSession
) -> ElectionDetail:
    return _elcom_transition(db, principal, actor, election_id, Action.SCHEDULE)


@elcom_router.post("/{election_id}/unschedule", response_model=ElectionDetail)
def unschedule(
    election_id: uuid.UUID, principal: ElcomPrincipal, actor: Actor, db: DbSession
) -> ElectionDetail:
    return _elcom_transition(db, principal, actor, election_id, Action.UNSCHEDULE)


@elcom_router.post("/{election_id}/open", response_model=ElectionDetail)
def open_now(
    election_id: uuid.UUID, principal: ElcomPrincipal, actor: Actor, db: DbSession
) -> ElectionDetail:
    return _elcom_transition(db, principal, actor, election_id, Action.OPEN)


@elcom_router.post("/{election_id}/extend", response_model=ElectionDetail)
def extend(
    election_id: uuid.UUID,
    body: ExtendRequest,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> ElectionDetail:
    return _elcom_transition(
        db, principal, actor, election_id, Action.EXTEND, {"closes_at": body.closes_at}
    )


@elcom_router.post("/{election_id}/close", response_model=ElectionDetail)
def close(
    election_id: uuid.UUID,
    body: CloseRequest,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> ElectionDetail:
    return _elcom_transition(
        db, principal, actor, election_id, Action.CLOSE, {"reason": body.reason}
    )


@elcom_router.post("/{election_id}/cancel", response_model=ElectionDetail)
def cancel(
    election_id: uuid.UUID,
    body: ReasonRequest,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> ElectionDetail:
    return _elcom_transition(
        db, principal, actor, election_id, Action.CANCEL, {"reason": body.reason}
    )


@elcom_router.post("/{election_id}/archive", response_model=ElectionDetail)
def archive(
    election_id: uuid.UUID, principal: ElcomPrincipal, actor: Actor, db: DbSession
) -> ElectionDetail:
    return _elcom_transition(db, principal, actor, election_id, Action.ARCHIVE)


# ---------------------------------------------------------------------------
# System Admin — read everything; only cancel/archive (D9)
# ---------------------------------------------------------------------------

admin_router = APIRouter(
    prefix="/admin/elections", tags=["admin: elections"], dependencies=[Depends(require_admin)]
)


@admin_router.get("", response_model=Page[ElectionSummary])
def admin_list_elections(
    _: AdminPrincipal,
    db: DbSession,
    department_id: uuid.UUID | None = None,
    status_: Annotated[ElectionStatus | None, Query(alias="status")] = None,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> Page[ElectionSummary]:
    stmt = select(Election)
    if department_id is not None:
        stmt = stmt.where(Election.department_id == department_id)
    if status_ is not None:
        stmt = stmt.where(Election.status == status_)
    if year is not None:
        stmt = stmt.where(Election.year == year)
    if q:
        stmt = stmt.where(Election.title.ilike(contains_pattern(q), escape="\\"))
    return _page(db, stmt, page, page_size)


@admin_router.get("/{election_id}", response_model=ElectionDetail)
def admin_get_election(
    election_id: uuid.UUID, principal: AdminPrincipal, db: DbSession
) -> ElectionDetail:
    election = service.get_owned_election(db, principal, election_id)
    return views.detail(db, election, UserRole.SYSTEM_ADMIN)


def _admin_transition(
    db: DbSession, actor: Actor, election_id: uuid.UUID, action: Action, payload: dict | None = None
) -> ElectionDetail:
    election = lifecycle.transition(
        db,
        election_id,
        action,
        actor,
        role=UserRole.SYSTEM_ADMIN,
        department_id=None,
        payload=payload,
    )
    return views.detail(db, election, UserRole.SYSTEM_ADMIN)


@admin_router.post("/{election_id}/cancel", response_model=ElectionDetail)
def admin_cancel(
    election_id: uuid.UUID, body: ReasonRequest, actor: Actor, db: DbSession
) -> ElectionDetail:
    return _admin_transition(db, actor, election_id, Action.CANCEL, {"reason": body.reason})


@admin_router.post("/{election_id}/archive", response_model=ElectionDetail)
def admin_archive(election_id: uuid.UUID, actor: Actor, db: DbSession) -> ElectionDetail:
    return _admin_transition(db, actor, election_id, Action.ARCHIVE)


class CandidateSearchOut(CandidateOut):
    election_id: uuid.UUID
    election_title: str
    election_year: int
    department_code: str
    position_title: str


admin_candidates_router = APIRouter(
    prefix="/admin/candidates", tags=["admin: elections"], dependencies=[Depends(require_admin)]
)


@admin_candidates_router.get("", response_model=Page[CandidateSearchOut])
def admin_search_candidates(
    _: AdminPrincipal,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    department_id: uuid.UUID | None = None,
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> Page[CandidateSearchOut]:
    stmt = (
        select(Candidate, Election, Position)
        .join(Election, Election.id == Candidate.election_id)
        .join(Position, Position.id == Candidate.position_id)
    )
    if q:
        like = contains_pattern(q)
        stmt = stmt.where(
            or_(
                Candidate.full_name.ilike(like, escape="\\"),
                Candidate.ballot_name.ilike(like, escape="\\"),
                Candidate.matric_normalized.ilike(like, escape="\\"),
            )
        )
    if department_id is not None:
        stmt = stmt.where(Election.department_id == department_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(Election.year.desc(), Candidate.full_name)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        CandidateSearchOut(
            **views.candidate_out(c).model_dump(),
            election_id=e.id,
            election_title=e.title,
            election_year=e.year,
            department_code=e.department_code,
            position_title=p.title,
        )
        for c, e, p in rows
    ]
    return Page(items=items, total=total, page=page, page_size=page_size)


# ---------------------------------------------------------------------------
# Public — no authentication; drafts are invisible
# ---------------------------------------------------------------------------

public_router = APIRouter(prefix="/public/elections", tags=["public"])


@public_router.get("", response_model=list[PublicElectionSummary])
def public_list(db: DbSession) -> list[PublicElectionSummary]:
    return views.public_list(db)


@public_router.get("/{slug}", response_model=PublicElectionDetail)
def public_get(slug: Annotated[str, Path(max_length=40)], db: DbSession) -> PublicElectionDetail:
    election = db.scalar(select(Election).where(Election.slug == slug))
    if election is None or election.status not in views.PUBLIC_STATUSES:
        raise not_found("Election")
    return views.public_detail(db, election)
