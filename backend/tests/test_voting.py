"""Voting: check-in, casting, one-vote enforcement, ballot separation."""

import logging
import threading
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.db import new_session
from app.core.errors import AppError
from app.modules.ballots.models import Ballot, BallotChoice, ChoiceKind
from app.modules.ballots.service import Selection
from app.modules.elections.models import Election
from app.modules.voter_registry.models import EntitlementStatus, VotingEntitlement
from app.modules.voting import service as voting
from app.modules.voting.models import RejectionReason, VoteRejectionEvent
from tests.conftest import (
    ELECTIONS,
    STUDENTS,
    full_ballot,
    open_mode_election,
    open_registry_election,
    ready_election,
    scheduled_registry_election,
)

PUBLIC = "/api/v1/public/elections"


def _check_in(client: TestClient, slug: str, matric: str, code: str):  # type: ignore[no-untyped-def]
    return client.post(f"{PUBLIC}/{slug}/check-in", json={"matric": matric, "voting_code": code})


def _consumed(db: Session, election_id: str) -> int:
    return (
        db.scalar(
            select(func.count()).where(
                VotingEntitlement.election_id == election_id,
                VotingEntitlement.status == EntitlementStatus.CONSUMED,
            )
        )
        or 0
    )


def _ballots(db: Session, election_id: str) -> int:
    return (
        db.scalar(select(func.count()).select_from(Ballot).where(Ballot.election_id == election_id))
        or 0
    )


def _rejections(db: Session) -> list[RejectionReason]:
    return list(db.scalars(select(VoteRejectionEvent.reason).order_by(VoteRejectionEvent.id)))


