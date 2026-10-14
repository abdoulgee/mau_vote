import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, conflict, not_found
from app.modules.audit.service import AuditActor
from app.modules.candidates.models import Candidate
from app.modules.elections.models import Election
from app.modules.elections.service import audit_election, require_draft
from app.modules.positions.models import Position
from app.modules.positions.schemas import PositionCreate, PositionUpdate


def get_position(db: Session, election: Election, position_id: uuid.UUID) -> Position:
    """A position *of this election*; anything else is "not found"."""
    position = db.scalar(
        select(Position).where(Position.id == position_id, Position.election_id == election.id)
    )
    if position is None:
        raise not_found("Position")
    return position


def _title_taken(
    db: Session, election: Election, title: str, exclude: uuid.UUID | None = None
) -> bool:
    stmt = select(Position.id).where(
        Position.election_id == election.id, func.lower(Position.title) == title.lower()
    )
    if exclude is not None:
        stmt = stmt.where(Position.id != exclude)
    return db.scalar(stmt) is not None


def _next_order(db: Session, election: Election) -> int:
    current = db.scalar(
        select(func.max(Position.display_order)).where(Position.election_id == election.id)
    )
    return 0 if current is None else current + 1


TITLE_TAKEN = ("POSITION_TITLE_TAKEN", "This election already has a position with that title.")


def create_position(
    db: Session, actor: AuditActor, election: Election, data: PositionCreate
) -> Position:
    require_draft(election)
    if _title_taken(db, election, data.title):
        raise conflict(*TITLE_TAKEN)
    position = Position(
        election_id=election.id,
        title=data.title,
        description=data.description or None,
        max_selections=data.max_selections,
        allow_abstain=data.allow_abstain,
        display_order=_next_order(db, election),
    )
    db.add(position)
    db.flush()
    audit_election(
        db,
        actor,
        "position.created",
        election,
        {"position_id": position.id, "title": position.title},
    )
    db.commit()
    return position


def update_position(
    db: Session, actor: AuditActor, election: Election, position_id: uuid.UUID, data: PositionUpdate
) -> Position:
    require_draft(election)
    position = get_position(db, election, position_id)
    if data.title is not None and _title_taken(db, election, data.title, exclude=position.id):
        raise conflict(*TITLE_TAKEN)
    changes = {}
    for field in sorted(data.model_fields_set):
        value = getattr(data, field)
        if field == "description":
            value = value or None
        if getattr(position, field) != value:
            changes[field] = {"before": getattr(position, field), "after": value}
            setattr(position, field, value)
    if changes:
        db.flush()
        audit_election(
            db,
            actor,
            "position.updated",
            election,
            {"position_id": position.id, "changes": changes},
        )
        db.commit()
    return position


def delete_position(
    db: Session, actor: AuditActor, election: Election, position_id: uuid.UUID
) -> None:
    require_draft(election)
    position = get_position(db, election, position_id)
    if db.scalar(select(Candidate.id).where(Candidate.position_id == position.id).limit(1)):
        raise AppError(
            409, "POSITION_HAS_CANDIDATES", "Remove or move this position's candidates first."
        )
    audit_election(
        db,
        actor,
        "position.deleted",
        election,
        {"position_id": position.id, "title": position.title},
    )
    db.delete(position)
    db.commit()


def reorder_positions(
    db: Session, actor: AuditActor, election: Election, ordered_ids: list[uuid.UUID]
) -> None:
    require_draft(election)
    positions = {
        p.id: p for p in db.scalars(select(Position).where(Position.election_id == election.id))
    }
    if len(ordered_ids) != len(set(ordered_ids)) or set(ordered_ids) != set(positions):
        raise AppError(422, "INVALID_ORDER", "Send every position of this election exactly once.")
    for index, position_id in enumerate(ordered_ids):
        positions[position_id].display_order = index
    audit_election(db, actor, "position.reordered", election, {"order": ordered_ids})
    db.commit()


def copy_positions(db: Session, actor: AuditActor, election: Election, source: Election) -> int:
    """Copy position definitions (not candidates) from another election of
    the same department; titles that already exist are skipped."""
    require_draft(election)
    if source.id == election.id:
        raise AppError(422, "INVALID_SOURCE", "Choose a different election to copy from.")
    order = _next_order(db, election)
    copied = 0
    for original in db.scalars(
        select(Position)
        .where(Position.election_id == source.id)
        .order_by(Position.display_order, Position.created_at)
    ):
        if _title_taken(db, election, original.title):
            continue
        db.add(
            Position(
                election_id=election.id,
                title=original.title,
                description=original.description,
                max_selections=original.max_selections,
                allow_abstain=original.allow_abstain,
                unopposed_rule=original.unopposed_rule,
                display_order=order + copied,
            )
        )
        copied += 1
    db.flush()
    audit_election(
        db,
        actor,
        "position.copied",
        election,
        {"source_election_id": source.id, "copied": copied},
    )
    db.commit()
    return copied
