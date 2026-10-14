import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import media
from app.core.errors import conflict, not_found
from app.core.matric import parse_matric
from app.modules.audit.service import AuditActor
from app.modules.candidates.models import Candidate
from app.modules.candidates.schemas import CandidateCreate, CandidateUpdate
from app.modules.elections.models import Election
from app.modules.elections.service import audit_election, effective_matric_pattern, require_draft
from app.modules.positions.service import get_position

MATRIC_TAKEN = (
    "CANDIDATE_MATRIC_TAKEN",
    "This student is already a candidate in this election."
    " A student may stand for one position only.",
)


def get_candidate(db: Session, election: Election, candidate_id: uuid.UUID) -> Candidate:
    candidate = db.scalar(
        select(Candidate).where(Candidate.id == candidate_id, Candidate.election_id == election.id)
    )
    if candidate is None:
        raise not_found("Candidate")
    return candidate


def _normalize_matric(db: Session, election: Election, raw: str | None) -> str | None:
    """Candidates are students of this department, so their matric numbers
    obey the same department-code rule as voters'."""
    if not raw:
        return None
    return parse_matric(
        raw,
        pattern=effective_matric_pattern(db, election),
        accepted_codes=election.accepted_codes,
    ).normalized


def _matric_taken(
    db: Session, election: Election, matric: str, exclude: uuid.UUID | None = None
) -> bool:
    stmt = select(Candidate.id).where(
        Candidate.election_id == election.id, Candidate.matric_normalized == matric
    )
    if exclude is not None:
        stmt = stmt.where(Candidate.id != exclude)
    return db.scalar(stmt) is not None


def _next_order(db: Session, position_id: uuid.UUID) -> int:
    current = db.scalar(
        select(func.max(Candidate.display_order)).where(Candidate.position_id == position_id)
    )
    return 0 if current is None else current + 1


def create_candidate(
    db: Session, actor: AuditActor, election: Election, data: CandidateCreate
) -> Candidate:
    require_draft(election)
    position = get_position(db, election, data.position_id)
    matric = _normalize_matric(db, election, data.matric)
    if matric and _matric_taken(db, election, matric):
        raise conflict(*MATRIC_TAKEN)
    candidate = Candidate(
        election_id=election.id,
        position_id=position.id,
        full_name=data.full_name,
        ballot_name=data.ballot_name or None,
        matric_normalized=matric,
        level=data.level or None,
        manifesto=data.manifesto or None,
        display_order=_next_order(db, position.id),
    )
    db.add(candidate)
    db.flush()
    audit_election(
        db,
        actor,
        "candidate.created",
        election,
        {
            "candidate_id": candidate.id,
            "full_name": candidate.full_name,
            "position": position.title,
        },
    )
    db.commit()
    return candidate


def update_candidate(
    db: Session,
    actor: AuditActor,
    election: Election,
    candidate_id: uuid.UUID,
    data: CandidateUpdate,
) -> Candidate:
    require_draft(election)
    candidate = get_candidate(db, election, candidate_id)
    changes: dict[str, dict[str, object]] = {}

    def change(field: str, value: object) -> None:
        before = getattr(candidate, field)
        if before != value:
            changes[field] = {"before": before, "after": value}
            setattr(candidate, field, value)

    for field in sorted(data.model_fields_set):
        value = getattr(data, field)
        if field == "position_id":
            position = get_position(db, election, value)
            if position.id != candidate.position_id:
                change("position_id", position.id)
                change("display_order", _next_order(db, position.id))
        elif field == "matric":
            matric = _normalize_matric(db, election, value)
            if matric and _matric_taken(db, election, matric, exclude=candidate.id):
                raise conflict(*MATRIC_TAKEN)
            change("matric_normalized", matric)
        elif field == "full_name":
            change(field, value)
        else:
            change(field, value or None)  # empty optional text is stored as NULL

    if changes:
        # Matric numbers are personal data; record only that they changed.
        if "matric_normalized" in changes:
            changes["matric_normalized"] = {"changed": True}
        db.flush()
        audit_election(
            db,
            actor,
            "candidate.updated",
            election,
            {"candidate_id": candidate.id, "changes": changes},
        )
        db.commit()
    return candidate


def delete_candidate(
    db: Session, actor: AuditActor, election: Election, candidate_id: uuid.UUID
) -> None:
    require_draft(election)
    candidate = get_candidate(db, election, candidate_id)
    photo = candidate.photo_path
    audit_election(
        db,
        actor,
        "candidate.deleted",
        election,
        {"candidate_id": candidate.id, "full_name": candidate.full_name},
    )
    db.delete(candidate)
    db.commit()
    media.delete_media(photo)


def set_photo(
    db: Session, actor: AuditActor, election: Election, candidate_id: uuid.UUID, data: bytes | None
) -> Candidate:
    """Replace (data) or remove (None) a candidate's photo."""
    require_draft(election)
    candidate = get_candidate(db, election, candidate_id)
    old = candidate.photo_path
    new = media.save_candidate_photo(data) if data is not None else None
    try:
        candidate.photo_path = new
        audit_election(
            db,
            actor,
            "candidate.photo_updated" if new else "candidate.photo_removed",
            election,
            {"candidate_id": candidate.id},
        )
        db.commit()
    except Exception:
        db.rollback()
        media.delete_media(new)
        raise
    media.delete_media(old)
    return candidate
