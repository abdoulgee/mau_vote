import csv
import io
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found
from app.core.matric import MatricError, parse_matric
from app.core.rate_limit import enforce
from app.core.schemas import Page, contains_pattern
from app.core.security import new_voting_code, voting_code_hmac, voting_code_matches
from app.modules.audit.service import AuditActor
from app.modules.elections.models import Election, ElectionStatus
from app.modules.elections.service import audit_election, db_now, effective_matric_pattern
from app.modules.voter_registry import forms
from app.modules.voter_registry.fields import masked_answers, validate_answers
from app.modules.voter_registry.models import (
    EntitlementStatus,
    SubmissionSource,
    SubmissionStatus,
    VoterFormField,
    VoterSubmission,
    VotingEntitlement,
)
from app.modules.voter_registry.schemas import (
    BulkReviewOut,
    RegistrySummary,
    StatusLookupOut,
    VoterOut,
)

ALREADY_REGISTERED = AppError(
    409,
    "ALREADY_REGISTERED",
    "This matric number is already registered for this election."
    " If you did not register it, contact your ELCOM.",
)
NO_MATCH = AppError(
    404, "NOT_REGISTERED", "No registration matches this matric number and voting code."
)
# Approving or adding voters stops when voting starts (D3); revoking unused
# entitlements stays possible while voting is open.
REVIEW_STATUSES = (ElectionStatus.DRAFT, ElectionStatus.SCHEDULED)
REJECT_STATUSES = (ElectionStatus.DRAFT, ElectionStatus.SCHEDULED, ElectionStatus.OPEN)


def lock_election_shared(db: Session, election: Election) -> Election:
    """FOR SHARE on the election row: serializes with lifecycle transitions
    (which take FOR UPDATE) while letting many registrations run concurrently."""
    db.execute(select(Election.id).where(Election.id == election.id).with_for_update(read=True))
    db.refresh(election)
    return election


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------
# Public: registration and status lookup
# ---------------------------------------------------------------------------


def register(
    db: Session, election: Election, answers: dict[str, Any], *, ip: str | None
) -> tuple[VoterSubmission, str]:
    enforce(f"register:ip:{ip}", limit=30, window_seconds=60)
    lock_election_shared(db, election)
    form = forms.get_form(db, election)
    if not forms.is_accepting(form, election, db_now(db)):
        raise AppError(409, "REGISTRATION_CLOSED", "Registration for this election is not open.")

    fields = forms.form_fields(db, form)
    clean = validate_answers(
        fields,
        answers,
        pattern=effective_matric_pattern(db, election),
        accepted_codes=election.accepted_codes,
    )
    enforce(f"register:matric:{election.id}:{clean.matric_normalized}", limit=5, window_seconds=900)

    if db.scalar(
        select(VoterSubmission.id).where(
            VoterSubmission.election_id == election.id,
            VoterSubmission.matric_normalized == clean.matric_normalized,
            VoterSubmission.status != SubmissionStatus.REJECTED,
        )
    ):
        raise ALREADY_REGISTERED

    code = new_voting_code()
    status = SubmissionStatus.ELIGIBLE if form.auto_approve else SubmissionStatus.PENDING
    submission = VoterSubmission(
        election_id=election.id,
        source=SubmissionSource.REGISTRY_FORM,
        matric_raw=clean.matric_raw,
        matric_normalized=clean.matric_normalized,
        full_name=clean.full_name,
        level=clean.level,
        answers=clean.answers,
        status=status,
        voting_code_hmac=voting_code_hmac(election.id, code),
    )
    db.add(submission)
    try:
        db.flush()
    except IntegrityError as exc:  # lost a race with an identical registration
        db.rollback()
        raise ALREADY_REGISTERED from exc
    if status == SubmissionStatus.ELIGIBLE:
        _grant_entitlement(db, submission)
    if form.schema_locked_at is None:
        form.schema_locked_at = db_now(db)
    db.commit()
    return submission, code


def lookup_status(
    db: Session, election: Election, matric: str, code: str, *, ip: str | None
) -> StatusLookupOut:
    enforce(f"status:ip:{ip}", limit=60, window_seconds=60)
    try:
        normalized = parse_matric(
            matric,
            pattern=effective_matric_pattern(db, election),
            accepted_codes=election.accepted_codes,
        ).normalized
    except MatricError as exc:
        raise NO_MATCH from exc
    enforce(f"status:matric:{election.id}:{normalized}", limit=10, window_seconds=900)
    submission = db.scalar(
        select(VoterSubmission)
        .where(
            VoterSubmission.election_id == election.id,
            VoterSubmission.matric_normalized == normalized,
            VoterSubmission.source == SubmissionSource.REGISTRY_FORM,
        )
        .order_by(VoterSubmission.created_at.desc())
        .limit(1)
    )
    if submission is None or not voting_code_matches(
        election.id, code, submission.voting_code_hmac
    ):
        raise NO_MATCH
    return StatusLookupOut(
        status=submission.status,
        full_name=submission.full_name,
        rejection_reason=submission.rejection_reason,
        has_voted=_entitlement_status(db, submission) == EntitlementStatus.CONSUMED,
    )


