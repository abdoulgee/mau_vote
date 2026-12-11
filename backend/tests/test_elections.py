import re

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog
from app.modules.elections.models import Election
from tests.conftest import (
    ELECTIONS,
    DepartmentFixture,
    create_election,
    iso_in,
    ready_election,
)


def test_create_election_takes_department_from_session(
    naits_client: TestClient, ift: DepartmentFixture, db: Session
) -> None:
    body = create_election(naits_client)
    assert body["department_id"] == ift.id
    assert body["department_code"] == "IFT"
    assert body["accepted_codes"] == ["IFT"]
    assert body["status"] == "DRAFT"
    assert body["voting_mode"] == "REGISTRY"  # registration works from day one
    assert re.fullmatch(r"ift-2026-[a-z2-9]{6}", body["slug"])
    assert body["public_path"] == f"/e/{body['slug']}"
    assert "edit" in body["allowed_actions"]
    assert db.scalar(select(AuditLog.action).where(AuditLog.action == "election.created"))


def test_client_cannot_choose_department(naits_client: TestClient, csc: DepartmentFixture) -> None:
    for extra in ({"department_id": csc.id}, {"status": "OPEN"}, {"department_code": "CSC"}):
        response = naits_client.post(ELECTIONS, json={"title": "Sneaky", "year": 2026, **extra})
        assert response.status_code == 422, extra


def test_list_is_scoped_to_own_department(
    naits_client: TestClient, nacos_client: TestClient
) -> None:
    create_election(naits_client, "NAITS Election")
    create_election(nacos_client, "NACOS Election")
    titles = [e["title"] for e in naits_client.get(ELECTIONS).json()["items"]]
    assert titles == ["NAITS Election"]


def test_update_draft_configuration(naits_client: TestClient, db: Session) -> None:
    eid = create_election(naits_client)["id"]
    response = naits_client.patch(
        f"{ELECTIONS}/{eid}",
        json={
            "title": "NAITS Election 2026",
            "voting_mode": "OPEN",
            "opens_at": iso_in(days=1),
            "closes_at": iso_in(days=1, hours=8),
            "accepted_codes": ["ift", "INT"],
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["title"] == "NAITS Election 2026"
    assert body["accepted_codes"] == ["IFT", "INT"]
    assert body["version"] == 2
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "election.updated"))
    assert entry is not None
    assert set(entry.meta["changes"]) >= {"title", "voting_mode", "opens_at", "accepted_codes"}


def test_update_validation(naits_client: TestClient) -> None:
    eid = create_election(naits_client)["id"]
    cases = [
        ({"opens_at": iso_in(hours=5), "closes_at": iso_in(hours=1)}, 422),
        ({"opens_at": "2026-12-01T09:00:00"}, 422),  # naive datetime
        ({"accepted_codes": ["CSC"]}, 422),  # must include IFT
        ({"accepted_codes": ["IFT", "AA", "BB", "CC", "DD"]}, 422),  # at most 3 extra
        ({"matric_pattern": "^[A-Z]+$"}, 422),  # no dept group
        ({"title": None}, 422),
    ]
    for body, expected in cases:
        response = naits_client.patch(f"{ELECTIONS}/{eid}", json=body)
        assert response.status_code == expected, (body, response.text)


def test_three_extra_matric_codes_are_accepted(naits_client: TestClient) -> None:
    eid = create_election(naits_client)["id"]
    body = naits_client.patch(
        f"{ELECTIONS}/{eid}", json={"accepted_codes": ["IFT", "INT", "ICT", "CYB"]}
    ).json()
    assert body["accepted_codes"] == ["IFT", "INT", "ICT", "CYB"]


def test_if_match_detects_concurrent_edit(naits_client: TestClient) -> None:
    election = create_election(naits_client)
    url = f"{ELECTIONS}/{election['id']}"
    ok = naits_client.patch(url, json={"title": "First edit"}, headers={"If-Match": "1"})
    assert ok.status_code == 200
    stale = naits_client.patch(url, json={"title": "Second edit"}, headers={"If-Match": "1"})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"


