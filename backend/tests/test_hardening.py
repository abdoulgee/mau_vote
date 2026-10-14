"""Phase 6: two-factor sign-in, retention, public register, Turnstile, oversight, demo seed."""

import csv
import io
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core import totp
from app.core.config import get_settings
from app.core.db import new_session
from app.modules.users.models import User
from app.modules.voter_registry.retention import purge_expired
from tests.conftest import (
    ADMIN_PASSWORD,
    ELECTIONS,
    STUDENTS,
    DepartmentFixture,
    full_ballot,
    login,
    open_registration,
    open_registry_election,
    ready_election,
    register_student,
)

LOGIN = "/api/v1/auth/login"


def _enable_totp(client: TestClient, password: str) -> str:
    setup = client.post("/api/v1/auth/totp/setup", json={"current_password": password}).json()
    assert setup["otpauth_uri"].startswith("otpauth://totp/MAU%20VOTE")
    secret = setup["secret"]
    # Use the previous time-step so later logins in the same test get a fresh code.
    previous = totp.code_at(secret, time.time() - totp.STEP_SECONDS)
    assert client.post("/api/v1/auth/totp/confirm", json={"code": previous}).status_code == 204
    return secret


def test_totp_login_flow(admin_client: TestClient, client: TestClient, db: Session) -> None:
    secret = _enable_totp(admin_client, ADMIN_PASSWORD)
    assert admin_client.get("/api/v1/auth/me").json()["totp_enabled"] is True

    stored = db.scalar(select(User.totp_secret_enc).where(User.username == "admin"))
    assert stored is not None and secret.encode() not in stored  # encrypted at rest

    needs = client.post(LOGIN, json={"username": "admin", "password": ADMIN_PASSWORD})
    assert needs.json()["error"]["code"] == "TOTP_REQUIRED"
    wrong = client.post(
        LOGIN, json={"username": "admin", "password": ADMIN_PASSWORD, "totp_code": "000000"}
    )
    assert wrong.json()["error"]["code"] == "INVALID_TOTP"

    code = totp.code_at(secret)
    ok = client.post(
        LOGIN, json={"username": "admin", "password": ADMIN_PASSWORD, "totp_code": code}
    )
    assert ok.status_code == 200
    replay = client.post(
        LOGIN, json={"username": "admin", "password": ADMIN_PASSWORD, "totp_code": code}
    )
    assert replay.json()["error"]["code"] == "INVALID_TOTP"  # a code works once


def test_totp_required_for_admin(admin_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "require_admin_totp", True)
    blocked = admin_client.get("/api/v1/admin/departments")
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "TOTP_ENROLLMENT_REQUIRED"
    me = admin_client.get("/api/v1/auth/me").json()
    assert (me["totp_required"], me["totp_enabled"]) == (True, False)

    secret = _enable_totp(admin_client, ADMIN_PASSWORD)
    assert admin_client.get("/api/v1/admin/departments").status_code == 200
    refused = admin_client.post(
        "/api/v1/auth/totp/disable",
        json={"current_password": ADMIN_PASSWORD, "code": totp.code_at(secret)},
    )
    assert refused.json()["error"]["code"] == "TOTP_REQUIRED_FOR_ROLE"


def test_elcom_can_disable_and_admin_reset_clears_totp(
    naits_client: TestClient, admin_client: TestClient, ift: DepartmentFixture, client: TestClient
) -> None:
    secret = _enable_totp(naits_client, ift.password)
    disabled = naits_client.post(
        "/api/v1/auth/totp/disable",
        json={"current_password": ift.password, "code": totp.code_at(secret)},
    )
    assert disabled.status_code == 204

    _enable_totp(naits_client, ift.password)
    admin_client.post(f"/api/v1/admin/departments/{ift.id}/account/reset-password")
    link = admin_client.post(f"/api/v1/admin/departments/{ift.id}/account/reset-password").json()[
        "link"
    ]
    client.post(
        "/api/v1/auth/reset-password",
        json={"token": link.rsplit("/", 1)[1], "new_password": "lost phone recovery pass"},
    )
    login(client, ift.username, "lost phone recovery pass")  # no code needed any more


def test_public_register_for_objections(naits_client: TestClient, client: TestClient) -> None:
    election = ready_election(naits_client)
    eid = election["id"]
    naits_client.put(
        f"{ELECTIONS}/{eid}/voter-form",
        json={
            "title": "Registration",
            "auto_approve": False,
            "public_register": True,
            "fields": [
                {"field_key": "matric", "field_type": "TEXT", "label": "Matric", "required": True},
                {"field_key": "full_name", "field_type": "TEXT", "label": "Name", "required": True},
            ],
        },
    )
    open_registration(naits_client, eid)
    register_student(client, election["slug"], "IFT/23U/2001", "Pending Person")
    register_student(client, election["slug"], "IFT/23U/2002", "Approved Person")
    voters = naits_client.get(f"{ELECTIONS}/{eid}/voters", params={"q": "2002"}).json()["items"]
    naits_client.post(f"{ELECTIONS}/{eid}/voters/{voters[0]['id']}/approve")

    listing = client.get(f"/api/v1/public/elections/{election['slug']}/register-list").json()
    assert listing["matrics"] == ["IFT/23U/2002"]
    assert "Approved Person" not in json.dumps(listing)  # matric numbers only

    naits_client.post(f"{ELECTIONS}/{eid}/schedule")
    naits_client.post(f"{ELECTIONS}/{eid}/open")
    assert (
        client.get(f"/api/v1/public/elections/{election['slug']}/register-list").status_code == 404
    )


