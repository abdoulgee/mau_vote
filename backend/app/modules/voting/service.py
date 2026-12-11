"""Check-in and casting (docs/ARCHITECTURE.md §9-10).

One eligible voter = one vote, without linking the ballot to the voter:

* The VotingEntitlement records *that* a voter voted (no timestamp).
* The Ballot records *what* was chosen (random id, no timestamp, no voter link).
* Both are written in ONE transaction: the entitlement is consumed with a
  conditional UPDATE (REGISTRY) or created by an INSERT guarded by a partial
  unique index (OPEN), so concurrent attempts cannot both succeed and a ballot
  can never exist without a consumed entitlement (or the reverse).
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.db import new_session
from app.core.errors import AppError
from app.core.matric import parse_matric
from app.core.media import media_url
from app.core.rate_limit import enforce
from app.core.security import hash_token, new_token, voting_code_matches
from app.core.voter_sessions import get_voter_session_store
from app.modules.ballots import service as ballots
from app.modules.candidates.models import Candidate
from app.modules.departments.models import Department
from app.modules.elections.models import Election, ElectionStatus, VotingMode
from app.modules.elections.service import db_now, effective_matric_pattern
from app.modules.positions.models import Position
from app.modules.voter_registry import forms
from app.modules.voter_registry.fields import validate_answers
from app.modules.voter_registry.models import (
    EntitlementStatus,
    SubmissionSource,
    SubmissionStatus,
    VoterSubmission,
    VotingEntitlement,
)
from app.modules.voting.models import RejectionReason, TurnoutSnapshot, VoteRejectionEvent
from app.modules.voting.schemas import (
    BallotCandidateOut,
    BallotOut,
    BallotPositionOut,
    TurnoutOut,
    TurnoutPoint,
    VotingInfoOut,
)

logger = logging.getLogger("app.voting")

SESSION_TTL_SECONDS = 15 * 60
SNAPSHOT_INTERVAL = timedelta(minutes=5)

NOT_OPEN = AppError(409, "ELECTION_NOT_OPEN", "Voting is not open for this election.")
ALREADY_VOTED = AppError(
    409, "ALREADY_VOTED", "A vote has already been recorded for this matric number."
)
BAD_CREDENTIALS = AppError(
    401,
    "INVALID_VOTER_CREDENTIALS",
    "The matric number or voting code is incorrect, or this matric number is not registered.",
)
NOT_ELIGIBLE = AppError(
    403,
    "NOT_ELIGIBLE",
    "Your registration has not been approved, so you cannot vote. Contact your ELCOM.",
)
SESSION_EXPIRED = AppError(
    401, "VOTER_SESSION_EXPIRED", "Your voting session has expired. Please check in again."
)

_REASONS = {
    "ELECTION_NOT_OPEN": RejectionReason.NOT_OPEN,
    "WRONG_DEPARTMENT": RejectionReason.WRONG_DEPARTMENT,
    "BAD_MATRIC_FORMAT": RejectionReason.BAD_MATRIC_FORMAT,
    "INVALID_ANSWERS": RejectionReason.BAD_MATRIC_FORMAT,
    "NOT_ELIGIBLE": RejectionReason.NOT_ELIGIBLE,
    "INVALID_VOTER_CREDENTIALS": RejectionReason.BAD_CODE,
    "ALREADY_VOTED": RejectionReason.ALREADY_VOTED,
    "INVALID_BALLOT": RejectionReason.INVALID_BALLOT,
    "VOTER_SESSION_EXPIRED": RejectionReason.SESSION_EXPIRED,
}


def record_rejection(election_id: uuid.UUID, code: str) -> None:
    """Count a refused attempt in its own transaction (the caller's rolls back).
    Identity-free: election and reason only."""
    reason = _REASONS.get(code)
    if reason is None:
        return
    try:
        with new_session() as db:
            db.add(
                VoteRejectionEvent(
                    election_id=election_id, reason=reason, occurred_at=datetime.now(UTC)
                )
            )
            db.commit()
    except Exception:  # statistics must never break voting
        logger.exception("could not record rejection")


def _require_open(db: Session, election: Election) -> None:
    now = db_now(db)
    if not _is_open(election, now):
        raise NOT_OPEN


def _is_open(election: Election, now: datetime) -> bool:
    """OPEN, started, and (when a closing time is set) not yet past it."""
    return (
        election.status == ElectionStatus.OPEN
        and (election.opens_at is None or election.opens_at <= now)
        and (election.closes_at is None or now < election.closes_at)
    )


# ---------------------------------------------------------------------------
# Information for the check-in page
# ---------------------------------------------------------------------------


def voting_info(db: Session, election: Election) -> VotingInfoOut:
    department = db.get_one(Department, election.department_id)
    now = db_now(db)
    is_open = _is_open(election, now)
    fields = []
    if election.voting_mode == VotingMode.OPEN:
        fields = [forms.field_out(f) for f in forms.form_fields(db, forms.get_form(db, election))]
    return VotingInfoOut(
        election_title=election.title,
        department_name=department.name,
        management_name=department.management_name,
        status=election.status,
        voting_mode=election.voting_mode,
        open=is_open,
        opens_at=election.opens_at,
        closes_at=election.closes_at,
        fields=fields,
    )


def ballot_out(db: Session, election: Election, voter_name: str, expires_at: datetime) -> BallotOut:
    rules = ballots.load_rules(db, election.id)
    candidates: dict[uuid.UUID, list[Candidate]] = {}
    for c in db.scalars(
        select(Candidate)
        .where(Candidate.election_id == election.id)
        .order_by(Candidate.display_order, Candidate.created_at)
    ):
        candidates.setdefault(c.position_id, []).append(c)
    positions = db.scalars(
        select(Position)
        .where(Position.election_id == election.id)
        .order_by(Position.display_order, Position.created_at)
    )
    return BallotOut(
        election_title=election.title,
        voter_name=voter_name,
        expires_at=expires_at,
        positions=[
            BallotPositionOut(
                id=p.id,
                title=p.title,
                description=p.description,
                max_selections=p.max_selections,
                allow_abstain=p.allow_abstain,
                unopposed=rules[p.id].unopposed,
                candidates=[
                    BallotCandidateOut(
                        id=c.id,
                        full_name=c.full_name,
                        ballot_name=c.ballot_name,
                        level=c.level,
                        photo_url=media_url(c.photo_path),
                    )
                    for c in candidates.get(p.id, [])
                ],
            )
            for p in positions
        ],
    )


# ---------------------------------------------------------------------------
# Check-in
# ---------------------------------------------------------------------------


def check_in(
    db: Session,
    election: Election,
    *,
    matric: str | None,
    voting_code: str | None,
    answers: dict[str, Any] | None,
    ip: str | None,
) -> tuple[str, BallotOut]:
    """Prove the right to vote; returns (session token, ballot)."""
    # Generous per-IP limit: a whole campus may share one address.
    enforce(f"checkin:ip:{ip}", limit=120, window_seconds=60)
    try:
        _require_open(db, election)
        if election.voting_mode == VotingMode.REGISTRY:
            data, voter_name = _check_in_registry(db, election, matric, voting_code)
        else:
            data, voter_name = _check_in_open(db, election, answers)
    except AppError as exc:
        record_rejection(election.id, exc.code)
        raise

    token = new_token()
    get_voter_session_store().put(
        hash_token(token).hex(),
        {"election_id": str(election.id), **data},
        SESSION_TTL_SECONDS,
    )
    expires_at = datetime.now(UTC) + timedelta(seconds=SESSION_TTL_SECONDS)
    return token, ballot_out(db, election, voter_name, expires_at)


def _parse(db: Session, election: Election, raw: str) -> str:
    return parse_matric(
        raw, pattern=effective_matric_pattern(db, election), accepted_codes=election.accepted_codes
    ).normalized


def _check_in_registry(
    db: Session, election: Election, matric: str | None, code: str | None
) -> tuple[dict[str, Any], str]:
    if not matric or not code:
        raise AppError(422, "MISSING_CREDENTIALS", "Enter your matric number and voting code.")
    normalized = _parse(db, election, matric)
    # Strict per-matric limit: 60-bit codes plus this make guessing hopeless.
    enforce(f"checkin:matric:{election.id}:{normalized}", limit=10, window_seconds=900)
    row = db.execute(
        select(VoterSubmission, VotingEntitlement.id, VotingEntitlement.status)
        .outerjoin(VotingEntitlement, VotingEntitlement.submission_id == VoterSubmission.id)
        .where(
            VoterSubmission.election_id == election.id,
            VoterSubmission.matric_normalized == normalized,
            VoterSubmission.status != SubmissionStatus.REJECTED,
        )
    ).first()
    if row is None or not voting_code_matches(election.id, code, row[0].voting_code_hmac):
        raise BAD_CREDENTIALS
    submission, entitlement_id, entitlement_status = row
    # The code is correct from here on, so precise messages are safe.
    if entitlement_status == EntitlementStatus.CONSUMED:
        raise ALREADY_VOTED
    if entitlement_id is None or entitlement_status != EntitlementStatus.AVAILABLE:
        raise NOT_ELIGIBLE
    return {"mode": "REGISTRY", "entitlement_id": str(entitlement_id)}, submission.full_name


def _check_in_open(
    db: Session, election: Election, answers: dict[str, Any] | None
) -> tuple[dict[str, Any], str]:
    fields = forms.form_fields(db, forms.get_form(db, election))
    clean = validate_answers(
        fields,
        answers or {},
        pattern=effective_matric_pattern(db, election),
        accepted_codes=election.accepted_codes,
    )
    enforce(f"checkin:matric:{election.id}:{clean.matric_normalized}", limit=10, window_seconds=900)
    if db.scalar(
        select(VotingEntitlement.id).where(
            VotingEntitlement.election_id == election.id,
            VotingEntitlement.matric_normalized == clean.matric_normalized,
            VotingEntitlement.status != EntitlementStatus.REVOKED,
        )
    ):
        raise ALREADY_VOTED
    identity = {
        "matric_raw": clean.matric_raw,
        "matric_normalized": clean.matric_normalized,
        "full_name": clean.full_name,
        "level": clean.level,
        "answers": clean.answers,
    }
    return {"mode": "OPEN", "identity": identity}, clean.full_name


def current_ballot(db: Session, election: Election, token: str | None) -> BallotOut:
    """Re-fetch the ballot for an existing session (e.g. after a page reload)."""
    session = _session(election, token)
    _require_open(db, election)
    if session["mode"] == "REGISTRY":
        submission = db.scalar(
            select(VoterSubmission)
            .join(VotingEntitlement, VotingEntitlement.submission_id == VoterSubmission.id)
            .where(VotingEntitlement.id == uuid.UUID(session["entitlement_id"]))
        )
        name = submission.full_name if submission else ""
    else:
        name = session["identity"]["full_name"]
    return ballot_out(db, election, name, datetime.now(UTC) + timedelta(seconds=60))


def _session(election: Election, token: str | None) -> dict[str, Any]:
    data = get_voter_session_store().get(hash_token(token).hex()) if token else None
    if data is None or data.get("election_id") != str(election.id):
        raise SESSION_EXPIRED
    return data


# ---------------------------------------------------------------------------
# Casting — the critical transaction
# ---------------------------------------------------------------------------


def cast(
    db: Session, election: Election, token: str | None, selections: list[ballots.Selection]
) -> None:
    try:
        session = _session(election, token)
        _cast(db, election, session, selections)
    except AppError as exc:
        db.rollback()
        record_rejection(election.id, exc.code)
        raise
    get_voter_session_store().delete(hash_token(token or "").hex())


def _cast(
    db: Session, election: Election, session: dict[str, Any], selections: list[ballots.Selection]
) -> None:
    # FOR SHARE: many votes proceed in parallel, but closing the election
    # (FOR UPDATE) waits for in-flight votes, and votes arriving after the
    # close see CLOSED. Every ballot is either fully in or fully out.
    db.execute(select(Election.id).where(Election.id == election.id).with_for_update(read=True))
    db.refresh(election)
    _require_open(db, election)

    # Validate before consuming the entitlement (cheap, keeps the lock short).
    choices = ballots.validate_selections(ballots.load_rules(db, election.id), selections)

    if session["mode"] == "REGISTRY":
        consumed = db.execute(
            update(VotingEntitlement)
            .where(
                VotingEntitlement.id == uuid.UUID(session["entitlement_id"]),
                VotingEntitlement.election_id == election.id,
                VotingEntitlement.status == EntitlementStatus.AVAILABLE,
            )
            .values(status=EntitlementStatus.CONSUMED)
            .returning(VotingEntitlement.id)
        ).first()
        if consumed is None:
            # Consumed by a concurrent/earlier vote, or revoked since check-in.
            status = db.scalar(
                select(VotingEntitlement.status).where(
                    VotingEntitlement.id == uuid.UUID(session["entitlement_id"])
                )
            )
            raise NOT_ELIGIBLE if status == EntitlementStatus.REVOKED else ALREADY_VOTED
    else:
        identity = session["identity"]
        submission_id = db.execute(
            pg_insert(VoterSubmission)
            .values(
                election_id=election.id,
                source=SubmissionSource.OPEN_CHECKIN,
                matric_raw=identity["matric_raw"],
                matric_normalized=identity["matric_normalized"],
                full_name=identity["full_name"],
                level=identity["level"],
                answers=identity["answers"],
                status=SubmissionStatus.ELIGIBLE,
            )
            .on_conflict_do_nothing(
                index_elements=["election_id", "matric_normalized"],
                index_where=text("status <> 'REJECTED'"),
            )
            .returning(VoterSubmission.id)
        ).scalar()
        if submission_id is None:
            raise ALREADY_VOTED
        entitlement = db.execute(
            pg_insert(VotingEntitlement)
            .values(
                election_id=election.id,
                submission_id=submission_id,
                matric_normalized=identity["matric_normalized"],
                status=EntitlementStatus.CONSUMED,
            )
            .on_conflict_do_nothing(
                index_elements=["election_id", "matric_normalized"],
                index_where=text("status <> 'REVOKED'"),
            )
            .returning(VotingEntitlement.id)
        ).scalar()
        if entitlement is None:
            raise ALREADY_VOTED

    ballots.insert_ballot(db, election.id, choices)
    db.commit()


# ---------------------------------------------------------------------------
# Turnout (counts only — never a tally before voting closes)
# ---------------------------------------------------------------------------


def _counts(db: Session, election: Election) -> tuple[int | None, int]:
    rows = dict(
        db.execute(
            select(VotingEntitlement.status, func.count())
            .where(VotingEntitlement.election_id == election.id)
            .group_by(VotingEntitlement.status)
        ).all()
    )
    voted = rows.get(EntitlementStatus.CONSUMED, 0)
    if election.voting_mode == VotingMode.REGISTRY:
        return voted + rows.get(EntitlementStatus.AVAILABLE, 0), voted
    return None, voted  # open mode: no known electorate


def turnout(db: Session, election: Election) -> TurnoutOut:
    eligible, voted = _counts(db, election)
    rejections = dict(
        db.execute(
            select(VoteRejectionEvent.reason, func.count())
            .where(VoteRejectionEvent.election_id == election.id)
            .group_by(VoteRejectionEvent.reason)
        ).all()
    )
    timeline = [
        TurnoutPoint(taken_at=s.taken_at, voted=s.voted_count)
        for s in db.scalars(
            select(TurnoutSnapshot)
            .where(TurnoutSnapshot.election_id == election.id)
            .order_by(TurnoutSnapshot.taken_at)
        )
    ]
    return TurnoutOut(
        status=election.status,
        voting_mode=election.voting_mode,
        eligible=eligible,
        voted=voted,
        turnout_percent=round(100 * voted / eligible, 1) if eligible else None,
        rejections={str(k): v for k, v in rejections.items()},
        timeline=timeline,
    )


def snapshot_turnout(db: Session) -> int:
    """Worker job: sample turnout for open elections every few minutes."""
    now = db_now(db)
    taken = 0
    for election in db.scalars(select(Election).where(Election.status == ElectionStatus.OPEN)):
        last = db.scalar(
            select(func.max(TurnoutSnapshot.taken_at)).where(
                TurnoutSnapshot.election_id == election.id
            )
        )
        if last is not None and now - last < SNAPSHOT_INTERVAL:
            continue
        eligible, voted = _counts(db, election)
        db.add(
            TurnoutSnapshot(
                election_id=election.id, taken_at=now, eligible_count=eligible, voted_count=voted
            )
        )
        taken += 1
    db.commit()
    return taken
