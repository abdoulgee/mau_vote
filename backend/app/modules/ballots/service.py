"""Ballot rules, validation and insertion.

Only the voting module calls insert_ballot(), inside its cast transaction.
"""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import func, insert, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.ballots.models import Ballot, BallotChoice, ChoiceKind
from app.modules.candidates.models import Candidate
from app.modules.positions.models import Position, UnopposedRule


@dataclass(frozen=True)
class PositionRules:
    id: uuid.UUID
    title: str
    max_selections: int
    allow_abstain: bool
    candidate_ids: frozenset[uuid.UUID]
    # A lone candidate for a single seat faces a YES/NO vote (D5).
    unopposed: bool


@dataclass(frozen=True)
class Choice:
    position_id: uuid.UUID
    candidate_id: uuid.UUID | None
    kind: ChoiceKind


@dataclass
class Selection:
    position_id: uuid.UUID
    candidate_ids: list[uuid.UUID] = field(default_factory=list)
    abstain: bool = False
    decision: str | None = None  # "YES" / "NO" for unopposed positions


def load_rules(db: Session, election_id: uuid.UUID) -> dict[uuid.UUID, PositionRules]:
    candidates: dict[uuid.UUID, set[uuid.UUID]] = {}
    for position_id, candidate_id in db.execute(
        select(Candidate.position_id, Candidate.id).where(Candidate.election_id == election_id)
    ):
        candidates.setdefault(position_id, set()).add(candidate_id)
    rules = {}
    for p in db.scalars(select(Position).where(Position.election_id == election_id)):
        ids = frozenset(candidates.get(p.id, set()))
        rules[p.id] = PositionRules(
            id=p.id,
            title=p.title,
            max_selections=p.max_selections,
            allow_abstain=p.allow_abstain,
            candidate_ids=ids,
            unopposed=(
                len(ids) == 1 and p.max_selections == 1 and p.unopposed_rule == UnopposedRule.YES_NO
            ),
        )
    return rules


def _invalid(message: str) -> AppError:
    return AppError(422, "INVALID_BALLOT", message)


def validate_selections(
    rules: dict[uuid.UUID, PositionRules], selections: list[Selection]
) -> list[Choice]:
    """Server-side ballot validation (spec §16). Returns the rows to store."""
    seen: set[uuid.UUID] = set()
    choices: list[Choice] = []
    for selection in selections:
        position = rules.get(selection.position_id)
        if position is None:
            raise _invalid("The ballot contains a position that is not part of this election.")
        if position.id in seen:
            raise _invalid(f"“{position.title}” appears more than once.")
        seen.add(position.id)

        if selection.abstain:
            if not position.allow_abstain:
                raise _invalid(f"You must make a choice for “{position.title}”.")
            if selection.candidate_ids or selection.decision:
                raise _invalid(f"“{position.title}”: abstain cannot be combined with a choice.")
            choices.append(Choice(position.id, None, ChoiceKind.ABSTAIN))
            continue

        if position.unopposed:
            if selection.candidate_ids or selection.decision not in ("YES", "NO"):
                raise _invalid(f"“{position.title}” is unopposed: answer Yes or No.")
            (sole,) = position.candidate_ids
            kind = ChoiceKind.CANDIDATE if selection.decision == "YES" else ChoiceKind.NO
            choices.append(Choice(position.id, sole, kind))
            continue

        if selection.decision is not None:
            raise _invalid(f"“{position.title}” is not a Yes/No question.")
        picked = selection.candidate_ids
        if not picked:
            raise _invalid(f"Make a choice for “{position.title}”.")
        if len(picked) != len(set(picked)):
            raise _invalid(f"“{position.title}”: a candidate was chosen twice.")
        if len(picked) > position.max_selections:
            raise _invalid(f"“{position.title}”: choose at most {position.max_selections}.")
        if not set(picked) <= position.candidate_ids:
            raise _invalid(f"“{position.title}”: a chosen candidate is not standing for it.")
        choices.extend(Choice(position.id, c, ChoiceKind.CANDIDATE) for c in picked)

    missing = [r.title for r in rules.values() if r.id not in seen]
    if missing:
        raise _invalid(f"Make a choice for every position (missing: {', '.join(missing)}).")
    return choices


def insert_ballot(db: Session, election_id: uuid.UUID, choices: list[Choice]) -> None:
    """Store a ballot. The caller owns the transaction (and the entitlement)."""
    ballot_id = uuid.uuid4()  # random (v4): no ordering information
    db.execute(insert(Ballot).values(id=ballot_id, election_id=election_id))
    db.execute(
        insert(BallotChoice),
        [
            {
                "ballot_id": ballot_id,
                "election_id": election_id,
                "position_id": c.position_id,
                "candidate_id": c.candidate_id,
                "kind": c.kind,
            }
            for c in choices
        ],
    )


def count_ballots(db: Session, election_id: uuid.UUID) -> int:
    return (
        db.scalar(select(func.count()).select_from(Ballot).where(Ballot.election_id == election_id))
        or 0
    )
