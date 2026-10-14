"""Reports (docs/ARCHITECTURE.md §12).

System Admin:
  registry-oversight  signals that a registry may contain fake voters or that
                      codes are being abused (R7/T4 in the threat model): many
                      code reissues, rejections, disputes or failed check-ins.
  participation       turnout of every counted election, from its stored result.
Department ELCOM (own elections only):
  turnout             the turnout timeline and refused attempts, as CSV.
  registry-stats      registrations, eligibility and turnout by level.

Department history is GET /admin/departments/{id}/history. The results report
is printed from the results page ("Print / Save as PDF").
"""

import csv
import io
import uuid
from collections import defaultdict
from datetime import datetime

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select

from app.core.schemas import ResponseModel
from app.modules.auth.deps import (
    AdminPrincipal,
    DbSession,
    ElcomPrincipal,
    require_admin,
    require_elcom,
)
from app.modules.departments.models import Department
from app.modules.elections.models import Election, ElectionStatus, VotingMode
from app.modules.elections.service import get_owned_election
from app.modules.results.models import ElectionResult, ResultStatus
from app.modules.voter_registry.models import (
    EntitlementStatus,
    SubmissionStatus,
    VoterSubmission,
    VotingEntitlement,
)
from app.modules.voter_registry.service import _csv_safe
from app.modules.voting import service as voting_service
from app.modules.voting.models import RejectionReason, VoteRejectionEvent


class OversightRow(ResponseModel):
    election_id: uuid.UUID
    department_code: str
    title: str
    year: int
    status: ElectionStatus
    voting_mode: VotingMode | None
    opens_at: datetime | None
    registered: int
    pending: int
    eligible: int
    rejected: int
    disputed: int
    codes_reissued: int
    votes: int
    failed_code_attempts: int
    duplicate_vote_attempts: int
    wrong_department_attempts: int
    flags: list[str]


router = APIRouter(
    prefix="/admin/reports", tags=["admin: reports"], dependencies=[Depends(require_admin)]
)


@router.get("/registry-oversight", response_model=list[OversightRow])
def oversight(_: AdminPrincipal, db: DbSession) -> list[OversightRow]:
    elections = list(
        db.scalars(
            select(Election)
            .where(Election.status != ElectionStatus.ARCHIVED)
            .order_by(Election.opens_at.desc().nulls_last())
            .limit(200)
        )
    )
    ids = [e.id for e in elections]
    status_counts: dict[uuid.UUID, dict[SubmissionStatus, int]] = defaultdict(dict)
    for eid, status, n in db.execute(
        select(VoterSubmission.election_id, VoterSubmission.status, func.count())
        .where(VoterSubmission.election_id.in_(ids))
        .group_by(VoterSubmission.election_id, VoterSubmission.status)
    ):
        status_counts[eid][status] = n
    extra = {
        eid: (disputed or 0, reissued or 0)
        for eid, disputed, reissued in db.execute(
            select(
                VoterSubmission.election_id,
                func.count().filter(VoterSubmission.disputed),
                func.sum(VoterSubmission.code_reissue_count),
            )
            .where(VoterSubmission.election_id.in_(ids))
            .group_by(VoterSubmission.election_id)
        )
    }
    votes = dict(
        db.execute(
            select(VotingEntitlement.election_id, func.count())
            .where(
                VotingEntitlement.election_id.in_(ids),
                VotingEntitlement.status == EntitlementStatus.CONSUMED,
            )
            .group_by(VotingEntitlement.election_id)
        ).all()
    )
    rejections: dict[uuid.UUID, dict[RejectionReason, int]] = defaultdict(dict)
    for eid, reason, n in db.execute(
        select(VoteRejectionEvent.election_id, VoteRejectionEvent.reason, func.count())
        .where(VoteRejectionEvent.election_id.in_(ids))
        .group_by(VoteRejectionEvent.election_id, VoteRejectionEvent.reason)
    ):
        rejections[eid][reason] = n

    rows = []
    for e in elections:
        sc = status_counts[e.id]
        registered = sum(sc.values())
        eligible = sc.get(SubmissionStatus.ELIGIBLE, 0)
        disputed, reissued = extra.get(e.id, (0, 0))
        rj = rejections[e.id]
        failed_codes = rj.get(RejectionReason.BAD_CODE, 0)
        flags = []
        if eligible and reissued > max(3, eligible * 0.05):
            flags.append("Many voting codes reissued")
        if registered and sc.get(SubmissionStatus.REJECTED, 0) > registered * 0.2:
            flags.append("High share of rejected registrations")
        if disputed:
            flags.append("Disputed voters")
        if failed_codes > max(10, eligible * 0.5):
            flags.append("Many failed code attempts (possible guessing)")
        if e.voting_mode == VotingMode.OPEN and rj.get(RejectionReason.ALREADY_VOTED, 0) > 5:
            flags.append("Repeated attempts to reuse matric numbers")
        rows.append(
            OversightRow(
                election_id=e.id,
                department_code=e.department_code,
                title=e.title,
                year=e.year,
                status=e.status,
                voting_mode=e.voting_mode,
                opens_at=e.opens_at,
                registered=registered,
                pending=sc.get(SubmissionStatus.PENDING, 0),
                eligible=eligible,
                rejected=sc.get(SubmissionStatus.REJECTED, 0),
                disputed=disputed,
                codes_reissued=reissued,
                votes=votes.get(e.id, 0),
                failed_code_attempts=failed_codes,
                duplicate_vote_attempts=rj.get(RejectionReason.ALREADY_VOTED, 0),
                wrong_department_attempts=rj.get(RejectionReason.WRONG_DEPARTMENT, 0),
                flags=flags,
            )
        )
    return rows