def test_changing_voting_mode_resets_open_mode_acknowledgement(naits_client: TestClient) -> None:
    eid = create_election(naits_client)["id"]
    assert naits_client.post(f"{ELECTIONS}/{eid}/acknowledge-open-mode").status_code == 409
    naits_client.patch(f"{ELECTIONS}/{eid}", json={"voting_mode": "OPEN"})
    acked = naits_client.post(f"{ELECTIONS}/{eid}/acknowledge-open-mode").json()
    assert acked["open_mode_ack_at"] is not None
    switched = naits_client.patch(f"{ELECTIONS}/{eid}", json={"voting_mode": "REGISTRY"}).json()
    assert switched["open_mode_ack_at"] is None


def test_department_code_change_does_not_affect_existing_election(
    admin_client: TestClient, naits_client: TestClient, ift: DepartmentFixture
) -> None:
    eid = create_election(naits_client)["id"]
    admin_client.patch(f"/api/v1/admin/departments/{ift.id}", json={"code": "INT"})
    body = naits_client.get(f"{ELECTIONS}/{eid}").json()
    assert body["department_code"] == "IFT"
    assert body["accepted_codes"] == ["IFT"]
    assert create_election(naits_client, "Later election")["department_code"] == "INT"


def test_delete_draft_election(naits_client: TestClient, db: Session) -> None:
    election = ready_election(naits_client)
    assert naits_client.delete(f"{ELECTIONS}/{election['id']}").status_code == 204
    assert db.get(Election, election["id"]) is None
    assert naits_client.get(f"{ELECTIONS}/{election['id']}").status_code == 404


def test_readiness_lists_problems(naits_client: TestClient) -> None:
    eid = create_election(naits_client)["id"]
    body = naits_client.get(f"{ELECTIONS}/{eid}/readiness").json()
    assert body["ready"] is False
    failing = {c["code"] for c in body["checks"] if not c["ok"]}
    assert {"positions", "candidates"} <= failing
    # No voting window: the ELCOM starts and ends voting by hand.
    assert not {"schedule_set", "opens_in_future", "window_length"} & {
        c["code"] for c in body["checks"]
    }

    ready = ready_election(naits_client, "Ready one")
    assert naits_client.get(f"{ELECTIONS}/{ready['id']}/readiness").json()["ready"] is True


def test_elcom_dashboard_shows_current_election(naits_client: TestClient) -> None:
    create_election(naits_client, "Old draft")
    election = ready_election(naits_client, "Live one")
    naits_client.post(f"{ELECTIONS}/{election['id']}/schedule")
    dashboard = naits_client.get("/api/v1/elcom/dashboard").json()
    assert dashboard["current_election"]["title"] == "Live one"
    assert dashboard["elections_total"] == 2


def test_admin_sees_all_elections_read_only(
    admin_client: TestClient, naits_client: TestClient, nacos_client: TestClient
) -> None:
    a = create_election(naits_client, "NAITS Election")
    create_election(nacos_client, "NACOS Election")
    listing = admin_client.get("/api/v1/admin/elections").json()
    assert listing["total"] == 2
    detail = admin_client.get(f"/api/v1/admin/elections/{a['id']}").json()
    assert detail["title"] == "NAITS Election"
    assert detail["allowed_actions"] == []  # drafts: nothing the admin may do
    # The admin has no route to edit election content.
    assert admin_client.patch(f"{ELECTIONS}/{a['id']}", json={"title": "x"}).status_code == 403


def test_admin_candidate_search(admin_client: TestClient, naits_client: TestClient) -> None:
    ready_election(naits_client)
    body = admin_client.get("/api/v1/admin/candidates", params={"q": "amina"}).json()
    assert body["total"] == 1
    assert body["items"][0]["position_title"] == "President"
    assert body["items"][0]["department_code"] == "IFT"
