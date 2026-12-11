"""Election state machine and scheduler."""

import threading
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.core.db import new_session
from app.core.errors import AppError
from app.modules.audit.models import AuditLog
from app.modules.audit.service import SYSTEM_ACTOR
from app.modules.elections.lifecycle import Action, run_due_transitions, transition
from app.modules.elections.models import Election
from tests.conftest import ELECTIONS, DepartmentFixture, create_election, iso_in, ready_election


def _post(client: TestClient, eid: str, action: str, body: dict | None = None):  # type: ignore[no-untyped-def]
    return client.post(f"{ELECTIONS}/{eid}/{action}", json=body)


def _time_travel(db: Session, eid: str, **columns: datetime) -> None:
    db.execute(update(Election).where(Election.id == eid).values(**columns))
    db.commit()


def test_schedule_requires_readiness(naits_client: TestClient) -> None:
    eid = create_election(naits_client)["id"]
    response = _post(naits_client, eid, "schedule")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NOT_READY"
    assert response.json()["error"]["details"]["problems"]


def test_open_mode_needs_acknowledgement(naits_client: TestClient) -> None:
    eid = ready_election(naits_client)["id"]
    naits_client.patch(f"{ELECTIONS}/{eid}", json={"voting_mode": "OPEN"})
    assert _post(naits_client, eid, "schedule").json()["error"]["code"] == "NOT_READY"
    naits_client.post(f"{ELECTIONS}/{eid}/acknowledge-open-mode")
    assert _post(naits_client, eid, "schedule").status_code == 200


def test_seats_rule(naits_client: TestClient) -> None:
    election = ready_election(naits_client)
    president = election["positions"][0]  # two candidates
    naits_client.patch(
        f"{ELECTIONS}/{election['id']}/positions/{president['id']}", json={"max_selections": 2}
    )
    readiness = naits_client.get(f"{ELECTIONS}/{election['id']}/readiness").json()
    assert {c["code"] for c in readiness["checks"] if not c["ok"]} == {"seats"}


def test_full_happy_path(naits_client: TestClient, db: Session) -> None:
    eid = ready_election(naits_client)["id"]

    scheduled = _post(naits_client, eid, "schedule").json()
    assert scheduled["status"] == "SCHEDULED"
    assert set(scheduled["allowed_actions"]) == {"cancel", "open", "unschedule"}

    back = _post(naits_client, eid, "unschedule").json()
    assert back["status"] == "DRAFT"
    _post(naits_client, eid, "schedule")

    opened = _post(naits_client, eid, "open").json()
    assert opened["status"] == "OPEN"
    assert opened["opened_at"] is not None
    assert set(opened["allowed_actions"]) == {"cancel", "close", "extend"}

    new_close = (datetime.fromisoformat(opened["closes_at"]) + timedelta(hours=2)).isoformat()
    extended = _post(naits_client, eid, "extend", {"closes_at": new_close}).json()
    assert datetime.fromisoformat(extended["closes_at"]) == datetime.fromisoformat(new_close)

    assert _post(naits_client, eid, "close", {"reason": "x"}).status_code == 422  # too short
    closed = _post(naits_client, eid, "close", {"reason": "Agreed early close after full turnout"})
    assert closed.json()["status"] == "CLOSED"
    assert closed.json()["close_reason"].startswith("Agreed")

    actions = list(
        db.scalars(
            select(AuditLog.action)
            .where(AuditLog.election_id == eid, AuditLog.action.like("election.%"))
            .order_by(AuditLog.id)
        )
    )
    assert actions[-5:] == [
        "election.unscheduled",
        "election.scheduled",
        "election.opened",
        "election.extended",
        "election.closed",
    ]


def test_illegal_transitions_are_refused(naits_client: TestClient) -> None:
    eid = ready_election(naits_client)["id"]
    reason = {"reason": "Testing illegal transitions"}
    for action, body in [
        ("open", None),
        ("unschedule", None),
        ("close", reason),
        ("archive", None),
        ("cancel", reason),  # drafts are deleted, not cancelled
        ("extend", {"closes_at": iso_in(days=2)}),
    ]:
        response = _post(naits_client, eid, action, body)
        assert response.status_code == 409, action
        assert response.json()["error"]["code"] == "INVALID_TRANSITION"


def test_extend_must_move_closing_time_later(naits_client: TestClient) -> None:
    eid = ready_election(naits_client)["id"]
    _post(naits_client, eid, "schedule")
    opened = _post(naits_client, eid, "open").json()
    earlier = (datetime.fromisoformat(opened["closes_at"]) - timedelta(hours=1)).isoformat()
    assert _post(naits_client, eid, "extend", {"closes_at": earlier}).status_code == 422
    too_long = iso_in(days=20)
    assert _post(naits_client, eid, "extend", {"closes_at": too_long}).status_code == 422