class ParticipationRow(ResponseModel):
    election_id: uuid.UUID
    department_code: str
    department_name: str
    title: str
    year: int
    status: ElectionStatus
    voting_mode: VotingMode | None
    closed_at: datetime | None
    eligible: int | None
    voted: int
    turnout_percent: float | None


def _participation(db: DbSession) -> list[ParticipationRow]:
    """Counted elections only: the numbers come from the stored, immutable result."""
    rows = db.execute(
        select(Election, Department, ElectionResult)
        .join(Department, Department.id == Election.department_id)
        .join(ElectionResult, ElectionResult.election_id == Election.id)
        .where(ElectionResult.status != ResultStatus.FAILED)
        .order_by(Election.closed_at.desc().nulls_last())
        .limit(500)
    ).all()
    return [
        ParticipationRow(
            election_id=e.id,
            department_code=d.code,
            department_name=d.name,
            title=e.title,
            year=e.year,
            status=e.status,
            voting_mode=e.voting_mode,
            closed_at=e.closed_at,
            eligible=r.eligible_count,
            voted=r.total_ballots,
            turnout_percent=(
                round(100 * r.total_ballots / r.eligible_count, 1) if r.eligible_count else None
            ),
        )
        for e, d, r in rows
    ]


@router.get("/participation", response_model=list[ParticipationRow])
def participation(_: AdminPrincipal, db: DbSession) -> list[ParticipationRow]:
    return _participation(db)


def _csv_download(filename: str, rows: list[list[object]]) -> Response:
    buffer = io.StringIO()
    csv.writer(buffer).writerows(rows)
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/participation/export")
def participation_export(_: AdminPrincipal, db: DbSession) -> Response:
    header: list[object] = [
        "department", "election", "year", "mode", "status", "closed_at",
        "eligible", "voted", "turnout_percent",
    ]  # fmt: skip
    body: list[list[object]] = [
        [
            r.department_code,
            _csv_safe(r.title),
            r.year,
            r.voting_mode.value if r.voting_mode else "",
            r.status.value,
            r.closed_at.isoformat() if r.closed_at else "",
            "" if r.eligible is None else r.eligible,
            r.voted,
            "" if r.turnout_percent is None else r.turnout_percent,
        ]
        for r in _participation(db)
    ]
    return _csv_download("participation.csv", [header, *body])


# ---------------------------------------------------------------------------
# Department ELCOM
# ---------------------------------------------------------------------------

elcom_router = APIRouter(
    prefix="/elcom/elections/{election_id}/reports",
    tags=["elcom: reports"],
    dependencies=[Depends(require_elcom)],
)


class LevelRow(ResponseModel):
    level: str | None
    registered: int
    eligible: int
    rejected: int
    voted: int


class RegistryStatsOut(ResponseModel):
    levels: list[LevelRow]


@elcom_router.get("/registry-stats", response_model=RegistryStatsOut)
def registry_stats(
    election_id: uuid.UUID, principal: ElcomPrincipal, db: DbSession
) -> RegistryStatsOut:
    election = get_owned_election(db, principal, election_id)
    voted = func.count(VotingEntitlement.id).filter(
        VotingEntitlement.status == EntitlementStatus.CONSUMED
    )
    rows = db.execute(
        select(
            VoterSubmission.level,
            func.count(VoterSubmission.id),
            func.count().filter(VoterSubmission.status == SubmissionStatus.ELIGIBLE),
            func.count().filter(VoterSubmission.status == SubmissionStatus.REJECTED),
            voted,
        )
        .outerjoin(VotingEntitlement, VotingEntitlement.submission_id == VoterSubmission.id)
        .where(VoterSubmission.election_id == election.id)
        .group_by(VoterSubmission.level)
        .order_by(VoterSubmission.level.nulls_last())
    ).all()
    return RegistryStatsOut(
        levels=[
            LevelRow(level=level, registered=n, eligible=eligible, rejected=rejected, voted=v)
            for level, n, eligible, rejected, v in rows
        ]
    )


@elcom_router.get("/turnout")
def turnout_export(election_id: uuid.UUID, principal: ElcomPrincipal, db: DbSession) -> Response:
    election = get_owned_election(db, principal, election_id)
    t = voting_service.turnout(db, election)
    rows: list[list[object]] = [["time", "voted"]]
    rows += [[p.taken_at.isoformat(), p.voted] for p in t.timeline]
    rows += [[], ["eligible", "" if t.eligible is None else t.eligible], ["voted", t.voted]]
    rows += [["refused: " + reason.lower(), n] for reason, n in sorted(t.rejections.items())]
    return _csv_download(f"{election.slug}-turnout.csv", rows)
