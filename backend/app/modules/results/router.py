import csv
import io
import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Response
from pydantic import StringConstraints
from sqlalchemy import select

from app.core.errors import AppError, not_found
from app.core.schemas import ResponseModel, StrictModel
from app.modules.auth.deps import (
    Actor,
    AdminPrincipal,
    DbSession,
    ElcomPrincipal,
    Principal,
    require_admin,
    require_elcom,
)
from app.modules.departments.models import Department
from app.modules.elections import lifecycle, views
from app.modules.elections.lifecycle import Action
from app.modules.elections.models import Election, ElectionStatus
from app.modules.elections.schemas import ElectionDetail
from app.modules.elections.service import audit_election, get_owned_election
from app.modules.results.models import ElectionResult, ResultStatus
from app.modules.users.models import UserRole


class ResultCandidateOut(ResponseModel):
    id: uuid.UUID
    name: str
    ballot_name: str | None
    votes: int
    rank: int | None
    is_winner: bool
    is_tie: bool


class ResultPositionOut(ResponseModel):
    id: uuid.UUID
    title: str
    seats: int
    unopposed: bool
    abstentions: int
    yes: int | None = None
    no: int | None = None
    tie: bool
    candidates: list[ResultCandidateOut]


class ResultOut(ResponseModel):
    election_id: uuid.UUID
    election_title: str
    election_status: ElectionStatus
    status: ResultStatus
    total_ballots: int
    eligible: int | None
    turnout_percent: float | None
    ballot_digest: str | None
    result_hash: str | None
    computed_at: datetime
    verified_at: datetime | None
    verification_note: str | None
    published_at: datetime | None
    problems: list[str]
    positions: list[ResultPositionOut]


class VerifyRequest(StrictModel):
    # e.g. how a tie was resolved off-platform (D6). Shown with the results.
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None


class HistoryWinner(ResponseModel):
    position: str
    winners: list[str]
    tie: bool


class HistoryItem(ResponseModel):
    election_id: uuid.UUID
    slug: str
    title: str
    year: int
    status: ElectionStatus
    published_at: datetime | None
    total_ballots: int | None
    turnout_percent: float | None
    winners: list[HistoryWinner]


VISIBLE_TO_STAFF = {
    ElectionStatus.CLOSED,  # only if the integrity check FAILED
    ElectionStatus.RESULTS_PENDING,
    ElectionStatus.RESULTS_VERIFIED,
    ElectionStatus.PUBLISHED,
    ElectionStatus.ARCHIVED,
    ElectionStatus.CANCELLED,
}
PUBLIC_RESULT_STATUSES = {ElectionStatus.PUBLISHED, ElectionStatus.ARCHIVED}


def _result_out(election: Election, result: ElectionResult) -> ResultOut:
    snapshot: dict[str, Any] = result.snapshot or {}
    return ResultOut(
        election_id=election.id,
        election_title=election.title,
        election_status=election.status,
        status=result.status,
        total_ballots=result.total_ballots,
        eligible=result.eligible_count,
        turnout_percent=snapshot.get("turnout_percent"),
        ballot_digest=result.ballot_digest,
        result_hash=result.result_hash,
        computed_at=result.computed_at,
        verified_at=result.verified_at,
        verification_note=result.verification_note,
        published_at=result.published_at,
        problems=result.problems,
        positions=[ResultPositionOut.model_validate(p) for p in snapshot.get("positions", [])],
    )


def _staff_result(
    db: DbSession, principal: Principal, election_id: uuid.UUID
) -> tuple[Election, ElectionResult]:
    election = get_owned_election(db, principal, election_id)
    result = db.scalar(select(ElectionResult).where(ElectionResult.election_id == election.id))
    # No results of any kind exist while voting is open (no live tally).
    if result is None or election.status not in VISIBLE_TO_STAFF:
        raise AppError(404, "RESULTS_NOT_AVAILABLE", "Results are available after voting closes.")
    if election.status == ElectionStatus.CANCELLED and result.status != ResultStatus.PUBLISHED:
        raise AppError(
            404, "RESULTS_NOT_AVAILABLE", "This election was cancelled; it has no results."
        )
    return election, result


def _csv(election: Election, result: ElectionResult, db: DbSession, actor: Actor) -> Response:
    out = _result_out(election, result)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["position", "candidate", "votes", "rank", "winner", "tie"])
    for p in out.positions:
        for c in p.candidates:
            writer.writerow(
                [
                    p.title,
                    c.name,
                    c.votes,
                    c.rank,
                    "yes" if c.is_winner else "",
                    "yes" if c.is_tie else "",
                ]
            )
        if p.unopposed:
            writer.writerow([p.title, "(No votes)", p.no, "", "", ""])
        writer.writerow([p.title, "(Abstained)", p.abstentions, "", "", ""])
    writer.writerow([])
    writer.writerow(["total ballots", out.total_ballots])
    writer.writerow(["result hash", out.result_hash])
    audit_election(db, actor, "results.exported", election, {"status": result.status.value})
    db.commit()
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{election.slug}-results.csv"'},
    )


