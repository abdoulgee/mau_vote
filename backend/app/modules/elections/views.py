"""Read models for elections: what each audience is allowed to see."""

import uuid
from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.media import media_url
from app.modules.candidates.models import Candidate
from app.modules.departments.models import Department
from app.modules.elections import lifecycle, service
from app.modules.elections.models import Election, ElectionStatus
from app.modules.elections.schemas import (
    CandidateOut,
    ElectionDetail,
    ElectionSummary,
    PositionOut,
    PublicCandidateOut,
    PublicElectionDetail,
    PublicElectionSummary,
    PublicPositionOut,
)
from app.modules.positions.models import Position
from app.modules.users.models import UserRole


def candidate_out(c: Candidate) -> CandidateOut:
    return CandidateOut(
        id=c.id,
        position_id=c.position_id,
        full_name=c.full_name,
        ballot_name=c.ballot_name,
        matric=c.matric_normalized,
        level=c.level,
        photo_url=media_url(c.photo_path),
        manifesto=c.manifesto,
        display_order=c.display_order,
    )


def load_ballot(db: Session, election_id: uuid.UUID) -> list[tuple[Position, list[Candidate]]]:
    positions = list(
        db.scalars(
            select(Position)
            .where(Position.election_id == election_id)
            .order_by(Position.display_order, Position.created_at)
        )
    )
    by_position: dict[uuid.UUID, list[Candidate]] = defaultdict(list)
    for candidate in db.scalars(
        select(Candidate)
        .where(Candidate.election_id == election_id)
        .order_by(Candidate.display_order, Candidate.created_at)
    ):
        by_position[candidate.position_id].append(candidate)
    return [(p, by_position[p.id]) for p in positions]


def position_out(position: Position, candidates: list[Candidate]) -> PositionOut:
    return PositionOut(
        id=position.id,
        title=position.title,
        description=position.description,
        display_order=position.display_order,
        max_selections=position.max_selections,
        allow_abstain=position.allow_abstain,
        unopposed_rule=position.unopposed_rule,
        candidates=[candidate_out(c) for c in candidates],
    )


def summaries(db: Session, elections: list[Election]) -> list[ElectionSummary]:
    ids = [e.id for e in elections]
    position_counts = dict(
        db.execute(
            select(Position.election_id, func.count())
            .where(Position.election_id.in_(ids))
            .group_by(Position.election_id)
        ).all()
    )
    candidate_counts = dict(
        db.execute(
            select(Candidate.election_id, func.count())
            .where(Candidate.election_id.in_(ids))
            .group_by(Candidate.election_id)
        ).all()
    )
    from app.modules.voter_registry.models import EntitlementStatus, VotingEntitlement

    entitlement_counts: dict[uuid.UUID, dict[EntitlementStatus, int]] = defaultdict(dict)
    for election_id, status, count in db.execute(
        select(VotingEntitlement.election_id, VotingEntitlement.status, func.count())
        .where(VotingEntitlement.election_id.in_(ids))
        .group_by(VotingEntitlement.election_id, VotingEntitlement.status)
    ):
        entitlement_counts[election_id][status] = count
    return [
        ElectionSummary(
            id=e.id,
            department_id=e.department_id,
            department_code=e.department_code,
            title=e.title,
            year=e.year,
            slug=e.slug,
            status=e.status,
            voting_mode=e.voting_mode,
            opens_at=e.opens_at,
            closes_at=e.closes_at,
            positions_count=position_counts.get(e.id, 0),
            candidates_count=candidate_counts.get(e.id, 0),
            voters_count=entitlement_counts[e.id].get(EntitlementStatus.AVAILABLE, 0)
            + entitlement_counts[e.id].get(EntitlementStatus.CONSUMED, 0),
            votes_count=entitlement_counts[e.id].get(EntitlementStatus.CONSUMED, 0),
            created_at=e.created_at,
            updated_at=e.updated_at,
        )
        for e in elections
    ]


def detail(db: Session, election: Election, role: UserRole) -> ElectionDetail:
    department = db.get_one(Department, election.department_id)
    ballot = load_ballot(db, election.id)
    summary = summaries(db, [election])[0]
    now = service.db_now(db)
    return ElectionDetail(
        **summary.model_dump(),
        department_name=department.name,
        management_name=department.management_name,
        description=election.description,
        accepted_codes=election.accepted_codes,
        matric_pattern=election.matric_pattern,
        effective_matric_pattern=service.effective_matric_pattern(db, election),
        open_mode_ack_at=election.open_mode_ack_at,
        scheduled_at=election.scheduled_at,
        opened_at=election.opened_at,
        closed_at=election.closed_at,
        published_at=election.published_at,
        archived_at=election.archived_at,
        cancelled_at=election.cancelled_at,
        close_reason=election.close_reason,
        cancel_reason=election.cancel_reason,
        version=election.version,
        public_path=f"/e/{election.slug}",
        allowed_actions=lifecycle.allowed_actions(election, now, role),
        positions=[position_out(p, cs) for p, cs in ballot],
    )


# ---------------------------------------------------------------------------
# Public
# ---------------------------------------------------------------------------

# Drafts are private to the ELCOM; archived elections live in department history.
PUBLIC_STATUSES = frozenset(set(ElectionStatus) - {ElectionStatus.DRAFT, ElectionStatus.ARCHIVED})


def _public_summary(election: Election, department: Department) -> PublicElectionSummary:
    return PublicElectionSummary(
        slug=election.slug,
        title=election.title,
        year=election.year,
        department_code=election.department_code,
        department_name=department.name,
        management_name=department.management_name,
        status=election.status,
        voting_mode=election.voting_mode,
        opens_at=election.opens_at,
        closes_at=election.closes_at,
    )


def public_list(db: Session) -> list[PublicElectionSummary]:
    rows = db.execute(
        select(Election, Department)
        .join(Department, Department.id == Election.department_id)
        .where(Election.status.in_(PUBLIC_STATUSES), Department.is_active)
        .order_by(Election.opens_at.desc().nulls_last())
        .limit(50)
    ).all()
    return [_public_summary(e, d) for e, d in rows]


def public_detail(db: Session, election: Election) -> PublicElectionDetail:
    department = db.get_one(Department, election.department_id)
    positions = [
        PublicPositionOut(
            id=p.id,
            title=p.title,
            description=p.description,
            max_selections=p.max_selections,
            candidates=[
                PublicCandidateOut(
                    id=c.id,
                    full_name=c.full_name,
                    ballot_name=c.ballot_name,
                    level=c.level,
                    photo_url=media_url(c.photo_path),
                    manifesto=c.manifesto,
                )
                for c in cs
            ],
        )
        for p, cs in load_ballot(db, election.id)
    ]
    return PublicElectionDetail(
        **_public_summary(election, department).model_dump(),
        description=election.description,
        cancel_reason=election.cancel_reason,
        positions=positions,
    )
