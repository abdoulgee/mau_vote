"""Results: seal, integrity, tally, ties, verification, publication, immutability."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.db import new_session
from app.modules.audit.models import AuditLog
from app.modules.ballots.models import ChoiceKind
from app.modules.results import service as results
from app.modules.results.service import TallyRow
from tests.conftest import ELECTIONS, STUDENTS, open_registry_election

PUBLIC = "/api/v1/public"


def _vote(
    make_client, election: dict, codes: dict[str, str], plan: list[tuple[int | None, str]]
) -> None:  # type: ignore[no-untyped-def]
    """plan[i] = (president candidate index or None to abstain, PRO decision) for STUDENTS[i]."""
    for (matric, _), (president, decision) in zip(STUDENTS, plan, strict=False):
        voter = make_client()
        ballot = voter.post(
            f"{PUBLIC}/elections/{election['slug']}/check-in",
            json={"matric": matric, "voting_code": codes[matric]},
        ).json()
        pres, pro = ballot["positions"]
        first = (
            {"position_id": pres["id"], "abstain": True}
            if president is None
            else {"position_id": pres["id"], "candidate_ids": [pres["candidates"][president]["id"]]}
        )
        body = {"selections": [first, {"position_id": pro["id"], "decision": decision}]}
        response = voter.post(f"{PUBLIC}/elections/{election['slug']}/ballots", json=body)
        assert response.status_code == 201, response.text


def _close_and_count(naits: TestClient, election: dict) -> None:
    naits.post(f"{ELECTIONS}/{election['id']}/close", json={"reason": "End of voting for test"})
    with new_session() as db:
        assert results.process_closed(db) == 1


def _setup(naits: TestClient, client: TestClient, make_client, plan) -> dict:  # type: ignore[no-untyped-def]
    election, codes = open_registry_election(naits, client)
    _vote(make_client, election, codes, plan)
    return election


def test_full_pipeline(
    naits_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    election = _setup(naits_client, client, make_client, [(0, "YES"), (0, "YES"), (1, "NO")])
    eid = election["id"]

    hidden = naits_client.get(f"{ELECTIONS}/{eid}/results")
    assert hidden.json()["error"]["code"] == "RESULTS_NOT_AVAILABLE"  # no live tally

    _close_and_count(naits_client, election)
    detail = naits_client.get(f"{ELECTIONS}/{eid}").json()
    assert detail["status"] == "RESULTS_PENDING"
    assert "verify" in detail["allowed_actions"]

    r = naits_client.get(f"{ELECTIONS}/{eid}/results").json()
    assert (r["status"], r["total_ballots"], r["eligible"], r["turnout_percent"]) == (
        "DRAFT",
        3,
        3,
        100.0,
    )
    president, pro = r["positions"]
    assert [(c["name"], c["votes"], c["is_winner"]) for c in president["candidates"]] == [
        ("Amina Bello", 2, True),
        ("Chinedu Okafor", 1, False),
    ]
    assert (pro["unopposed"], pro["yes"], pro["no"], pro["candidates"][0]["is_winner"]) == (
        True,
        2,
        1,
        True,
    )
    assert len(r["result_hash"]) == 64 and len(r["ballot_digest"]) == 64

    # Public sees nothing until publication.
    assert client.get(f"{PUBLIC}/elections/{election['slug']}/results").status_code == 404

    verified = naits_client.post(
        f"{ELECTIONS}/{eid}/results/verify", json={"note": "Checked by the committee"}
    )
    assert verified.json()["status"] == "RESULTS_VERIFIED"
    published = naits_client.post(f"{ELECTIONS}/{eid}/results/publish")
    assert published.json()["status"] == "PUBLISHED"

    public = client.get(f"{PUBLIC}/elections/{election['slug']}/results").json()
    assert public["result_hash"] == r["result_hash"]
    assert public["verification_note"] == "Checked by the committee"
    history = client.get(f"{PUBLIC}/departments/IFT/history").json()
    assert history[0]["winners"][0] == {
        "position": "President",
        "winners": ["Amina Bello"],
        "tie": False,
    }

    actions = set(db.scalars(select(AuditLog.action).where(AuditLog.election_id == eid)))
    assert {"results.computed", "results.verified", "results.published"} <= actions

    archived = naits_client.post(f"{ELECTIONS}/{eid}/archive").json()
    assert archived["status"] == "ARCHIVED"
    assert client.get(f"{PUBLIC}/elections/{election['slug']}/results").status_code == 200


def test_seal_scrubs_transaction_ids_and_keeps_ballots(
    naits_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    election = _setup(naits_client, client, make_client, [(0, "YES"), (1, "YES"), (1, "NO")])
    eid = election["id"]
    before_xmins = db.scalar(
        text("SELECT count(DISTINCT xmin::text) FROM voting_entitlements WHERE election_id = :e"),
        {"e": eid},
    )
    before = set(
        db.execute(text("SELECT id FROM ballots WHERE election_id = :e"), {"e": eid}).scalars()
    )
    assert before_xmins == 3  # each vote's transaction id is visible before sealing
    db.rollback()

    _close_and_count(naits_client, election)
    after_xmins = db.scalar(
        text("SELECT count(DISTINCT xmin::text) FROM voting_entitlements WHERE election_id = :e"),
        {"e": eid},
    )
    after = set(
        db.execute(text("SELECT id FROM ballots WHERE election_id = :e"), {"e": eid}).scalars()
    )
    assert after_xmins == 1
    assert after == before  # same ballots, rewritten in random order
    assert db.scalar(text("SELECT sealed_at IS NOT NULL FROM elections WHERE id = :e"), {"e": eid})


def test_tie_declares_no_winner(naits_client: TestClient, client: TestClient, make_client) -> None:
    election = _setup(naits_client, client, make_client, [(0, "YES"), (1, "NO"), (None, "YES")])
    _close_and_count(naits_client, election)
    president, _ = naits_client.get(f"{ELECTIONS}/{election['id']}/results").json()["positions"]
    assert president["tie"] is True
    assert president["abstentions"] == 1
    assert [(c["votes"], c["is_winner"], c["is_tie"]) for c in president["candidates"]] == [
        (1, False, True),
        (1, False, True),
    ]


def test_unopposed_tie_and_rejection(
    naits_client: TestClient, client: TestClient, make_client
) -> None:
    election = _setup(naits_client, client, make_client, [(0, "NO"), (0, "NO"), (0, "YES")])
    _close_and_count(naits_client, election)
    _, pro = naits_client.get(f"{ELECTIONS}/{election['id']}/results").json()["positions"]
    assert (pro["yes"], pro["no"], pro["candidates"][0]["is_winner"]) == (1, 2, False)


@pytest.mark.parametrize(
    ("votes", "seats", "winners", "ties"),
    [
        ([5, 3, 1], 1, [5], []),
        ([5, 5, 1], 1, [], [5, 5]),
        ([5, 3, 3], 2, [5], [3, 3]),
        ([5, 3, 2], 2, [5, 3], []),
        ([4, 4, 4], 3, [4, 4, 4], []),
        ([0, 0], 1, [], [0, 0]),
    ],
)
def test_decide_rule(votes: list[int], seats: int, winners: list[int], ties: list[int]) -> None:
    rows = [TallyRow(uuid.uuid4(), ChoiceKind.CANDIDATE, v) for v in votes]
    results._decide(rows, seats)
    assert sorted((r.votes for r in rows if r.is_winner), reverse=True) == winners
    assert sorted((r.votes for r in rows if r.is_tie), reverse=True) == ties


def _tamper(db: Session, sql: str, params: dict) -> None:
    """Simulate an insider with owner rights bypassing the triggers."""
    db.execute(text("ALTER TABLE ballot_choices DISABLE TRIGGER USER"))
    db.execute(text(sql), params)
    db.execute(text("ALTER TABLE ballot_choices ENABLE TRIGGER USER"))
    db.commit()


def test_verify_detects_changed_ballots(
    naits_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    election = _setup(naits_client, client, make_client, [(0, "YES"), (0, "YES"), (1, "YES")])
    _close_and_count(naits_client, election)
    _tamper(db, "UPDATE ballot_choices SET kind = 'NO' WHERE election_id = :e AND kind = 'CANDIDATE'"
            " AND id = (SELECT min(id) FROM ballot_choices WHERE election_id = :e AND kind = 'CANDIDATE')",
            {"e": election["id"]})  # fmt: skip
    response = naits_client.post(f"{ELECTIONS}/{election['id']}/results/verify", json={})
    assert response.json()["error"]["code"] == "RESULTS_MISMATCH"


def test_publish_detects_changed_ballots(
    naits_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    election = _setup(naits_client, client, make_client, [(0, "YES"), (0, "YES"), (1, "YES")])
    _close_and_count(naits_client, election)
    naits_client.post(f"{ELECTIONS}/{election['id']}/results/verify", json={})
    _tamper(db, "UPDATE ballot_choices SET kind = 'NO' WHERE id = (SELECT min(id) FROM ballot_choices"
            " WHERE election_id = :e AND kind = 'CANDIDATE')", {"e": election["id"]})  # fmt: skip
    response = naits_client.post(f"{ELECTIONS}/{election['id']}/results/publish")
    assert response.json()["error"]["code"] == "BALLOTS_CHANGED"


def test_recheck_all_finds_tampering_after_publication(
    naits_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    election = _setup(naits_client, client, make_client, [(0, "YES"), (0, "YES"), (1, "YES")])
    _close_and_count(naits_client, election)
    naits_client.post(f"{ELECTIONS}/{election['id']}/results/verify", json={})
    naits_client.post(f"{ELECTIONS}/{election['id']}/results/publish")
    with new_session() as session:
        assert [problems for _, problems in results.recheck_all(session)] == [[]]

    _tamper(db, "UPDATE ballot_choices SET kind = 'NO' WHERE id = (SELECT min(id) FROM ballot_choices"
            " WHERE election_id = :e AND kind = 'CANDIDATE')", {"e": election["id"]})  # fmt: skip
    with new_session() as session:
        [(_, problems)] = results.recheck_all(session)
    assert any("digest" in p for p in problems)
    assert any("result hash" in p for p in problems)


def test_integrity_failure_blocks_tally(
    naits_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    election = _setup(naits_client, client, make_client, [(0, "YES"), (0, "YES"), (1, "YES")])
    eid = election["id"]
    naits_client.post(f"{ELECTIONS}/{eid}/close", json={"reason": "End of voting for test"})
    # A ballot disappears before counting (insider tampering).
    for table in ("ballot_choices", "ballots"):
        db.execute(text(f"ALTER TABLE {table} DISABLE TRIGGER USER"))
    db.execute(
        text(
            "DELETE FROM ballot_choices WHERE ballot_id = (SELECT min(id::text)::uuid FROM ballots WHERE election_id = :e)"
        ),
        {"e": eid},
    )
    db.execute(
        text(
            "DELETE FROM ballots WHERE id = (SELECT min(id::text)::uuid FROM ballots WHERE election_id = :e)"
        ),
        {"e": eid},
    )
    for table in ("ballot_choices", "ballots"):
        db.execute(text(f"ALTER TABLE {table} ENABLE TRIGGER USER"))
    db.commit()

    with new_session() as worker_db:
        results.process_closed(worker_db)
    r = naits_client.get(f"{ELECTIONS}/{eid}/results").json()
    assert r["status"] == "FAILED"
    assert "2 ballots but 3 voters" in r["problems"][0]
    assert naits_client.get(f"{ELECTIONS}/{eid}").json()["status"] == "CLOSED"
    assert db.scalar(select(AuditLog.id).where(AuditLog.action == "results.integrity_failed"))
    with new_session() as worker_db:
        assert results.process_closed(worker_db) == 0  # not retried every tick


def test_published_results_are_immutable(
    naits_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    election = _setup(naits_client, client, make_client, [(0, "YES"), (1, "YES"), (1, "YES")])
    _close_and_count(naits_client, election)
    naits_client.post(f"{ELECTIONS}/{election['id']}/results/verify", json={})
    naits_client.post(f"{ELECTIONS}/{election['id']}/results/publish")
    for statement in (
        "UPDATE election_results SET total_ballots = 99",
        "DELETE FROM election_results",
        "UPDATE result_entries SET votes = 99",
    ):
        with pytest.raises(DBAPIError):
            db.execute(text(statement))
        db.rollback()
    assert (
        db.scalar(text("SELECT has_table_privilege('mv_app', 'result_entries', 'UPDATE')")) is False
    )


def test_cancelled_election_has_no_results(
    naits_client: TestClient, client: TestClient, make_client
) -> None:
    election = _setup(naits_client, client, make_client, [(0, "YES"), (1, "YES"), (1, "YES")])
    _close_and_count(naits_client, election)
    naits_client.post(
        f"{ELECTIONS}/{election['id']}/cancel", json={"reason": "Irregularities found"}
    )
    assert naits_client.get(f"{ELECTIONS}/{election['id']}/results").status_code == 404


def test_results_export_and_admin_view(
    naits_client: TestClient, admin_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    election = _setup(naits_client, client, make_client, [(0, "YES"), (1, "YES"), (1, "YES")])
    _close_and_count(naits_client, election)
    csv_text = naits_client.get(f"{ELECTIONS}/{election['id']}/results/export").text
    assert "Chinedu Okafor,2,1,yes" in csv_text
    admin = admin_client.get(f"/api/v1/admin/elections/{election['id']}/results").json()
    assert admin["total_ballots"] == 3
    history = naits_client.get("/api/v1/elcom/history").json()
    assert history[0]["status"] == "RESULTS_PENDING"
    assert db.scalar(select(AuditLog.id).where(AuditLog.action == "results.exported"))