def _history(db: DbSession, department_id: uuid.UUID, *, public: bool) -> list[HistoryItem]:
    statuses = (
        PUBLIC_RESULT_STATUSES
        if public
        else PUBLIC_RESULT_STATUSES
        | {
            ElectionStatus.RESULTS_PENDING,
            ElectionStatus.RESULTS_VERIFIED,
            ElectionStatus.CANCELLED,
            ElectionStatus.CLOSED,
        }
    )
    rows = db.execute(
        select(Election, ElectionResult)
        .outerjoin(ElectionResult, ElectionResult.election_id == Election.id)
        .where(Election.department_id == department_id, Election.status.in_(statuses))
        .order_by(Election.year.desc(), Election.created_at.desc())
    ).all()
    items = []
    for election, result in rows:
        snapshot = (result.snapshot if result else None) or {}
        winners = (
            [
                HistoryWinner(
                    position=p["title"],
                    winners=[c["name"] for c in p["candidates"] if c["is_winner"]],
                    tie=p["tie"],
                )
                for p in snapshot.get("positions", [])
            ]
            if (not public or (result and result.status == ResultStatus.PUBLISHED))
            else []
        )
        items.append(
            HistoryItem(
                election_id=election.id,
                slug=election.slug,
                title=election.title,
                year=election.year,
                status=election.status,
                published_at=election.published_at,
                total_ballots=result.total_ballots if result else None,
                turnout_percent=snapshot.get("turnout_percent"),
                winners=winners,
            )
        )
    return items


# ---------------------------------------------------------------------------
# Department ELCOM
# ---------------------------------------------------------------------------

elcom_router = APIRouter(
    prefix="/elcom", tags=["elcom: results"], dependencies=[Depends(require_elcom)]
)


@elcom_router.get("/elections/{election_id}/results", response_model=ResultOut)
def elcom_results(election_id: uuid.UUID, principal: ElcomPrincipal, db: DbSession) -> ResultOut:
    return _result_out(*_staff_result(db, principal, election_id))


@elcom_router.post("/elections/{election_id}/results/verify", response_model=ElectionDetail)
def verify_results(
    election_id: uuid.UUID,
    body: VerifyRequest,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> ElectionDetail:
    election = lifecycle.transition(
        db,
        election_id,
        Action.VERIFY,
        actor,
        role=UserRole.DEPARTMENT_ELCOM,
        department_id=principal.own_department_id,
        payload={"note": body.note},
    )
    return views.detail(db, election, UserRole.DEPARTMENT_ELCOM)


@elcom_router.post("/elections/{election_id}/results/publish", response_model=ElectionDetail)
def publish_results(
    election_id: uuid.UUID, principal: ElcomPrincipal, actor: Actor, db: DbSession
) -> ElectionDetail:
    election = lifecycle.transition(
        db,
        election_id,
        Action.PUBLISH,
        actor,
        role=UserRole.DEPARTMENT_ELCOM,
        department_id=principal.own_department_id,
    )
    return views.detail(db, election, UserRole.DEPARTMENT_ELCOM)


@elcom_router.get("/elections/{election_id}/results/export")
def elcom_export_results(
    election_id: uuid.UUID, principal: ElcomPrincipal, actor: Actor, db: DbSession
) -> Response:
    election, result = _staff_result(db, principal, election_id)
    return _csv(election, result, db, actor)


@elcom_router.get("/history", response_model=list[HistoryItem])
def elcom_history(principal: ElcomPrincipal, db: DbSession) -> list[HistoryItem]:
    return _history(db, principal.own_department_id, public=False)


# ---------------------------------------------------------------------------
# System Admin (read-only)
# ---------------------------------------------------------------------------

admin_router = APIRouter(
    prefix="/admin", tags=["admin: results"], dependencies=[Depends(require_admin)]
)


@admin_router.get("/elections/{election_id}/results", response_model=ResultOut)
def admin_results(election_id: uuid.UUID, principal: AdminPrincipal, db: DbSession) -> ResultOut:
    return _result_out(*_staff_result(db, principal, election_id))


@admin_router.get("/elections/{election_id}/results/export")
def admin_export_results(
    election_id: uuid.UUID, principal: AdminPrincipal, actor: Actor, db: DbSession
) -> Response:
    election, result = _staff_result(db, principal, election_id)
    return _csv(election, result, db, actor)


@admin_router.get("/departments/{department_id}/history", response_model=list[HistoryItem])
def admin_department_history(
    department_id: uuid.UUID, _: AdminPrincipal, db: DbSession
) -> list[HistoryItem]:
    if db.get(Department, department_id) is None:
        raise not_found("Department")
    return _history(db, department_id, public=False)


# ---------------------------------------------------------------------------
# Public
# ---------------------------------------------------------------------------

public_router = APIRouter(prefix="/public", tags=["public: results"])


@public_router.get("/elections/{slug}/results", response_model=ResultOut)
def public_results(slug: Annotated[str, Path(max_length=40)], db: DbSession) -> ResultOut:
    row = db.execute(
        select(Election, ElectionResult)
        .join(ElectionResult, ElectionResult.election_id == Election.id)
        .where(Election.slug == slug)
    ).first()
    if (
        row is None
        or row[0].status not in PUBLIC_RESULT_STATUSES
        or row[1].status != ResultStatus.PUBLISHED
    ):
        raise AppError(404, "RESULTS_NOT_AVAILABLE", "Results for this election are not published.")
    return _result_out(*row)


@public_router.get("/departments/{code}/history", response_model=list[HistoryItem])
def public_history(code: Annotated[str, Path(max_length=10)], db: DbSession) -> list[HistoryItem]:
    department = db.scalar(select(Department).where(Department.code == code.upper()))
    if department is None:
        raise not_found("Department")
    return _history(db, department.id, public=True)
