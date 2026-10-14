"""Results pipeline (docs/ARCHITECTURE.md §11).

    CLOSED --worker: seal -> integrity checks -> tally--> RESULTS_PENDING
           --ELCOM verify (re-tally must match)--> RESULTS_VERIFIED
           --ELCOM publish (ballot digest re-checked)--> PUBLISHED (immutable)

The tally runs only after voting has closed, over a ballot set that can no
longer change (the insert guard refuses ballots once the election is not OPEN).
"""

import hashlib
import json
import logging
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_engine, new_session
from app.core.errors import AppError
from app.modules.audit.service import SYSTEM_ACTOR, AuditActor
from app.modules.ballots.models import Ballot, BallotChoice, ChoiceKind
from app.modules.ballots.service import load_rules
from app.modules.candidates.models import Candidate
from app.modules.elections.models import Election, ElectionStatus, VotingMode
from app.modules.elections.service import audit_election, db_now
from app.modules.positions.models import Position
from app.modules.results.models import ElectionResult, ResultEntry, ResultStatus
from app.modules.voter_registry.models import EntitlementStatus, VotingEntitlement

logger = logging.getLogger("app.results")


# ---------------------------------------------------------------------------
# Seal
# ---------------------------------------------------------------------------


def seal(db: Session, election_id: uuid.UUID) -> None:
    """Scrub ordering traces that could link ballots to voters (§10.4)."""
    db.execute(select(func.mv_seal_election(election_id)))
    db.commit()
    _vacuum()


def _vacuum() -> None:
    # VACUUM removes the dead row versions the seal left behind. It cannot run
    # in a transaction and needs table ownership; with the restricted app role
    # PostgreSQL skips it with a warning, so production configures
    # MV_MAINTENANCE_DATABASE_URL (owner) for the worker.
    url = get_settings().maintenance_database_url
    try:
        if url:
            from sqlalchemy import create_engine

            engine = create_engine(url, isolation_level="AUTOCOMMIT")
        else:
            engine = get_engine().execution_options(isolation_level="AUTOCOMMIT")
        with engine.connect() as conn:
            conn.execute(
                text("VACUUM ballots, ballot_choices, voting_entitlements, voter_submissions")
            )
    except Exception:  # best effort: the seal itself already committed
        logger.warning("vacuum after seal failed", exc_info=True)


# ---------------------------------------------------------------------------
# Integrity checks and tally
# ---------------------------------------------------------------------------


def _consumed(db: Session, election_id: uuid.UUID) -> int:
    return (
        db.scalar(
            select(func.count()).where(
                VotingEntitlement.election_id == election_id,
                VotingEntitlement.status == EntitlementStatus.CONSUMED,
            )
        )
        or 0
    )


def _eligible(db: Session, election: Election) -> int | None:
    if election.voting_mode != VotingMode.REGISTRY:
        return None
    return (
        db.scalar(
            select(func.count()).where(
                VotingEntitlement.election_id == election.id,
                VotingEntitlement.status != EntitlementStatus.REVOKED,
            )
        )
        or 0
    )


def integrity_problems(db: Session, election: Election) -> list[str]:
    problems = []
    ballots = (
        db.scalar(select(func.count()).select_from(Ballot).where(Ballot.election_id == election.id))
        or 0
    )
    consumed = _consumed(db, election.id)
    if ballots != consumed:
        problems.append(
            f"{ballots} ballots but {consumed} voters marked as voted: they must be equal."
        )
    positions = (
        db.scalar(
            select(func.count()).select_from(Position).where(Position.election_id == election.id)
        )
        or 0
    )
    incomplete = db.scalar(
        text(
            "SELECT count(*) FROM ballots b WHERE b.election_id = :e AND"
            " (SELECT count(DISTINCT c.position_id) FROM ballot_choices c"
            "  WHERE c.ballot_id = b.id) <> :n"
        ),
        {"e": election.id, "n": positions},
    )
    if incomplete:
        problems.append(f"{incomplete} ballots do not cover every position exactly once.")
    malformed = db.scalar(
        text(
            "SELECT count(*) FROM ("
            "  SELECT c.ballot_id, c.position_id, count(*) AS n,"
            "         bool_or(c.kind = 'ABSTAIN') AS abstained"
            "  FROM ballot_choices c WHERE c.election_id = :e GROUP BY 1, 2"
            ") t JOIN positions p ON p.id = t.position_id"
            " WHERE (t.abstained AND t.n > 1) OR t.n > p.max_selections"
        ),
        {"e": election.id},
    )
    if malformed:
        problems.append(f"{malformed} ballot entries have too many or contradictory choices.")
    return problems