# ---------------------------------------------------------------------------
# Entitlements
# ---------------------------------------------------------------------------


def _grant_entitlement(db: Session, submission: VoterSubmission) -> VotingEntitlement:
    entitlement = VotingEntitlement(
        election_id=submission.election_id,
        submission_id=submission.id,
        matric_normalized=submission.matric_normalized,
        status=EntitlementStatus.AVAILABLE,
    )
    db.add(entitlement)
    db.flush()
    return entitlement


def _entitlement_status(db: Session, submission: VoterSubmission) -> EntitlementStatus | None:
    return db.scalar(
        select(VotingEntitlement.status).where(VotingEntitlement.submission_id == submission.id)
    )


# ---------------------------------------------------------------------------
# ELCOM review
# ---------------------------------------------------------------------------


def get_submission(
    db: Session, election: Election, submission_id: uuid.UUID, *, for_update: bool = False
) -> VoterSubmission:
    stmt = select(VoterSubmission).where(
        VoterSubmission.id == submission_id, VoterSubmission.election_id == election.id
    )
    if for_update:
        stmt = stmt.with_for_update()
    submission = db.scalar(stmt)
    if submission is None:
        raise not_found("Voter")
    return submission


def _approve(db: Session, actor: AuditActor, submission: VoterSubmission) -> None:
    if submission.status != SubmissionStatus.PENDING:
        raise AppError(409, "NOT_PENDING", "Only pending registrations can be approved.")
    submission.status = SubmissionStatus.ELIGIBLE
    submission.reviewed_by = actor.user_id
    submission.reviewed_at = _now()
    _grant_entitlement(db, submission)


def _reject(db: Session, actor: AuditActor, submission: VoterSubmission, reason: str) -> None:
    if submission.status == SubmissionStatus.REJECTED:
        raise AppError(409, "ALREADY_REJECTED", "This registration is already rejected.")
    # Conditional update: races safely with a vote being cast at the same moment.
    revoked = db.execute(
        update(VotingEntitlement)
        .where(
            VotingEntitlement.submission_id == submission.id,
            VotingEntitlement.status == EntitlementStatus.AVAILABLE,
        )
        .values(status=EntitlementStatus.REVOKED)
    ).rowcount  # type: ignore[attr-defined]
    if not revoked and _entitlement_status(db, submission) == EntitlementStatus.CONSUMED:
        raise AppError(
            409,
            "ALREADY_VOTED",
            "This voter has already voted; the ballot cannot be identified or removed."
            " Mark the registration as disputed instead.",
        )
    submission.status = SubmissionStatus.REJECTED
    submission.rejection_reason = reason
    submission.reviewed_by = actor.user_id
    submission.reviewed_at = _now()


def _review_guard(election: Election, allowed: tuple[ElectionStatus, ...]) -> None:
    if election.status not in allowed:
        raise AppError(
            409,
            "REGISTRY_FROZEN",
            "The voter registry can no longer be changed this way (voting has started or ended).",
        )


def approve(
    db: Session, actor: AuditActor, election: Election, submission_id: uuid.UUID
) -> VoterSubmission:
    lock_election_shared(db, election)
    _review_guard(election, REVIEW_STATUSES)
    submission = get_submission(db, election, submission_id, for_update=True)
    _approve(db, actor, submission)
    audit_election(db, actor, "voter.approved", election, {"voter_id": submission.id})
    db.commit()
    return submission


def reject(
    db: Session, actor: AuditActor, election: Election, submission_id: uuid.UUID, reason: str
) -> VoterSubmission:
    lock_election_shared(db, election)
    _review_guard(election, REJECT_STATUSES)
    submission = get_submission(db, election, submission_id, for_update=True)
    _reject(db, actor, submission, reason)
    audit_election(
        db, actor, "voter.rejected", election, {"voter_id": submission.id, "reason": reason}
    )
    db.commit()
    return submission


