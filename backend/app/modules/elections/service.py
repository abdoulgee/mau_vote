import secrets
import uuid
from datetime import datetime

from sqlalchemy import case, delete, func, select
from sqlalchemy.orm import Session

from app.core import media
from app.core.errors import AppError, not_found
from app.core.matric import compile_matric_pattern
from app.modules.audit import service as audit
from app.modules.audit.service import AuditActor
from app.modules.auth.deps import Principal
from app.modules.candidates.models import Candidate
from app.modules.departments.models import Department
from app.modules.elections.models import Election, ElectionStatus, VotingMode
from app.modules.elections.schemas import ElectionCreate, ElectionUpdate, ReadinessCheck
from app.modules.positions.models import Position
from app.modules.settings import service as settings_service

# Matric codes an ELCOM may accept besides the department's own code.
MAX_EXTRA_CODES = 3
_SLUG_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def db_now(db: Session) -> datetime:
    """Current time from the database clock (not the app server, never the client).

    clock_timestamp() rather than now(): now() is frozen at transaction start.
    """
    return db.scalar(select(func.clock_timestamp()))  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Ownership-scoped lookup — the only way handlers load an election
# ---------------------------------------------------------------------------


def get_election(
    db: Session,
    election_id: uuid.UUID,
    *,
    department_id: uuid.UUID | None,
    for_update: bool = False,
) -> Election:
    """Load an election, restricted to `department_id` unless it is None.

    None is passed only on System Admin paths. Another department's election
    is reported as "not found" so its existence is not revealed.
    """
    stmt = select(Election).where(Election.id == election_id)
    if department_id is not None:
        stmt = stmt.where(Election.department_id == department_id)
    if for_update:
        stmt = stmt.with_for_update()
    election = db.scalar(stmt)
    if election is None:
        raise not_found("Election")
    return election


def get_owned_election(
    db: Session, principal: Principal, election_id: uuid.UUID, *, for_update: bool = False
) -> Election:
    scope = None if principal.is_admin else principal.own_department_id
    return get_election(db, election_id, department_id=scope, for_update=for_update)


def require_draft(election: Election) -> None:
    if election.status != ElectionStatus.DRAFT:
        raise AppError(
            409,
            "ELECTION_LOCKED",
            "This election can only be changed while it is a draft."
            + (" Unschedule it first." if election.status == ElectionStatus.SCHEDULED else ""),
        )


def check_version(election: Election, if_match: str | None) -> None:
    """Optimistic concurrency for the shared ELCOM account (If-Match: <version>)."""
    if not if_match:
        return
    try:
        expected = int(if_match.strip().removeprefix("W/").strip('"'))
    except ValueError as exc:
        raise AppError(400, "BAD_IF_MATCH", "If-Match must be the election version.") from exc
    if expected != election.version:
        raise AppError(
            409,
            "VERSION_CONFLICT",
            "Someone else changed this election. Reload to see the latest version.",
        )


def effective_matric_pattern(db: Session, election: Election) -> str:
    if election.matric_pattern:
        return election.matric_pattern
    department = db.get_one(Department, election.department_id)
    return department.matric_pattern or settings_service.default_matric_pattern(db)


def audit_election(
    db: Session,
    actor: AuditActor,
    action: str,
    election: Election,
    meta: dict[str, object] | None = None,
) -> None:
    audit.record(
        db,
        actor,
        action,
        department_id=election.department_id,
        election_id=election.id,
        target_type="election",
        target_id=election.id,
        meta=meta,
    )


# Elections that should keep a department from being deactivated.
LIVE_STATUSES = (ElectionStatus.SCHEDULED, ElectionStatus.OPEN)

_CURRENT_PRIORITY = case(
    {
        ElectionStatus.OPEN: 0,
        ElectionStatus.SCHEDULED: 1,
        ElectionStatus.CLOSED: 2,
        ElectionStatus.RESULTS_PENDING: 2,
        ElectionStatus.RESULTS_VERIFIED: 2,
        ElectionStatus.DRAFT: 3,
        ElectionStatus.PUBLISHED: 4,
    },
    value=Election.status,
    else_=9,
)