def ballot_digest(db: Session, election_id: uuid.UUID) -> str:
    """SHA-256 over every choice, in a canonical order independent of storage."""
    digest = hashlib.sha256()
    rows = db.execute(
        select(
            BallotChoice.ballot_id,
            BallotChoice.position_id,
            BallotChoice.candidate_id,
            BallotChoice.kind,
        )
        .where(BallotChoice.election_id == election_id)
        .order_by(
            BallotChoice.ballot_id,
            BallotChoice.position_id,
            BallotChoice.candidate_id.nulls_first(),
            BallotChoice.kind,
        )
    )
    for ballot_id, position_id, candidate_id, kind in rows:
        digest.update(f"{ballot_id}|{position_id}|{candidate_id or ''}|{kind.value}\n".encode())
    return digest.hexdigest()


@dataclass
class TallyRow:
    candidate_id: uuid.UUID | None
    kind: ChoiceKind
    votes: int
    rank: int | None = None
    is_winner: bool = False
    is_tie: bool = False


def _decide(rows: list[TallyRow], seats: int) -> None:
    """Plurality: the top `seats` win. A tie at the cut-off declares no
    winner for the contested seats (D6) — the ELCOM resolves it off-platform."""
    ordered = sorted(rows, key=lambda r: -r.votes)
    distinct = sorted({r.votes for r in ordered}, reverse=True)
    for r in ordered:
        r.rank = distinct.index(r.votes) + 1
    if not ordered:
        return
    cutoff = ordered[min(seats, len(ordered)) - 1].votes
    above = [r for r in ordered if r.votes > cutoff]
    at_cutoff = [r for r in ordered if r.votes == cutoff]
    for r in above:
        r.is_winner = True
    if len(above) + len(at_cutoff) <= seats:
        for r in at_cutoff:
            r.is_winner = True
    else:
        for r in at_cutoff:
            r.is_tie = True


def tally(db: Session, election: Election) -> dict[str, Any]:
    """Count the ballots and build the canonical result document."""
    counts: dict[tuple[uuid.UUID, uuid.UUID | None, ChoiceKind], int] = defaultdict(int)
    for position_id, candidate_id, kind, n in db.execute(
        select(BallotChoice.position_id, BallotChoice.candidate_id, BallotChoice.kind, func.count())
        .where(BallotChoice.election_id == election.id)
        .group_by(BallotChoice.position_id, BallotChoice.candidate_id, BallotChoice.kind)
    ):
        counts[(position_id, candidate_id, kind)] = n

    rules = load_rules(db, election.id)
    candidates = {
        c.id: c for c in db.scalars(select(Candidate).where(Candidate.election_id == election.id))
    }
    total = (
        db.scalar(select(func.count()).select_from(Ballot).where(Ballot.election_id == election.id))
        or 0
    )
    eligible = _eligible(db, election)

    positions_doc = []
    for position in db.scalars(
        select(Position)
        .where(Position.election_id == election.id)
        .order_by(Position.display_order, Position.created_at)
    ):
        rule = rules[position.id]
        abstentions = counts.get((position.id, None, ChoiceKind.ABSTAIN), 0)
        ordered_candidates = sorted(
            (candidates[c] for c in rule.candidate_ids),
            key=lambda c: (c.display_order, c.full_name),
        )
        doc: dict[str, Any] = {
            "id": str(position.id),
            "title": position.title,
            "seats": position.max_selections,
            "unopposed": rule.unopposed,
            "abstentions": abstentions,
        }
        if rule.unopposed:
            (candidate,) = ordered_candidates
            yes = counts.get((position.id, candidate.id, ChoiceKind.CANDIDATE), 0)
            no = counts.get((position.id, candidate.id, ChoiceKind.NO), 0)
            doc |= {
                "yes": yes,
                "no": no,
                "tie": yes == no,
                "candidates": [
                    {
                        "id": str(candidate.id),
                        "name": candidate.full_name,
                        "ballot_name": candidate.ballot_name,
                        "votes": yes,
                        "rank": 1,
                        "is_winner": yes > no,
                        "is_tie": yes == no,
                    }
                ],
            }
        else:
            rows = [
                TallyRow(
                    c.id,
                    ChoiceKind.CANDIDATE,
                    counts.get((position.id, c.id, ChoiceKind.CANDIDATE), 0),
                )
                for c in ordered_candidates
            ]
            _decide(rows, position.max_selections)
            by_id = {r.candidate_id: r for r in rows}
            doc |= {
                "tie": any(r.is_tie for r in rows),
                "candidates": [
                    {
                        "id": str(c.id),
                        "name": c.full_name,
                        "ballot_name": c.ballot_name,
                        "votes": by_id[c.id].votes,
                        "rank": by_id[c.id].rank,
                        "is_winner": by_id[c.id].is_winner,
                        "is_tie": by_id[c.id].is_tie,
                    }
                    for c in sorted(
                        ordered_candidates, key=lambda c: (-by_id[c.id].votes, c.full_name)
                    )
                ],
            }
        positions_doc.append(doc)

    return {
        "election_id": str(election.id),
        "title": election.title,
        "year": election.year,
        "department_code": election.department_code,
        "voting_mode": election.voting_mode.value if election.voting_mode else None,
        "total_ballots": total,
        "eligible": eligible,
        "turnout_percent": round(100 * total / eligible, 1) if eligible else None,
        "ballot_digest": ballot_digest(db, election.id),
        "positions": positions_doc,
    }