def bulk_review(
    db: Session,
    actor: AuditActor,
    election: Election,
    action: str,
    ids: list[uuid.UUID],
    reason: str | None,
) -> BulkReviewOut:
    lock_election_shared(db, election)
    _review_guard(election, REVIEW_STATUSES if action == "approve" else REJECT_STATUSES)
    updated, skipped = 0, []
    for submission_id in dict.fromkeys(ids):
        savepoint = db.begin_nested()
        try:
            submission = get_submission(db, election, submission_id, for_update=True)
            if action == "approve":
                _approve(db, actor, submission)
            else:
                _reject(db, actor, submission, reason or "")
            savepoint.commit()
            updated += 1
        except AppError as exc:
            savepoint.rollback()
            skipped.append({"id": str(submission_id), "reason": exc.message})
    audit_election(
        db,
        actor,
        f"voter.bulk_{'approved' if action == 'approve' else 'rejected'}",
        election,
        {"updated": updated, "skipped": len(skipped), "reason": reason},
    )
    db.commit()
    return BulkReviewOut(updated=updated, skipped=skipped)


def dispute(
    db: Session, actor: AuditActor, election: Election, submission_id: uuid.UUID, reason: str
) -> VoterSubmission:
    """Flag a registration (typically one that has already voted) for follow-up."""
    if election.status == ElectionStatus.CANCELLED:
        raise AppError(409, "ELECTION_CANCELLED", "This election was cancelled.")
    submission = get_submission(db, election, submission_id, for_update=True)
    submission.disputed = True
    submission.dispute_reason = reason
    audit_election(
        db, actor, "voter.disputed", election, {"voter_id": submission.id, "reason": reason}
    )
    db.commit()
    return submission


def reissue_code(
    db: Session, actor: AuditActor, election: Election, submission_id: uuid.UUID
) -> str:
    """New voting code for a student who lost theirs (ELCOM verifies them in person)."""
    lock_election_shared(db, election)
    _review_guard(election, REJECT_STATUSES)
    submission = get_submission(db, election, submission_id, for_update=True)
    if (
        submission.source != SubmissionSource.REGISTRY_FORM
        or submission.status == SubmissionStatus.REJECTED
    ):
        raise AppError(409, "CANNOT_REISSUE", "No voting code can be issued for this record.")
    if _entitlement_status(db, submission) == EntitlementStatus.CONSUMED:
        raise AppError(409, "ALREADY_VOTED", "This voter has already voted.")
    code = new_voting_code()
    submission.voting_code_hmac = voting_code_hmac(election.id, code)
    submission.code_reissue_count += 1
    audit_election(
        db,
        actor,
        "voter.code_reissued",
        election,
        {"voter_id": submission.id, "reissue_count": submission.code_reissue_count},
    )
    db.commit()
    return code


def reveal(
    db: Session, actor: AuditActor, election: Election, submission_id: uuid.UUID
) -> dict[str, Any]:
    submission = get_submission(db, election, submission_id)
    audit_election(db, actor, "voter.contact_revealed", election, {"voter_id": submission.id})
    db.commit()
    return submission.answers


# ---------------------------------------------------------------------------
# Listing, summary, export
# ---------------------------------------------------------------------------


def _voted_expr():  # type: ignore[no-untyped-def]
    return VotingEntitlement.status == EntitlementStatus.CONSUMED


def _voter_query(
    election: Election,
    *,
    status: SubmissionStatus | None,
    voted: bool | None,
    q: str | None,
    level: str | None,
    disputed: bool | None,
) -> "Select[VoterSubmission, EntitlementStatus]":
    stmt = (
        select(VoterSubmission, VotingEntitlement.status)
        .outerjoin(VotingEntitlement, VotingEntitlement.submission_id == VoterSubmission.id)
        .where(VoterSubmission.election_id == election.id)
    )
    if status is not None:
        stmt = stmt.where(VoterSubmission.status == status)
    if voted is True:
        stmt = stmt.where(_voted_expr())
    elif voted is False:
        stmt = stmt.where(
            VoterSubmission.status == SubmissionStatus.ELIGIBLE,
            or_(VotingEntitlement.status.is_(None), ~_voted_expr()),
        )
    if disputed is not None:
        stmt = stmt.where(VoterSubmission.disputed.is_(disputed))
    if level:
        stmt = stmt.where(VoterSubmission.level == level)
    if q:
        like = contains_pattern(q)
        stmt = stmt.where(
            or_(
                VoterSubmission.matric_normalized.ilike(like, escape="\\"),
                func.lower(VoterSubmission.full_name).like(like.lower(), escape="\\"),
            )
        )
    return stmt