def current_election(db: Session, department_id: uuid.UUID) -> Election | None:
    """The election a department is most likely working on right now."""
    return db.scalar(
        select(Election)
        .where(Election.department_id == department_id)
        .order_by(_CURRENT_PRIORITY, Election.created_at.desc())
        .limit(1)
    )


# ---------------------------------------------------------------------------
# Writes
# ---------------------------------------------------------------------------


def _new_slug(code: str, year: int) -> str:
    suffix = "".join(secrets.choice(_SLUG_ALPHABET) for _ in range(6))
    return f"{code.lower()}-{year}-{suffix}"


def create_election(
    db: Session, actor: AuditActor, principal: Principal, data: ElectionCreate
) -> Election:
    department = db.get_one(Department, principal.own_department_id)
    slug = _new_slug(department.code, data.year)
    while db.scalar(select(Election.id).where(Election.slug == slug)):
        slug = _new_slug(department.code, data.year)

    election = Election(
        department_id=department.id,
        department_code=department.code,
        # Extra codes beyond the per-election limit are dropped (the department
        # limit is the same today, so this only guards against drift).
        accepted_codes=[department.code, *department.extra_codes][: MAX_EXTRA_CODES + 1],
        title=data.title,
        year=data.year,
        slug=slug,
        description=data.description or None,
        # Registry mode by default, so the registration link works from day one.
        voting_mode=VotingMode.REGISTRY,
        created_by=principal.user_id,
    )
    db.add(election)
    db.flush()
    # Imported here: the registry module depends on this one.
    from app.modules.voter_registry.forms import create_default_form

    create_default_form(db, election)
    audit_election(
        db, actor, "election.created", election, {"title": data.title, "year": data.year}
    )
    db.commit()
    return election


def update_election(
    db: Session,
    actor: AuditActor,
    election: Election,
    data: ElectionUpdate,
    *,
    if_match: str | None,
) -> Election:
    require_draft(election)
    check_version(election, if_match)

    # Checks that query the database come first: a query mid-way through the
    # changes below would autoflush them and bump the version twice.
    if "voting_mode" in data.model_fields_set and data.voting_mode != election.voting_mode:
        from app.modules.voter_registry.service import has_registrations

        if has_registrations(db, election):
            raise AppError(
                409,
                "MODE_LOCKED",
                "Students have already registered; the voting mode can no longer change.",
            )

    changes: dict[str, dict[str, object]] = {}

    def change(field: str, value: object) -> None:
        before = getattr(election, field)
        if before != value:
            changes[field] = {"before": before, "after": value}
            setattr(election, field, value)

    for field in sorted(data.model_fields_set):
        value = getattr(data, field)
        if field == "description":
            value = value or None
        elif field == "matric_pattern":
            value = value or None
            if value is not None:
                compile_matric_pattern(value)
        elif field == "accepted_codes":
            value = list(dict.fromkeys(value))
            if election.department_code not in value:
                raise AppError(
                    422,
                    "ACCEPTED_CODES_INVALID",
                    f"Accepted codes must include the department code {election.department_code}.",
                )
            if len(value) - 1 > MAX_EXTRA_CODES:
                raise AppError(
                    422,
                    "ACCEPTED_CODES_INVALID",
                    f"You can add at most {MAX_EXTRA_CODES} extra matric codes.",
                )
        elif field == "voting_mode" and value != election.voting_mode:
            # The OPEN-mode warning must be acknowledged again after any change.
            change("open_mode_ack_at", None)
        change(field, value)

    if election.opens_at and election.closes_at and election.closes_at <= election.opens_at:
        raise AppError(422, "INVALID_WINDOW", "Voting must close after it opens.")

    if changes:
        db.flush()
        audit_election(db, actor, "election.updated", election, {"changes": changes})
        db.commit()
    return election