def result_hash(document: dict[str, Any]) -> str:
    canonical = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _entries(result: ElectionResult, document: dict[str, Any]) -> list[ResultEntry]:
    entries = []
    for p in document["positions"]:
        position_id = uuid.UUID(p["id"])
        for c in p["candidates"]:
            entries.append(
                ResultEntry(
                    result_id=result.id,
                    position_id=position_id,
                    candidate_id=uuid.UUID(c["id"]),
                    kind=ChoiceKind.CANDIDATE,
                    votes=c["votes"],
                    rank=c["rank"],
                    is_winner=c["is_winner"],
                    is_tie=c["is_tie"],
                )
            )
        if p["unopposed"]:
            entries.append(
                ResultEntry(
                    result_id=result.id,
                    position_id=position_id,
                    candidate_id=uuid.UUID(p["candidates"][0]["id"]),
                    kind=ChoiceKind.NO,
                    votes=p["no"],
                )
            )
        entries.append(
            ResultEntry(
                result_id=result.id,
                position_id=position_id,
                candidate_id=None,
                kind=ChoiceKind.ABSTAIN,
                votes=p["abstentions"],
            )
        )
    return entries


# ---------------------------------------------------------------------------
# Worker: CLOSED -> RESULTS_PENDING
# ---------------------------------------------------------------------------


def get_result(db: Session, election_id: uuid.UUID) -> ElectionResult | None:
    return db.scalar(select(ElectionResult).where(ElectionResult.election_id == election_id))


def close_out(db: Session, election_id: uuid.UUID) -> ResultStatus | None:
    """Seal, check and tally one closed election. Idempotent."""
    from app.modules.elections.lifecycle import Action, transition

    election = db.get(Election, election_id)
    if election is None or election.status != ElectionStatus.CLOSED:
        return None
    if election.sealed_at is None:
        seal(db, election_id)

    db.execute(select(Election.id).where(Election.id == election_id).with_for_update())
    db.refresh(election)
    if election.status != ElectionStatus.CLOSED:
        db.rollback()
        return None
    existing = get_result(db, election_id)
    if existing is not None and existing.status != ResultStatus.FAILED:
        db.rollback()
        return existing.status

    now = db_now(db)
    problems = integrity_problems(db, election)
    total = (
        db.scalar(select(func.count()).select_from(Ballot).where(Ballot.election_id == election_id))
        or 0
    )
    result = existing or ElectionResult(election_id=election_id)
    result.total_ballots = total
    result.consumed_count = _consumed(db, election_id)
    result.eligible_count = _eligible(db, election)
    result.computed_at = now
    result.problems = problems
    if problems:
        result.status = ResultStatus.FAILED
        db.add(result)
        if existing is None:  # alert once, not on every worker tick
            audit_election(
                db, SYSTEM_ACTOR, "results.integrity_failed", election, {"problems": problems}
            )
        db.commit()
        logger.error("integrity check failed", extra={"election_id": str(election_id)})
        return ResultStatus.FAILED

    document = tally(db, election)
    result.status = ResultStatus.DRAFT
    result.snapshot = document
    result.ballot_digest = document["ballot_digest"]
    result.result_hash = result_hash(document)
    db.add(result)
    db.flush()
    db.add_all(_entries(result, document))
    audit_election(
        db,
        SYSTEM_ACTOR,
        "results.computed",
        election,
        {"total_ballots": total, "result_hash": result.result_hash},
    )
    db.commit()
    transition(db, election_id, Action.TALLY, SYSTEM_ACTOR, role=None, department_id=None)
    return ResultStatus.DRAFT


