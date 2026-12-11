"""Election state machine (docs/ARCHITECTURE.md §7).

This module is the only code that changes Election.status. Every transition:

1. locks the election row (SELECT … FOR UPDATE), so concurrent requests from
   the shared ELCOM account, the System Admin and the scheduler serialize;
2. re-checks the current state and the action's guard under that lock;
3. applies the change and writes the audit entry in the same transaction.

Results: CLOSED -> RESULTS_PENDING (system, after seal + tally) ->
RESULTS_VERIFIED (ELCOM, re-tally must match) -> PUBLISHED (ELCOM, digest re-checked).
"""

import enum
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.audit.service import SYSTEM_ACTOR, AuditActor
from app.modules.elections import service
from app.modules.elections.models import Election, ElectionStatus
from app.modules.users.models import UserRole

S = ElectionStatus


class Action(enum.StrEnum):
    SCHEDULE = "schedule"
    UNSCHEDULE = "unschedule"
    OPEN = "open"
    EXTEND = "extend"
    CLOSE = "close"
    CANCEL = "cancel"
    ARCHIVE = "archive"
    TALLY = "tally"  # system only
    VERIFY = "verify"
    PUBLISH = "publish"


@dataclass(frozen=True)
class Transition:
    sources: frozenset[ElectionStatus]
    target: ElectionStatus


TRANSITIONS: dict[Action, Transition] = {
    Action.SCHEDULE: Transition(frozenset({S.DRAFT}), S.SCHEDULED),
    Action.UNSCHEDULE: Transition(frozenset({S.SCHEDULED}), S.DRAFT),
    Action.OPEN: Transition(frozenset({S.SCHEDULED}), S.OPEN),
    Action.EXTEND: Transition(frozenset({S.OPEN}), S.OPEN),
    Action.CLOSE: Transition(frozenset({S.OPEN}), S.CLOSED),
    Action.CANCEL: Transition(
        frozenset({S.SCHEDULED, S.OPEN, S.CLOSED, S.RESULTS_PENDING, S.RESULTS_VERIFIED}),
        S.CANCELLED,
    ),
    Action.ARCHIVE: Transition(frozenset({S.PUBLISHED}), S.ARCHIVED),
    Action.TALLY: Transition(frozenset({S.CLOSED}), S.RESULTS_PENDING),
    Action.VERIFY: Transition(frozenset({S.RESULTS_PENDING}), S.RESULTS_VERIFIED),
    Action.PUBLISH: Transition(frozenset({S.RESULTS_VERIFIED}), S.PUBLISHED),
}

# D9: the System Admin is read-only on election content; its only lifecycle
# powers are the emergency cancel and archiving.
ROLE_ACTIONS: dict[UserRole, frozenset[Action]] = {
    UserRole.DEPARTMENT_ELCOM: frozenset(set(Action) - {Action.TALLY}),
    UserRole.SYSTEM_ADMIN: frozenset({Action.CANCEL, Action.ARCHIVE}),
}

MAX_EXTENSION_FROM_OPEN = timedelta(days=14)


def _state_text(election: Election) -> str:
    return election.status.value.lower().replace("_", " ")


def _invalid(election: Election, action: Action) -> AppError:
    return AppError(
        409,
        "INVALID_TRANSITION",
        f"Cannot {action.value} an election that is {_state_text(election)}.",
        {"status": election.status.value, "action": action.value},
    )


def _guard(db: Session, election: Election, action: Action, now: datetime, payload: dict) -> None:
    if action == Action.SCHEDULE:
        checks = service.readiness(db, election, now)
        problems = [c.message for c in checks if not c.ok]
        if problems:
            raise AppError(
                409,
                "NOT_READY",
                "This election is not ready to schedule.",
                {"problems": problems},
            )
    elif action == Action.UNSCHEDULE:
        if election.opens_at is not None and election.opens_at <= now:
            raise AppError(
                409, "ALREADY_STARTED", "Voting has already started; it cannot be unscheduled."
            )
    elif action == Action.OPEN and not payload.get("automatic"):
        # The scheduler may open late (e.g. after downtime); it then closes
        # the election on its next tick, so only manual opens are guarded.
        # Without a closing time the ELCOM closes voting by hand.
        if election.closes_at is not None and election.closes_at <= now + timedelta(minutes=1):
            raise AppError(409, "WINDOW_PASSED", "The closing time has already passed.")
    elif action == Action.EXTEND:
        new_close: datetime = payload["closes_at"]
        if election.closes_at is None or election.opens_at is None:
            raise AppError(
                409, "NO_CLOSING_TIME", "This election has no closing time; close it by hand."
            )
        if new_close <= election.closes_at or new_close <= now:
            raise AppError(
                422, "INVALID_EXTENSION", "The new closing time must be later than the current one."
            )
        if new_close - election.opens_at > MAX_EXTENSION_FROM_OPEN:
            raise AppError(
                422, "INVALID_EXTENSION", "Voting cannot last more than 14 days in total."
            )