def acknowledge_open_mode(db: Session, actor: AuditActor, election: Election) -> Election:
    require_draft(election)
    if election.voting_mode != VotingMode.OPEN:
        raise AppError(409, "NOT_OPEN_MODE", "This election does not use open voting.")
    election.open_mode_ack_at = db_now(db)
    audit_election(db, actor, "election.open_mode_acknowledged", election)
    db.commit()
    return election


def delete_election(db: Session, actor: AuditActor, election: Election) -> None:
    from app.modules.voter_registry.models import VoterForm, VoterFormField, VoterSubmission

    require_draft(election)
    if db.scalar(
        select(VoterSubmission.id).where(VoterSubmission.election_id == election.id).limit(1)
    ):
        raise AppError(
            409,
            "ELECTION_HAS_REGISTRATIONS",
            "Students have registered for this election, so it cannot be deleted.",
        )
    photos = list(
        db.scalars(
            select(Candidate.photo_path).where(
                Candidate.election_id == election.id, Candidate.photo_path.is_not(None)
            )
        )
    )
    audit_election(
        db, actor, "election.deleted", election, {"title": election.title, "year": election.year}
    )
    db.execute(delete(Candidate).where(Candidate.election_id == election.id))
    db.execute(delete(Position).where(Position.election_id == election.id))
    form_ids = select(VoterForm.id).where(VoterForm.election_id == election.id)
    db.execute(delete(VoterFormField).where(VoterFormField.form_id.in_(form_ids)))
    db.execute(delete(VoterForm).where(VoterForm.election_id == election.id))
    db.delete(election)
    db.commit()
    for path in photos:
        media.delete_media(path)


# ---------------------------------------------------------------------------
# Readiness (guard for DRAFT -> SCHEDULED)
# ---------------------------------------------------------------------------


def readiness(db: Session, election: Election, now: datetime) -> list[ReadinessCheck]:
    checks: list[ReadinessCheck] = []

    def check(code: str, ok: bool, message: str) -> None:
        checks.append(ReadinessCheck(code=code, ok=ok, message=message))

    check("voting_mode", election.voting_mode is not None, "Choose a voting mode.")
    if election.voting_mode == VotingMode.OPEN:
        check(
            "open_mode_ack",
            election.open_mode_ack_at is not None,
            "Acknowledge the open-voting limitations.",
        )
    if election.voting_mode == VotingMode.REGISTRY:
        from app.modules.voter_registry.forms import get_form

        form = get_form(db, election)
        check(
            "registration_window",
            not (form.closes_at and election.opens_at and form.closes_at > election.opens_at),
            "Registration must close before voting opens.",
        )

    # There is no voting window to set: scheduling makes the election public,
    # and the ELCOM starts and ends voting by hand.

    counts = dict(
        db.execute(
            select(Position.id, func.count(Candidate.id))
            .outerjoin(Candidate, Candidate.position_id == Position.id)
            .where(Position.election_id == election.id)
            .group_by(Position.id)
        ).all()
    )
    positions = list(
        db.scalars(
            select(Position)
            .where(Position.election_id == election.id)
            .order_by(Position.display_order)
        )
    )
    check("positions", bool(positions), "Add at least one position.")
    empty = [p.title for p in positions if counts.get(p.id, 0) == 0]
    check(
        "candidates",
        bool(positions) and not empty,
        "Every position needs at least one candidate"
        + (f" (missing: {', '.join(empty)})." if empty else "."),
    )
    # A single candidate for a single seat faces a YES/NO vote (D5). Otherwise
    # there must be more candidates than seats, or the vote decides nothing.
    no_contest = [
        p.title
        for p in positions
        if counts.get(p.id, 0) > 0
        and not (counts[p.id] == 1 and p.max_selections == 1)
        and counts[p.id] <= p.max_selections
    ]
    check(
        "seats",
        not no_contest,
        "Each position needs more candidates than seats"
        + (f" (check: {', '.join(no_contest)})." if no_contest else "."),
    )

    try:
        compile_matric_pattern(effective_matric_pattern(db, election))
        pattern_ok = True
    except AppError:
        pattern_ok = False
    check("matric_pattern", pattern_ok, "The matric number format is invalid.")
    return checks