def process_closed(db: Session) -> int:
    """Worker job: close out every CLOSED election that has no results yet."""
    pending = list(
        db.scalars(
            select(Election.id)
            .outerjoin(ElectionResult, ElectionResult.election_id == Election.id)
            .where(Election.status == ElectionStatus.CLOSED, ElectionResult.id.is_(None))
        )
    )
    db.rollback()
    done = 0
    for election_id in pending:
        try:
            with new_session() as session:
                if close_out(session, election_id) is not None:
                    done += 1
        except Exception:
            logger.exception("close-out failed", extra={"election_id": str(election_id)})
    return done


def recheck_all(db: Session) -> list[tuple[Election, list[str]]]:
    """Read-only re-check of every counted election, e.g. on a restored backup:
    ballots still match the voters marked as voted, the ballot set still has
    the stored digest, and a fresh count reproduces the stored result hash."""
    checked = []
    rows = db.execute(
        select(Election, ElectionResult)
        .join(ElectionResult, ElectionResult.election_id == Election.id)
        .where(ElectionResult.status != ResultStatus.FAILED)
        .order_by(Election.created_at)
    ).all()
    for election, result in rows:
        problems = integrity_problems(db, election)
        if ballot_digest(db, election.id) != result.ballot_digest:
            problems.append("The ballots no longer match the stored ballot digest.")
        if result_hash(tally(db, election)) != result.result_hash:
            problems.append("Re-counting the ballots does not reproduce the stored result hash.")
        checked.append((election, problems))
    db.rollback()
    return checked


# ---------------------------------------------------------------------------
# Verification and publication (called by the lifecycle under the row lock)
# ---------------------------------------------------------------------------


def _require_result(db: Session, election: Election, status: ResultStatus) -> ElectionResult:
    result = db.scalar(
        select(ElectionResult).where(ElectionResult.election_id == election.id).with_for_update()
    )
    if result is None or result.status != status:
        raise AppError(409, "RESULTS_NOT_READY", "The results are not in the expected state.")
    return result


def verify(
    db: Session, election: Election, actor: AuditActor, note: str | None, now: datetime
) -> dict[str, Any]:
    """Re-run the tally from the ballots; it must reproduce the stored result."""
    result = _require_result(db, election, ResultStatus.DRAFT)
    recomputed = result_hash(tally(db, election))
    if recomputed != result.result_hash:
        raise AppError(
            409,
            "RESULTS_MISMATCH",
            "Re-counting the ballots did not reproduce the stored results. Do not publish;"
            " contact the System Administrator.",
            {"stored": result.result_hash, "recomputed": recomputed},
        )
    result.status = ResultStatus.VERIFIED
    result.verified_by = actor.user_id
    result.verified_at = now
    result.verification_note = note
    return {"result_hash": result.result_hash, "note": note}


def publish(db: Session, election: Election, actor: AuditActor, now: datetime) -> dict[str, Any]:
    """The ballot set must be exactly the one that was verified."""
    result = _require_result(db, election, ResultStatus.VERIFIED)
    if ballot_digest(db, election.id) != result.ballot_digest:
        raise AppError(
            409,
            "BALLOTS_CHANGED",
            "The ballots no longer match the verified results. Publication was blocked.",
        )
    result.status = ResultStatus.PUBLISHED
    result.published_by = actor.user_id
    result.published_at = now
    election.published_at = now
    return {"result_hash": result.result_hash, "ballot_digest": result.ballot_digest}
