"""Authorization matrix, generated from the live route table.

New admin/elcom endpoints are covered automatically: if someone adds a route
without the router-level role dependency, these tests fail.
"""

import re
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import DepartmentFixture

_PATHS = create_app().openapi()["paths"]


def _routes(prefix: str) -> list[tuple[str, str]]:
    found = []
    for template, operations in _PATHS.items():
        if template.startswith(prefix):
            path = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), template)
            found.extend((method.upper(), path) for method in sorted(operations))
    return found


ADMIN_ROUTES = _routes("/api/v1/admin")
ELCOM_ROUTES = _routes("/api/v1/elcom")


def test_route_inventory_is_not_empty() -> None:
    assert len(ADMIN_ROUTES) >= 12
    assert len(ELCOM_ROUTES) >= 2


@pytest.mark.parametrize(("method", "path"), ADMIN_ROUTES + ELCOM_ROUTES)
def test_anonymous_is_rejected(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path, json={}).status_code == 401


@pytest.mark.parametrize(("method", "path"), ADMIN_ROUTES)
def test_elcom_cannot_use_admin_routes(naits_client: TestClient, method: str, path: str) -> None:
    response = naits_client.request(method, path, json={})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.parametrize(("method", "path"), ELCOM_ROUTES)
def test_admin_cannot_use_elcom_routes(admin_client: TestClient, method: str, path: str) -> None:
    assert admin_client.request(method, path, json={}).status_code == 403


def test_elcom_sees_only_its_own_department(
    naits_client: TestClient, ift: DepartmentFixture, csc: DepartmentFixture
) -> None:
    assert naits_client.get("/api/v1/elcom/dashboard").json()["department"]["id"] == ift.id
    logs = naits_client.get("/api/v1/elcom/audit-logs").json()["items"]
    assert logs
    assert {entry["department_id"] for entry in logs} == {ift.id}
    assert all(entry["ip_address"] is None for entry in logs)


def test_elcom_cannot_choose_department_via_query(
    naits_client: TestClient, ift: DepartmentFixture, csc: DepartmentFixture
) -> None:
    # Unknown query parameters are ignored; the department still comes from the session.
    logs = naits_client.get("/api/v1/elcom/audit-logs", params={"department_id": csc.id}).json()[
        "items"
    ]
    assert {entry["department_id"] for entry in logs} == {ift.id}


# ---------------------------------------------------------------------------
# Cross-department isolation with real resource IDs
# ---------------------------------------------------------------------------

_SAMPLE_BODIES = {
    ("PATCH", "/api/v1/elcom/elections/{election_id}"): {"title": "Hijacked title"},
    ("POST", "/api/v1/elcom/elections/{election_id}/extend"): {"closes_at": "2030-01-01T00:00:00Z"},
    ("POST", "/api/v1/elcom/elections/{election_id}/close"): {"reason": "Hijack attempt here"},
    ("POST", "/api/v1/elcom/elections/{election_id}/cancel"): {"reason": "Hijack attempt here"},
    ("POST", "/api/v1/elcom/elections/{election_id}/positions"): {"title": "Hijack"},
    ("PATCH", "/api/v1/elcom/elections/{election_id}/positions/{position_id}"): {"title": "Hijack"},
    ("POST", "/api/v1/elcom/elections/{election_id}/positions/reorder"): "ordered_ids",
    ("POST", "/api/v1/elcom/elections/{election_id}/candidates"): "candidate",
    ("PATCH", "/api/v1/elcom/elections/{election_id}/candidates/{candidate_id}"): {
        "full_name": "Hijacked Name"
    },
    ("PUT", "/api/v1/elcom/elections/{election_id}/voter-form"): {
        "title": "Hijacked form",
        "fields": [
            {"field_key": "matric", "field_type": "TEXT", "label": "Matric", "required": True},
            {"field_key": "full_name", "field_type": "TEXT", "label": "Name", "required": True},
        ],
    },
    ("POST", "/api/v1/elcom/elections/{election_id}/voters/bulk"): "bulk",
    ("POST", "/api/v1/elcom/elections/{election_id}/results/verify"): {"note": "Hijack"},
    ("POST", "/api/v1/elcom/elections/{election_id}/voters/{voter_id}/reject"): {
        "reason": "Hijack attempt here"
    },
    ("POST", "/api/v1/elcom/elections/{election_id}/voters/{voter_id}/dispute"): {
        "reason": "Hijack attempt here"
    },
}


def _scoped_routes() -> list[tuple[str, str, bool]]:
    found = []
    for template, operations in _PATHS.items():
        if template.startswith("/api/v1/elcom/") and "{election_id}" in template:
            for method, operation in operations.items():
                found.append((method.upper(), template, "requestBody" in operation))
    return found


@pytest.mark.parametrize(("method", "template", "has_body"), _scoped_routes())
def test_elcom_cannot_touch_another_departments_election(
    naits_client: TestClient,
    nacos_client: TestClient,
    client: TestClient,
    method: str,
    template: str,
    has_body: bool,
) -> None:
    public_client = client
    from tests.conftest import open_registration, ready_election, register_student, voter_id

    foreign = ready_election(nacos_client, "NACOS Election")
    position = foreign["positions"][0]
    candidate = position["candidates"][0]
    open_registration(nacos_client, foreign["id"])
    register_student(public_client, foreign["slug"], "CSC/23U/1111", "Bola Ade")
    foreign_voter = voter_id(nacos_client, foreign["id"], "CSC/23U/1111")
    voters_before = nacos_client.get(f"/api/v1/elcom/elections/{foreign['id']}/voters").json()
    path = (
        template.replace("{election_id}", foreign["id"])
        .replace("{position_id}", position["id"])
        .replace("{candidate_id}", candidate["id"])
        .replace("{source_election_id}", foreign["id"])
        .replace("{voter_id}", foreign_voter)
    )

    kwargs: dict = {}
    if template.endswith("/photo") and method == "PUT":
        kwargs["files"] = {"photo": ("x.png", b"not-an-image", "image/png")}
    elif has_body:
        sample = _SAMPLE_BODIES.get((method, template))
        assert sample is not None, f"add a sample body for {method} {template}"
        if sample == "ordered_ids":
            sample = {"ordered_ids": [p["id"] for p in foreign["positions"]]}
        elif sample == "candidate":
            sample = {"position_id": position["id"], "full_name": "Hijacker"}
        elif sample == "bulk":
            sample = {"action": "reject", "ids": [foreign_voter], "reason": "Hijack attempt"}
        kwargs["json"] = sample

    response = naits_client.request(method, path, **kwargs)
    assert response.status_code == 404, (method, path, response.text)

    # And nothing changed on the other department's side.
    after = nacos_client.get(f"/api/v1/elcom/elections/{foreign['id']}").json()
    assert after["version"] == foreign["version"]
    assert after["positions"] == foreign["positions"]
    voters_after = nacos_client.get(f"/api/v1/elcom/elections/{foreign['id']}/voters").json()
    assert voters_after == voters_before
