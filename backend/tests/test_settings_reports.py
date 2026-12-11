"""System settings (§6.18) and reports (§12)."""

import csv
import io

from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.db import new_session
from app.core.matric import DEFAULT_MATRIC_PATTERN
from app.modules.audit.models import AuditLog
from app.modules.results import service as results
from app.modules.voter_registry.retention import purge_expired
from tests.conftest import (
    ELECTIONS,
    STUDENTS,
    DepartmentFixture,
    full_ballot,
    open_registry_election,
)

SETTINGS = "/api/v1/admin/settings"
SHORT_PATTERN = r"^(?P<dept>[A-Z]{2,6})/(?P<serial>[0-9]{4})$"


def _vote(make_client, election: dict, matric: str, code: str) -> None:  # type: ignore[no-untyped-def]
    voter = make_client()
    ballot = voter.post(
        f"/api/v1/public/elections/{election['slug']}/check-in",
        json={"matric": matric, "voting_code": code},
    ).json()
    cast = voter.post(
        f"/api/v1/public/elections/{election['slug']}/ballots", json=full_ballot(ballot)
    )
    assert cast.status_code == 201, cast.text


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


def test_settings_defaults(admin_client: TestClient) -> None:
    body = admin_client.get(SETTINGS).json()
    assert body["default_matric_pattern"] == DEFAULT_MATRIC_PATTERN
    assert body["default_matric_pattern_is_builtin"] is True
    assert (body["pii_retention_days"], body["identity_retention_days"]) == (90, 365)


def test_default_matric_pattern_applies_everywhere_and_is_audited(
    admin_client: TestClient, naits_client: TestClient, db: Session
) -> None:
    changed = admin_client.patch(SETTINGS, json={"default_matric_pattern": SHORT_PATTERN})
    assert changed.status_code == 200, changed.text
    assert changed.json()["default_matric_pattern_is_builtin"] is False

    dashboard = naits_client.get("/api/v1/elcom/dashboard").json()
    assert dashboard["department"]["effective_matric_pattern"] == SHORT_PATTERN
    # Candidates are now validated against the new format.
    election = naits_client.post(ELECTIONS, json={"title": "NAITS Election", "year": 2026}).json()
    position = naits_client.post(
        f"{ELECTIONS}/{election['id']}/positions", json={"title": "President"}
    ).json()
    old_style = naits_client.post(
        f"{ELECTIONS}/{election['id']}/candidates",
        json={"position_id": position["id"], "full_name": "Amina Bello", "matric": "IFT/23U/1234"},
    )
    assert old_style.json()["error"]["code"] == "BAD_MATRIC_FORMAT"

    entry = db.scalar(select(AuditLog).where(AuditLog.action == "settings.updated"))
    assert entry is not None
    assert entry.meta["changes"]["default_matric_pattern"]["after"] == SHORT_PATTERN

    reset = admin_client.patch(SETTINGS, json={"default_matric_pattern": ""}).json()
    assert reset["default_matric_pattern"] == DEFAULT_MATRIC_PATTERN
    assert reset["default_matric_pattern_is_builtin"] is True


def test_settings_validation(admin_client: TestClient) -> None:
    bad_regex = admin_client.patch(SETTINGS, json={"default_matric_pattern": "^(?P<dept>[A-Z"})
    assert bad_regex.json()["error"]["code"] == "INVALID_MATRIC_PATTERN"
    no_groups = admin_client.patch(SETTINGS, json={"default_matric_pattern": "^[A-Z]+$"})
    assert no_groups.json()["error"]["code"] == "INVALID_MATRIC_PATTERN"
    too_short = admin_client.patch(SETTINGS, json={"pii_retention_days": 7})
    assert too_short.status_code == 422
    inverted = admin_client.patch(
        SETTINGS, json={"pii_retention_days": 200, "identity_retention_days": 100}
    )
    assert inverted.json()["error"]["code"] == "INVALID_RETENTION"
    unknown = admin_client.patch(SETTINGS, json={"rate_limit_multiplier": 100})
    assert unknown.status_code == 422