def test_registry_vote_happy_path(
    naits_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    election, codes = open_registry_election(naits_client, client)
    matric, name = STUDENTS[0]
    voter = make_client()

    checked = _check_in(voter, election["slug"], matric, codes[matric])
    assert checked.status_code == 200, checked.text
    ballot = checked.json()
    assert ballot["voter_name"] == name
    assert [p["title"] for p in ballot["positions"]] == ["President", "PRO"]
    assert [p["unopposed"] for p in ballot["positions"]] == [False, True]
    cookie = next(c for c in checked.headers.get_list("set-cookie") if c.startswith("mv_voter="))
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie
    assert f"Path=/api/v1/public/elections/{election['slug']}" in cookie

    # Reload-safe: the ballot can be fetched again with the session cookie.
    assert voter.get(f"{PUBLIC}/{election['slug']}/ballot").status_code == 200

    cast = voter.post(f"{PUBLIC}/{election['slug']}/ballots", json=full_ballot(ballot))
    assert cast.status_code == 201, cast.text
    assert cast.json() == {"status": "RECORDED"}  # no ballot id, no echo of choices

    assert _consumed(db, election["id"]) == 1
    assert _ballots(db, election["id"]) == 1
    kinds = sorted(k.value for k in db.scalars(select(BallotChoice.kind)))
    assert kinds == ["CANDIDATE", "CANDIDATE"]  # President pick + YES for unopposed PRO

    # The session is single-use, and the voter cannot check in again.
    again = voter.post(f"{PUBLIC}/{election['slug']}/ballots", json=full_ballot(ballot))
    assert again.json()["error"]["code"] == "VOTER_SESSION_EXPIRED"
    second = _check_in(make_client(), election["slug"], matric, codes[matric])
    assert second.json()["error"]["code"] == "ALREADY_VOTED"

    voters = naits_client.get(
        f"{ELECTIONS}/{election['id']}/voters", params={"voted": "true"}
    ).json()
    assert [v["matric"] for v in voters["items"]] == [matric]


def test_manual_start_and_close_without_a_voting_window(
    naits_client: TestClient, client: TestClient, make_client
) -> None:
    # The ELCOM sets no times: scheduling makes it public, then voting is
    # started and ended by hand.
    election = ready_election(naits_client)
    eid = election["id"]
    cleared = naits_client.patch(
        f"{ELECTIONS}/{eid}", json={"opens_at": None, "closes_at": None}
    ).json()
    assert cleared["opens_at"] is None and cleared["closes_at"] is None
    matric, name = STUDENTS[0]
    code = client.post(
        f"{PUBLIC}/{election['slug']}/registrations",
        json={"answers": {"matric": matric, "full_name": name}},
    ).json()["voting_code"]
    vid = naits_client.get(f"{ELECTIONS}/{eid}/voters").json()["items"][0]["id"]
    naits_client.post(f"{ELECTIONS}/{eid}/voters/{vid}/approve")

    scheduled = naits_client.post(f"{ELECTIONS}/{eid}/schedule")
    assert scheduled.status_code == 200, scheduled.text
    opened = naits_client.post(f"{ELECTIONS}/{eid}/open").json()
    assert opened["status"] == "OPEN"
    assert "extend" not in opened["allowed_actions"]

    checked = _check_in(make_client(), election["slug"], matric, code)
    assert checked.status_code == 200, checked.text

    closed = naits_client.post(f"{ELECTIONS}/{eid}/close", json={})
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "CLOSED"
    assert closed.json()["close_reason"] is None
    assert closed.json()["closes_at"] is not None  # the real window is recorded


def test_check_in_failures_are_counted_without_identity(
    naits_client: TestClient, client: TestClient, db: Session
) -> None:
    election, codes = open_registry_election(naits_client, client)
    slug = election["slug"]
    wrong_code = _check_in(client, slug, STUDENTS[0][0], "AAAA-BBBB-CCCC")
    assert wrong_code.status_code == 401
    unknown = _check_in(client, slug, "IFT/23U/9999", codes[STUDENTS[0][0]])
    assert unknown.json() == wrong_code.json()  # indistinguishable
    other_dept = _check_in(client, slug, "CSC/23U/2001", "AAAA-BBBB-CCCC")
    assert other_dept.json()["error"]["code"] == "WRONG_DEPARTMENT"

    assert _rejections(db) == [
        RejectionReason.BAD_CODE,
        RejectionReason.BAD_CODE,
        RejectionReason.WRONG_DEPARTMENT,
    ]
    columns = {c["name"] for c in inspect(db.get_bind()).get_columns("vote_rejection_events")}
    assert columns == {"id", "election_id", "reason", "occurred_at"}


def test_pending_or_revoked_voters_cannot_vote(
    naits_client: TestClient, client: TestClient, make_client
) -> None:
    election, codes = open_registry_election(naits_client, client)
    matric = STUDENTS[1][0]
    voter = make_client()
    ballot = _check_in(voter, election["slug"], matric, codes[matric]).json()

    vid = naits_client.get(f"{ELECTIONS}/{election['id']}/voters", params={"q": matric}).json()[
        "items"
    ][0]["id"]
    naits_client.post(
        f"{ELECTIONS}/{election['id']}/voters/{vid}/reject", json={"reason": "Graduated already"}
    )
    cast = voter.post(f"{PUBLIC}/{election['slug']}/ballots", json=full_ballot(ballot))
    assert cast.json()["error"]["code"] == "NOT_ELIGIBLE"


def test_voting_only_while_open(naits_client: TestClient, client: TestClient, make_client) -> None:
    election, codes = open_registry_election(naits_client, client)
    matric = STUDENTS[0][0]
    voter = make_client()
    ballot = _check_in(voter, election["slug"], matric, codes[matric]).json()

    naits_client.post(
        f"{ELECTIONS}/{election['id']}/close", json={"reason": "Closing to test late votes"}
    )
    late = voter.post(f"{PUBLIC}/{election['slug']}/ballots", json=full_ballot(ballot))
    assert late.json()["error"]["code"] == "ELECTION_NOT_OPEN"
    checkin = _check_in(make_client(), election["slug"], STUDENTS[1][0], codes[STUDENTS[1][0]])
    assert checkin.json()["error"]["code"] == "ELECTION_NOT_OPEN"

    draft = ready_election(naits_client, "Not open yet")
    early = client.post(
        f"{PUBLIC}/{draft['slug']}/check-in", json={"matric": matric, "voting_code": "x"}
    )
    assert early.json()["error"]["code"] == "ELECTION_NOT_OPEN"


def test_no_voting_before_the_opening_time(client: TestClient, naits_client: TestClient) -> None:
    # Approved voters with valid codes, but the election is only scheduled.
    election, codes = scheduled_registry_election(naits_client, client)
    assert election["status"] == "SCHEDULED"
    matric = STUDENTS[0][0]
    early = _check_in(client, election["slug"], matric, codes[matric])
    assert early.status_code == 409
    assert early.json()["error"]["code"] == "ELECTION_NOT_OPEN"
    position = election["positions"][0]["id"]
    ballot = client.post(
        f"{PUBLIC}/{election['slug']}/ballots",
        json={"selections": [{"position_id": position, "abstain": True}]},
    )
    assert ballot.status_code in (401, 409), ballot.text


@pytest.mark.parametrize(
    "mutate",
    [
        "missing_position",
        "unknown_position",
        "candidate_of_other_position",
        "candidate_of_other_election",
        "too_many",
        "duplicate_candidate",
        "unopposed_without_decision",
        "decision_on_contested",
        "empty_choice",
        "position_twice",
    ],
)
def test_invalid_ballots_change_nothing(
    mutate: str, naits_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    election, codes = open_registry_election(naits_client, client)
    other = ready_election(naits_client, "Other election")
    matric = STUDENTS[0][0]
    voter = make_client()
    ballot = _check_in(voter, election["slug"], matric, codes[matric]).json()
    president, pro = ballot["positions"]
    pres_id = president["id"]
    c0, c1 = (c["id"] for c in president["candidates"])
    body = full_ballot(ballot)
    sel = body["selections"]

    if mutate == "missing_position":
        sel.pop()
    elif mutate == "unknown_position":
        sel.append({"position_id": str(uuid.uuid4()), "abstain": True})
    elif mutate == "candidate_of_other_position":
        sel[0]["candidate_ids"] = [pro["candidates"][0]["id"]]
    elif mutate == "candidate_of_other_election":
        sel[0]["candidate_ids"] = [other["positions"][0]["candidates"][0]["id"]]
    elif mutate == "too_many":
        sel[0]["candidate_ids"] = [c0, c1]
    elif mutate == "duplicate_candidate":
        sel[0]["candidate_ids"] = [c0, c0]
    elif mutate == "unopposed_without_decision":
        sel[1] = {"position_id": pro["id"], "candidate_ids": [pro["candidates"][0]["id"]]}
    elif mutate == "decision_on_contested":
        sel[0] = {"position_id": pres_id, "decision": "YES"}
    elif mutate == "empty_choice":
        sel[0] = {"position_id": pres_id}
    elif mutate == "position_twice":
        sel.append({"position_id": pres_id, "candidate_ids": [c1]})

    response = voter.post(f"{PUBLIC}/{election['slug']}/ballots", json=body)
    assert response.status_code == 422, (mutate, response.text)
    assert response.json()["error"]["code"] == "INVALID_BALLOT"
    assert _ballots(db, election["id"]) == 0
    assert _consumed(db, election["id"]) == 0
    # The session survives a rejected ballot so the voter can fix it.
    fixed = voter.post(f"{PUBLIC}/{election['slug']}/ballots", json=full_ballot(ballot))
    assert fixed.status_code == 201


def test_abstain_and_no_vote(
    naits_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    election, codes = open_registry_election(naits_client, client)
    matric = STUDENTS[0][0]
    voter = make_client()
    ballot = _check_in(voter, election["slug"], matric, codes[matric]).json()
    president, pro = ballot["positions"]
    body = {
        "selections": [
            {"position_id": president["id"], "abstain": True},  # allowed by default
            {"position_id": pro["id"], "decision": "NO"},
        ]
    }
    assert voter.post(f"{PUBLIC}/{election['slug']}/ballots", json=body).status_code == 201
    kinds = sorted(k.value for k in db.scalars(select(BallotChoice.kind)))
    assert kinds == [ChoiceKind.ABSTAIN.value, ChoiceKind.NO.value]


def test_open_mode_vote(naits_client: TestClient, make_client, db: Session) -> None:
    election = open_mode_election(naits_client)
    slug = election["slug"]
    info = make_client().get(f"{PUBLIC}/{slug}/voting").json()
    assert info["open"] is True and info["voting_mode"] == "OPEN"
    assert [f["field_key"] for f in info["fields"]] == ["matric", "full_name"]

    voter = make_client()
    answers = {"answers": {"matric": "ift/24u/1821", "full_name": "Grace Eze"}}
    ballot = voter.post(f"{PUBLIC}/{slug}/check-in", json=answers).json()
    assert ballot["voter_name"] == "Grace Eze"
    assert voter.post(f"{PUBLIC}/{slug}/ballots", json=full_ballot(ballot)).status_code == 201

    again = make_client().post(f"{PUBLIC}/{slug}/check-in", json=answers)
    assert again.json()["error"]["code"] == "ALREADY_VOTED"
    wrong = make_client().post(
        f"{PUBLIC}/{slug}/check-in",
        json={"answers": {"matric": "CSC/24U/1821", "full_name": "X Y"}},
    )
    assert wrong.status_code == 422
    voters = naits_client.get(f"{ELECTIONS}/{election['id']}/voters").json()["items"]
    assert [(v["matric"], v["source"], v["voted"]) for v in voters] == [
        ("IFT/24U/1821", "OPEN_CHECKIN", True)
    ]
    assert _ballots(db, election["id"]) == _consumed(db, election["id"]) == 1


def _race(election_id: str, tokens: list[str], selections: list[Selection]) -> list[str]:
    results: list[str] = []
    barrier = threading.Barrier(len(tokens))

    def attempt(token: str) -> None:
        with new_session() as db:
            election = db.get_one(Election, election_id)
            barrier.wait()
            try:
                voting.cast(db, election, token, selections)
                results.append("ok")
            except AppError as exc:
                results.append(exc.code)

    threads = [threading.Thread(target=attempt, args=(t,)) for t in tokens]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def _selections(ballot: dict) -> list[Selection]:
    president, pro = ballot["positions"]
    return [
        Selection(
            position_id=uuid.UUID(president["id"]),
            candidate_ids=[uuid.UUID(president["candidates"][0]["id"])],
        ),
        Selection(position_id=uuid.UUID(pro["id"]), decision="YES"),
    ]


def test_concurrent_votes_with_one_registry_entitlement(
    naits_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    """Many simultaneous check-ins + casts for the same voter: exactly one ballot."""
    election, codes = open_registry_election(naits_client, client)
    matric = STUDENTS[0][0]
    tokens, ballot = [], None
    for _ in range(8):
        voter = make_client()
        ballot = _check_in(voter, election["slug"], matric, codes[matric]).json()
        tokens.append(voter.cookies["mv_voter"])
    results = _race(election["id"], tokens, _selections(ballot))
    assert results.count("ok") == 1
    assert results.count("ALREADY_VOTED") == 7
    assert _ballots(db, election["id"]) == _consumed(db, election["id"]) == 1


def test_concurrent_open_mode_votes_for_one_matric(
    naits_client: TestClient, make_client, db: Session
) -> None:
    election = open_mode_election(naits_client)
    answers = {"answers": {"matric": "IFT/24U/1821", "full_name": "Grace Eze"}}
    tokens, ballot = [], None
    for _ in range(8):
        voter = make_client()
        ballot = voter.post(f"{PUBLIC}/{election['slug']}/check-in", json=answers).json()
        tokens.append(voter.cookies["mv_voter"])
    results = _race(election["id"], tokens, _selections(ballot))
    assert results.count("ok") == 1
    assert results.count("ALREADY_VOTED") == 7
    assert _ballots(db, election["id"]) == _consumed(db, election["id"]) == 1


def test_close_racing_with_votes_keeps_invariant(
    naits_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    """Closing while votes are in flight: every ballot is fully in or fully out."""
    election, codes = open_registry_election(naits_client, client)
    tokens, ballot = [], None
    for matric, _ in STUDENTS:
        voter = make_client()
        ballot = _check_in(voter, election["slug"], matric, codes[matric]).json()
        tokens.append(voter.cookies["mv_voter"])

    closer = threading.Thread(
        target=lambda: naits_client.post(
            f"{ELECTIONS}/{election['id']}/close", json={"reason": "Race test closing now"}
        )
    )
    closer.start()
    results = _race(election["id"], tokens, _selections(ballot))
    closer.join()
    assert set(results) <= {"ok", "ELECTION_NOT_OPEN"}
    assert _ballots(db, election["id"]) == _consumed(db, election["id"]) == results.count("ok")


def test_ballots_are_unlinkable_and_immutable(
    naits_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    election, codes = open_registry_election(naits_client, client)
    voter = make_client()
    ballot = _check_in(voter, election["slug"], STUDENTS[0][0], codes[STUDENTS[0][0]]).json()
    voter.post(f"{PUBLIC}/{election['slug']}/ballots", json=full_ballot(ballot))

    inspector = inspect(db.get_bind())
    assert {c["name"] for c in inspector.get_columns("ballots")} == {"id", "election_id"}
    assert {c["name"] for c in inspector.get_columns("ballot_choices")} == {
        "id", "ballot_id", "election_id", "position_id", "candidate_id", "kind",
    }  # fmt: skip
    assert "consumed_at" not in {c["name"] for c in inspector.get_columns("voting_entitlements")}

    for statement in ("UPDATE ballot_choices SET kind = 'NO'", "DELETE FROM ballots"):
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text(statement))
        db.rollback()
    for privilege in ("UPDATE", "DELETE"):
        for table in ("ballots", "ballot_choices"):
            assert (
                db.scalar(text(f"SELECT has_table_privilege('mv_app', '{table}', '{privilege}')"))
                is False
            )

    naits_client.post(f"{ELECTIONS}/{election['id']}/close", json={"reason": "Done voting today"})
    with pytest.raises(DBAPIError, match="only be cast while the election is open"):
        db.execute(text("INSERT INTO ballots (election_id) VALUES (:e)"), {"e": election["id"]})
    db.rollback()


def test_turnout_without_tally(
    naits_client: TestClient, client: TestClient, make_client, admin_client: TestClient
) -> None:
    election, codes = open_registry_election(naits_client, client)
    voter = make_client()
    ballot = _check_in(voter, election["slug"], STUDENTS[0][0], codes[STUDENTS[0][0]]).json()
    voter.post(f"{PUBLIC}/{election['slug']}/ballots", json=full_ballot(ballot))
    _check_in(make_client(), election["slug"], STUDENTS[1][0], "WRONG-CODE-0000")

    with new_session() as worker_db:
        assert voting.snapshot_turnout(worker_db) == 1
        assert voting.snapshot_turnout(worker_db) == 0  # not due again yet

    turnout = naits_client.get(f"{ELECTIONS}/{election['id']}/turnout").json()
    assert (turnout["eligible"], turnout["voted"], turnout["turnout_percent"]) == (3, 1, 33.3)
    assert turnout["rejections"] == {"BAD_CODE": 1}
    assert len(turnout["timeline"]) == 1
    assert (
        admin_client.get(f"/api/v1/admin/elections/{election['id']}/turnout").json()["voted"] == 1
    )

    summary = naits_client.get(f"{ELECTIONS}/{election['id']}").json()
    assert (summary["voters_count"], summary["votes_count"]) == (3, 1)
    # Nothing in the API reveals per-candidate counts while voting is open.
    assert "votes" not in str(turnout).replace("voted", "")


def test_logs_never_contain_identity_or_choices(
    naits_client: TestClient, client: TestClient, make_client, caplog: pytest.LogCaptureFixture
) -> None:  # type: ignore[no-untyped-def]
    election, codes = open_registry_election(naits_client, client)
    matric, name = STUDENTS[0]
    caplog.set_level(logging.DEBUG)

    voter = make_client()
    _check_in(make_client(), election["slug"], STUDENTS[1][0], "WRONG-CODE-0000")  # a refusal
    ballot = _check_in(voter, election["slug"], matric, codes[matric]).json()
    chosen = ballot["positions"][0]["candidates"][1]
    cast = voter.post(f"{PUBLIC}/{election['slug']}/ballots", json=full_ballot(ballot, president=1))
    assert cast.status_code == 201

    requests = [str(vars(r)) for r in caplog.records if r.name == "app.request"]
    assert any("/check-in" in r for r in requests) and any("/ballots" in r for r in requests)
    # Every attribute of every record, as a structured log handler would emit it.
    logged = "\n".join(str(vars(record)) for record in caplog.records).upper()
    for secret in (
        matric,
        STUDENTS[1][0],
        name,
        codes[matric],
        "WRONG-CODE-0000",
        chosen["id"],
        chosen["full_name"],
    ):
        assert secret.upper() not in logged, f"{secret!r} appeared in the logs"