def test_unschedule_refused_once_start_time_passed(naits_client: TestClient, db: Session) -> None:
    eid = ready_election(naits_client)["id"]
    _post(naits_client, eid, "schedule")
    _time_travel(db, eid, opens_at=datetime.now(UTC) - timedelta(minutes=1))
    response = _post(naits_client, eid, "unschedule")
    assert response.json()["error"]["code"] == "ALREADY_STARTED"


def test_cancel_by_elcom_and_admin(naits_client: TestClient, admin_client: TestClient) -> None:
    first = ready_election(naits_client, "First")["id"]
    second = ready_election(naits_client, "Second")["id"]
    for eid in (first, second):
        _post(naits_client, eid, "schedule")

    by_elcom = _post(naits_client, first, "cancel", {"reason": "Candidate list disputed"}).json()
    assert by_elcom["status"] == "CANCELLED"
    by_admin = admin_client.post(
        f"/api/v1/admin/elections/{second}/cancel", json={"reason": "Emergency: irregularities"}
    ).json()
    assert by_admin["status"] == "CANCELLED"
    assert by_admin["cancel_reason"] == "Emergency: irregularities"


def test_scheduler_opens_and_closes_on_time(naits_client: TestClient, db: Session) -> None:
    eid = ready_election(naits_client)["id"]
    _post(naits_client, eid, "schedule")
    with new_session() as worker_db:
        assert run_due_transitions(worker_db) == (0, 0)  # not due yet

    _time_travel(db, eid, opens_at=datetime.now(UTC) - timedelta(seconds=1))
    with new_session() as worker_db:
        assert run_due_transitions(worker_db) == (1, 0)
        assert run_due_transitions(worker_db) == (0, 0)  # idempotent
    assert naits_client.get(f"{ELECTIONS}/{eid}").json()["status"] == "OPEN"

    _time_travel(db, eid, closes_at=datetime.now(UTC) - timedelta(seconds=1))
    with new_session() as worker_db:
        assert run_due_transitions(worker_db) == (0, 1)
    assert naits_client.get(f"{ELECTIONS}/{eid}").json()["status"] == "CLOSED"

    entry = db.scalar(
        select(AuditLog).where(AuditLog.action == "election.closed").order_by(AuditLog.id.desc())
    )
    assert entry is not None
    assert entry.actor_type == "SYSTEM"
    assert entry.meta["trigger"] == "automatic"


def test_scheduler_catches_up_after_downtime(naits_client: TestClient, db: Session) -> None:
    """If the worker was down for the whole window, the election still ends CLOSED."""
    eid = ready_election(naits_client)["id"]
    _post(naits_client, eid, "schedule")
    past = datetime.now(UTC) - timedelta(hours=2)
    _time_travel(db, eid, opens_at=past - timedelta(hours=1), closes_at=past)
    with new_session() as worker_db:
        run_due_transitions(worker_db)
        run_due_transitions(worker_db)
    assert naits_client.get(f"{ELECTIONS}/{eid}").json()["status"] == "CLOSED"


def test_concurrent_transitions_serialize(naits_client: TestClient, ift: DepartmentFixture) -> None:
    """Many simultaneous 'open' requests: exactly one succeeds."""
    eid = ready_election(naits_client)["id"]
    _post(naits_client, eid, "schedule")

    results: list[str] = []
    barrier = threading.Barrier(8)

    def attempt() -> None:
        with new_session() as db:
            barrier.wait()
            try:
                transition(db, eid, Action.OPEN, SYSTEM_ACTOR, role=None, department_id=None)
                results.append("ok")
            except AppError as exc:
                results.append(exc.code)

    threads = [threading.Thread(target=attempt) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("ok") == 1
    assert results.count("INVALID_TRANSITION") == 7


def test_department_with_live_election_cannot_be_deactivated(
    admin_client: TestClient, naits_client: TestClient, ift: DepartmentFixture, db: Session
) -> None:
    eid = ready_election(naits_client)["id"]
    _post(naits_client, eid, "schedule")
    response = admin_client.post(f"/api/v1/admin/departments/{ift.id}/deactivate")
    assert response.json()["error"]["code"] == "DEPARTMENT_HAS_LIVE_ELECTION"


def test_version_increments_on_transitions(naits_client: TestClient, db: Session) -> None:
    election = ready_election(naits_client)
    scheduled = _post(naits_client, election["id"], "schedule").json()
    assert scheduled["version"] == election["version"] + 1
    assert db.scalar(text("SELECT count(*) FROM elections")) == 1