def test_matric_format_is_frozen_while_an_election_is_live(
    admin_client: TestClient, naits_client: TestClient, client: TestClient, ift: DepartmentFixture
) -> None:
    open_registry_election(naits_client, client)

    system = admin_client.patch(SETTINGS, json={"default_matric_pattern": SHORT_PATTERN})
    assert system.status_code == 409
    assert system.json()["error"]["code"] == "SETTING_IN_USE"
    department = admin_client.patch(
        f"/api/v1/admin/departments/{ift.id}", json={"matric_pattern": SHORT_PATTERN}
    )
    assert department.json()["error"]["code"] == "DEPARTMENT_HAS_LIVE_ELECTION"
    # Unrelated settings can still change.
    retention = admin_client.patch(SETTINGS, json={"pii_retention_days": 120})
    assert retention.status_code == 200


def test_retention_uses_the_configured_period(
    admin_client: TestClient, naits_client: TestClient, client: TestClient, db: Session
) -> None:
    election, _ = open_registry_election(naits_client, client)
    admin_client.patch(SETTINGS, json={"pii_retention_days": 120})
    db.execute(
        text(
            "UPDATE elections SET status = 'PUBLISHED', published_at = now() - interval '100 days'"
            " WHERE id = :e"
        ),
        {"e": election["id"]},
    )
    db.commit()
    with new_session() as worker_db:
        assert purge_expired(worker_db) == {"contact_data_deleted": 0, "identities_anonymised": 0}
    admin_client.patch(SETTINGS, json={"pii_retention_days": 90})
    with new_session() as worker_db:
        assert purge_expired(worker_db) == {"contact_data_deleted": 1, "identities_anonymised": 0}


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------


def test_participation_and_elcom_reports(
    admin_client: TestClient, naits_client: TestClient, client: TestClient, make_client
) -> None:  # type: ignore[no-untyped-def]
    election, codes = open_registry_election(naits_client, client)
    eid = election["id"]
    _vote(make_client, election, STUDENTS[0][0], codes[STUDENTS[0][0]])
    client.post(
        f"/api/v1/public/elections/{election['slug']}/check-in",
        json={"matric": STUDENTS[1][0], "voting_code": "WRONG-CODE-0000"},
    )

    stats = naits_client.get(f"{ELECTIONS}/{eid}/reports/registry-stats").json()
    assert stats["levels"] == [
        {"level": None, "registered": 3, "eligible": 3, "rejected": 0, "voted": 1}
    ]
    turnout = naits_client.get(f"{ELECTIONS}/{eid}/reports/turnout")
    assert turnout.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(turnout.text)))
    assert rows[0] == ["time", "voted"]
    assert ["voted", "1"] in rows and ["eligible", "3"] in rows
    assert any(r and r[0].startswith("refused: ") for r in rows)

    # Not counted yet: not in the participation report.
    assert admin_client.get("/api/v1/admin/reports/participation").json() == []
    naits_client.post(f"{ELECTIONS}/{eid}/close", json={"reason": "End of voting for test"})
    with new_session() as db:
        assert results.process_closed(db) == 1

    [row] = admin_client.get("/api/v1/admin/reports/participation").json()
    assert (row["department_code"], row["eligible"], row["voted"], row["turnout_percent"]) == (
        "IFT",
        3,
        1,
        33.3,
    )
    export = admin_client.get("/api/v1/admin/reports/participation/export")
    lines = list(csv.reader(io.StringIO(export.text)))
    assert lines[0][0] == "department" and lines[1][0] == "IFT" and lines[1][-1] == "33.3"


def test_participation_export_neutralises_formulas(
    admin_client: TestClient, naits_client: TestClient, client: TestClient
) -> None:
    election, _ = open_registry_election(naits_client, client)
    naits_client.post(f"{ELECTIONS}/{election['id']}/close", json={"reason": "End of voting test"})
    with new_session() as db:
        db.execute(
            text("UPDATE elections SET title = '=HYPERLINK(1)' WHERE id = :e"),
            {"e": election["id"]},
        )
        db.commit()
        results.process_closed(db)
    export = admin_client.get("/api/v1/admin/reports/participation/export").text
    assert "'=HYPERLINK(1)" in export
