"""Extra matric codes a department manages in its own settings."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog
from tests.conftest import DepartmentFixture, create_election

CODES = "/api/v1/elcom/department/codes"


def test_elcom_adds_codes_and_new_elections_accept_them(
    naits_client: TestClient, admin_client: TestClient, ift: DepartmentFixture, db: Session
) -> None:
    saved = naits_client.put(CODES, json={"extra_codes": [" int ", "COM", "INT", "IFT"]})
    assert saved.status_code == 200, saved.text
    # Trimmed, upper-cased, de-duplicated; the department's own code is never "extra".
    assert saved.json()["extra_codes"] == ["INT", "COM"]
    assert naits_client.get("/api/v1/elcom/department").json()["extra_codes"] == ["INT", "COM"]
    assert admin_client.get(f"/api/v1/admin/departments/{ift.id}").json()["extra_codes"] == [
        "INT",
        "COM",
    ]
    audit = db.scalar(
        select(AuditLog).where(AuditLog.action == "department.extra_codes_changed")
    )
    assert audit is not None and audit.meta == {"before": [], "after": ["INT", "COM"]}

    election = create_election(naits_client)
    assert election["accepted_codes"] == ["IFT", "INT", "COM"]


def test_codes_can_be_removed(naits_client: TestClient) -> None:
    naits_client.put(CODES, json={"extra_codes": ["INT"]})
    cleared = naits_client.put(CODES, json={"extra_codes": []})
    assert cleared.status_code == 200 and cleared.json()["extra_codes"] == []
    assert create_election(naits_client)["accepted_codes"] == ["IFT"]


def test_rejects_too_many_bad_and_other_departments_codes(
    naits_client: TestClient, csc: DepartmentFixture
) -> None:
    assert naits_client.put(CODES, json={"extra_codes": ["AA", "BB", "CC", "DD"]}).status_code == 422
    assert naits_client.put(CODES, json={"extra_codes": ["I1"]}).status_code == 422
    taken = naits_client.put(CODES, json={"extra_codes": ["CSC"]})
    assert taken.status_code == 409
    assert taken.json()["error"]["code"] == "CODE_BELONGS_TO_OTHER_DEPARTMENT"


def test_admin_code_change_drops_it_from_extras(
    naits_client: TestClient, admin_client: TestClient, ift: DepartmentFixture
) -> None:
    naits_client.put(CODES, json={"extra_codes": ["INT", "COM"]})
    out = admin_client.patch(f"/api/v1/admin/departments/{ift.id}", json={"code": "INT"})
    assert out.status_code == 200, out.text
    assert out.json()["code"] == "INT" and out.json()["extra_codes"] == ["COM"]