def _voter_out(
    submission: VoterSubmission, entitlement: EntitlementStatus | None, fields: list[VoterFormField]
) -> VoterOut:
    return VoterOut(
        id=submission.id,
        source=submission.source,
        matric=submission.matric_normalized,
        full_name=submission.full_name,
        level=submission.level,
        status=submission.status,
        voted=entitlement == EntitlementStatus.CONSUMED,
        disputed=submission.disputed,
        dispute_reason=submission.dispute_reason,
        rejection_reason=submission.rejection_reason,
        code_reissue_count=submission.code_reissue_count,
        answers=masked_answers(fields, submission.answers),
        created_at=submission.created_at,
        reviewed_at=submission.reviewed_at,
    )


def voter_detail(db: Session, election: Election, submission_id: uuid.UUID) -> VoterOut:
    submission = get_submission(db, election, submission_id)
    fields = forms.form_fields(db, forms.get_form(db, election))
    return _voter_out(submission, _entitlement_status(db, submission), fields)


def list_voters(
    db: Session,
    election: Election,
    *,
    status: SubmissionStatus | None,
    voted: bool | None,
    q: str | None,
    level: str | None,
    disputed: bool | None,
    page: int,
    page_size: int,
) -> Page[VoterOut]:
    stmt = _voter_query(election, status=status, voted=voted, q=q, level=level, disputed=disputed)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(VoterSubmission.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    fields = forms.form_fields(db, forms.get_form(db, election))
    return Page(
        items=[_voter_out(s, e, fields) for s, e in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def summary(db: Session, election: Election) -> RegistrySummary:
    by_status = dict(
        db.execute(
            select(VoterSubmission.status, func.count())
            .where(VoterSubmission.election_id == election.id)
            .group_by(VoterSubmission.status)
        ).all()
    )
    disputed = db.scalar(
        select(func.count()).where(
            VoterSubmission.election_id == election.id, VoterSubmission.disputed
        )
    )
    voted = db.scalar(
        select(func.count()).where(
            VotingEntitlement.election_id == election.id,
            VotingEntitlement.status == EntitlementStatus.CONSUMED,
        )
    )
    available = db.scalar(
        select(func.count()).where(
            VotingEntitlement.election_id == election.id,
            VotingEntitlement.status == EntitlementStatus.AVAILABLE,
        )
    )
    return RegistrySummary(
        total=sum(by_status.values()),
        pending=by_status.get(SubmissionStatus.PENDING, 0),
        eligible=by_status.get(SubmissionStatus.ELIGIBLE, 0),
        rejected=by_status.get(SubmissionStatus.REJECTED, 0),
        disputed=disputed or 0,
        voted=voted or 0,
        not_voted=available or 0,
    )


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value: Any) -> str:
    """Neutralise spreadsheet formula injection in exported cells."""
    text = "" if value is None else ", ".join(value) if isinstance(value, list) else str(value)
    return "'" + text if text.startswith(_FORMULA_PREFIXES) else text


def export_csv(
    db: Session, actor: AuditActor, election: Election, *, include_sensitive: bool
) -> str:
    fields = forms.form_fields(db, forms.get_form(db, election))
    custom = [
        f for f in fields if f.system_role is None and (include_sensitive or not f.is_sensitive)
    ]
    rows = db.execute(
        _voter_query(election, status=None, voted=None, q=None, level=None, disputed=None).order_by(
            VoterSubmission.matric_normalized
        )
    ).all()

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["matric", "full_name", "level", "status", "voted", "disputed", "registered_at"]
        + [f.label for f in custom]
    )
    for submission, entitlement in rows:
        writer.writerow(
            [
                _csv_safe(submission.matric_normalized),
                _csv_safe(submission.full_name),
                _csv_safe(submission.level),
                submission.status.value,
                "yes" if entitlement == EntitlementStatus.CONSUMED else "no",
                "yes" if submission.disputed else "no",
                submission.created_at.isoformat(),
            ]
            + [_csv_safe(submission.answers.get(f.field_key)) for f in custom]
        )
    audit_election(
        db,
        actor,
        "voter.exported",
        election,
        {"rows": len(rows), "include_sensitive": include_sensitive},
    )
    db.commit()
    return buffer.getvalue()


def has_registrations(db: Session, election: Election) -> bool:
    return (
        db.scalar(
            select(VoterSubmission.id).where(VoterSubmission.election_id == election.id).limit(1)
        )
        is not None
    )


def eligible_matrics(db: Session, election: Election) -> list[str]:
    return list(
        db.scalars(
            select(VoterSubmission.matric_normalized)
            .where(
                VoterSubmission.election_id == election.id,
                VoterSubmission.status == SubmissionStatus.ELIGIBLE,
            )
            .order_by(VoterSubmission.matric_normalized)
        )
    )