def test_turnstile_enforced_when_configured(
    naits_client: TestClient, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    election = ready_election(naits_client)
    open_registration(naits_client, election["id"])
    monkeypatch.setattr(get_settings(), "turnstile_secret", "test-secret")
    url = f"/api/v1/public/elections/{election['slug']}/registrations"
    body = {"answers": {"matric": "IFT/23U/2001", "full_name": "Amina Bello"}}
    assert client.post(url, json=body).json()["error"]["code"] == "HUMAN_CHECK_REQUIRED"

    class FakeResponse(io.BytesIO):
        def __enter__(self):  # type: ignore[no-untyped-def]
            return self

        def __exit__(self, *args: object) -> None:
            return None

    calls: list[bytes] = []

    def fake_urlopen(url: str, data: bytes, timeout: int):  # type: ignore[no-untyped-def]
        calls.append(data)
        return FakeResponse(json.dumps({"success": b"good" in data}).encode())

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    bad = client.post(url, json={**body, "turnstile_token": "bad"})
    assert bad.json()["error"]["code"] == "HUMAN_CHECK_FAILED"
    good = client.post(url, json={**body, "turnstile_token": "good"})
    assert good.status_code == 201
    assert b"secret=test-secret" in calls[0]


def test_retention_purges_then_anonymises(
    naits_client: TestClient, client: TestClient, make_client, db: Session
) -> None:
    election, codes = open_registry_election(naits_client, client)
    eid = election["id"]
    voter = make_client()
    ballot = voter.post(
        f"/api/v1/public/elections/{election['slug']}/check-in",
        json={"matric": STUDENTS[0][0], "voting_code": codes[STUDENTS[0][0]]},
    ).json()
    voter.post(f"/api/v1/public/elections/{election['slug']}/ballots", json=full_ballot(ballot))
    db.execute(
        text(
            'UPDATE voter_submissions SET answers = \'{"phone": "+2348031234567"}\' WHERE election_id = :e'
        ),
        {"e": eid},
    )
    db.execute(
        text(
            "UPDATE elections SET status = 'PUBLISHED', published_at = now() - interval '100 days' WHERE id = :e"
        ),
        {"e": eid},
    )
    db.commit()

    with new_session() as worker_db:
        assert purge_expired(worker_db) == {"contact_data_deleted": 1, "identities_anonymised": 0}
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM voter_submissions WHERE election_id = :e AND answers <> '{}'"
            ),
            {"e": eid},
        )
        == 0
    )
    assert (
        db.scalar(text("SELECT count(*) FROM voter_submissions WHERE full_name = 'Amina Bello'"))
        == 1
    )

    db.execute(
        text("UPDATE elections SET published_at = now() - interval '400 days' WHERE id = :e"),
        {"e": eid},
    )
    db.commit()
    with new_session() as worker_db:
        assert purge_expired(worker_db) == {"contact_data_deleted": 0, "identities_anonymised": 1}
    names = set(
        db.scalars(
            text("SELECT full_name FROM voter_submissions WHERE election_id = :e"), {"e": eid}
        )
    )
    assert names == {"(removed)"}
    # Counts survive anonymisation.
    summary = naits_client.get(f"{ELECTIONS}/{eid}/voters/summary").json()
    assert (summary["total"], summary["voted"]) == (3, 1)
    with new_session() as worker_db:
        assert purge_expired(worker_db) == {"contact_data_deleted": 0, "identities_anonymised": 0}


def test_oversight_report_and_audit_anchor(
    admin_client: TestClient, naits_client: TestClient, client: TestClient
) -> None:
    election, _codes = open_registry_election(naits_client, client)
    for _ in range(3):
        client.post(
            f"/api/v1/public/elections/{election['slug']}/check-in",
            json={"matric": STUDENTS[0][0], "voting_code": "WRONG-CODE-0000"},
        )
    rows = admin_client.get("/api/v1/admin/reports/registry-oversight").json()
    row = next(r for r in rows if r["election_id"] == election["id"])
    assert (row["registered"], row["eligible"], row["failed_code_attempts"]) == (3, 3, 3)

    verified = admin_client.get("/api/v1/admin/audit-logs/verify").json()
    assert verified["ok"] is True
    assert len(verified["latest_hash"]) == 64


def test_seed_demo_creates_a_votable_election(
    client: TestClient, make_client, tmp_path: Path
) -> None:
    from app.demo import seed

    out = tmp_path / "codes.csv"
    seed(5, True, out)
    rows = list(csv.DictReader(out.open()))
    assert len(rows) == 5
    voter = make_client()
    checked = voter.post(
        f"/api/v1/public/elections/{rows[0]['slug']}/check-in",
        json={"matric": rows[0]["matric"], "voting_code": rows[0]["voting_code"]},
    )
    assert checked.status_code == 200, checked.text
    assert [p["title"] for p in checked.json()["positions"]][:2] == [
        "President",
        "General Secretary",
    ]


def test_rate_limit_multiplier(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, admin_user: User
) -> None:
    monkeypatch.setattr(get_settings(), "rate_limit_multiplier", 3.0)
    statuses = [
        client.post(LOGIN, json={"username": "nobody", "password": "x"}).status_code
        for _ in range(25)
    ]
    assert 429 not in statuses  # 10/min per username, tripled