def _apply(election: Election, action: Action, now: datetime, payload: dict) -> dict[str, object]:
    """Mutate the election; return audit metadata."""
    meta: dict[str, object] = {"from": election.status.value}
    if action == Action.SCHEDULE:
        election.scheduled_at = now
        meta |= {"opens_at": election.opens_at, "closes_at": election.closes_at}
    elif action == Action.UNSCHEDULE:
        election.scheduled_at = None
    elif action == Action.OPEN:
        if payload.get("freeze_registry"):
            meta["registration_closed"] = True
        if payload.get("automatic"):
            meta["trigger"] = "automatic"
        else:
            # "Open now": the official opening time becomes now.
            meta |= {"trigger": "manual", "scheduled_opens_at": election.opens_at}
            election.opens_at = now
        election.opened_at = now
    elif action == Action.EXTEND:
        meta |= {"before": election.closes_at, "after": payload["closes_at"]}
        election.closes_at = payload["closes_at"]
    elif action == Action.CLOSE:
        election.closed_at = now
        if election.closes_at is None:
            # Closed by hand with no closing time set: record the real window.
            election.closes_at = now
        if payload.get("automatic"):
            meta["trigger"] = "automatic"
        else:
            meta |= {
                "trigger": "manual",
                "reason": payload.get("reason"),
                "scheduled_closes_at": election.closes_at,
            }
            election.close_reason = payload.get("reason")
    elif action == Action.CANCEL:
        election.cancelled_at = now
        election.cancel_reason = payload["reason"]
        meta["reason"] = payload["reason"]
    elif action == Action.ARCHIVE:
        election.archived_at = now
    election.status = TRANSITIONS[action].target
    return meta


_AUDIT_ACTIONS = {
    Action.SCHEDULE: "election.scheduled",
    Action.UNSCHEDULE: "election.unscheduled",
    Action.OPEN: "election.opened",
    Action.EXTEND: "election.extended",
    Action.CLOSE: "election.closed",
    Action.CANCEL: "election.cancelled",
    Action.ARCHIVE: "election.archived",
    Action.TALLY: "results.computed_pending_review",
    Action.VERIFY: "results.verified",
    Action.PUBLISH: "results.published",
}


def transition(
    db: Session,
    election_id: uuid.UUID,
    action: Action,
    actor: AuditActor,
    *,
    role: UserRole | None,
    department_id: uuid.UUID | None,
    payload: dict | None = None,
) -> Election:
    """Perform `action` on an election.

    `role` is None only for the scheduler (SYSTEM actor). `department_id`
    restricts the lookup to that department (ELCOM callers); None is used
    for the System Admin and the scheduler.
    """
    payload = payload or {}
    if role is not None and action not in ROLE_ACTIONS[role]:
        raise AppError(403, "FORBIDDEN", "You do not have permission to perform this action.")

    election = service.get_election(db, election_id, department_id=department_id, for_update=True)
    if election.status not in TRANSITIONS[action].sources:
        raise _invalid(election, action)

    now = service.db_now(db)
    _guard(db, election, action, now, payload)
    if action == Action.OPEN:
        # D3: the voter registry freezes when voting starts.
        from app.modules.voter_registry.forms import close_for_voting

        payload = {**payload, "freeze_registry": close_for_voting(db, election)}
    extra: dict[str, object] = {}
    if action in (Action.VERIFY, Action.PUBLISH):
        from app.modules.results import service as results

        if action == Action.VERIFY:
            extra = results.verify(db, election, actor, payload.get("note"), now)
        else:
            extra = results.publish(db, election, actor, now)
    meta = _apply(election, action, now, payload) | extra
    if role is None:
        meta["by"] = "scheduler"
    service.audit_election(db, actor, _AUDIT_ACTIONS[action], election, meta)
    db.commit()
    return election


def allowed_actions(election: Election, now: datetime, role: UserRole) -> list[str]:
    """Actions to offer in the UI. Advisory only: transition() re-checks everything."""
    actions = []
    for action in ROLE_ACTIONS[role]:
        if election.status not in TRANSITIONS[action].sources:
            continue
        if action == Action.UNSCHEDULE and election.opens_at and election.opens_at <= now:
            continue
        if action == Action.EXTEND and election.closes_at is None:
            continue
        actions.append(action.value)
    if role == UserRole.DEPARTMENT_ELCOM and election.status == S.DRAFT:
        actions += ["edit", "delete"]
    return sorted(actions)


# ---------------------------------------------------------------------------
# Scheduler entry point (app.worker)
# ---------------------------------------------------------------------------


def run_due_transitions(db: Session) -> tuple[int, int]:
    """Open elections whose start time has arrived and close those whose end
    time has passed. Idempotent: losing a race with a manual action is fine.
    """
    now = service.db_now(db)
    due_open = list(
        db.scalars(
            select(Election.id).where(Election.status == S.SCHEDULED, Election.opens_at <= now)
        )
    )
    due_close = list(
        db.scalars(select(Election.id).where(Election.status == S.OPEN, Election.closes_at <= now))
    )
    db.rollback()  # end the read transaction before taking row locks one by one

    opened = closed = 0
    for election_id, action in [(i, Action.OPEN) for i in due_open] + [
        (i, Action.CLOSE) for i in due_close
    ]:
        try:
            transition(
                db,
                election_id,
                action,
                SYSTEM_ACTOR,
                role=None,
                department_id=None,
                payload={"automatic": True},
            )
        except AppError:
            db.rollback()  # state changed under us (e.g. cancelled); nothing to do
            continue
        if action == Action.OPEN:
            opened += 1
        else:
            closed += 1
    return opened, closed
