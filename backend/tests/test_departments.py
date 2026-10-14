from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog
from app.modules.users.models import User, UserRole
from tests.conftest import (
    ELCOM_PASSWORD,
    DepartmentFixture,
    create_department,
    login,
    token_from_link,
)

DEPARTMENTS = "/api/v1/admin/departments"


def _actions(db: Session) -> list[str]:
    return list(db.scalars(select(AuditLog.action).order_by(AuditLog.id)))


def test_create_department_creates_passwordless_elcom_account(
    admin_client: TestClient, db: Session
) -> None:
    response = admin_client.post(
        DEPARTMENTS,
        json={
            "name": "Information Technology",
            "code": "ift",
            "management_name": "NAITS",
            "username": "NAITS",
        },
    )
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["department"]["code"] == "IFT"  # normalized
    assert body["department"]["account"]["has_password"] is False
    assert body["setup_link"]["purpose"] == "SETUP"
    assert body["setup_link"]["link"].startswith("http://testserver/reset-password/")

    account = db.scalar(select(User).where(User.username == "NAITS"))
    assert account is not None
    assert account.role == UserRole.DEPARTMENT_ELCOM
    assert str(account.department_id) == body["department"]["id"]
    assert account.password_hash is None
    assert "department.created" in _actions(db)
    assert "account.created" in _actions(db)


def test_account_cannot_log_in_before_setup(admin_client: TestClient, client: TestClient) -> None:
    create_department(
        admin_client, name="Accounting", code="ACC", management_name="ANAS", username="ANAS"
    )
    response = client.post("/api/v1/auth/login", json={"username": "ANAS", "password": "anything"})
    assert response.status_code == 401


def test_setup_link_is_single_use(admin_client: TestClient, client: TestClient) -> None:
    dept = create_department(
        admin_client, name="Accounting", code="ACC", management_name="ANAS", username="ANAS"
    )
    token = token_from_link(dept.setup_link)
    first = client.post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": ELCOM_PASSWORD}
    )
    assert first.status_code == 204
    again = client.post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": ELCOM_PASSWORD + "!"}
    )
    assert again.status_code == 400
    assert again.json()["error"]["code"] == "INVALID_RESET_TOKEN"


def test_elcom_login_reports_department(naits_client: TestClient) -> None:
    me = naits_client.get("/api/v1/auth/me").json()
    assert me["role"] == "DEPARTMENT_ELCOM"
    assert me["department"]["code"] == "IFT"
    assert me["department"]["management_name"] == "NAITS"

    dashboard = naits_client.get("/api/v1/elcom/dashboard").json()
    assert dashboard["department"]["code"] == "IFT"
    assert dashboard["current_election"] is None


def test_duplicate_code_name_and_username_conflict(
    admin_client: TestClient, ift: DepartmentFixture
) -> None:
    base = {"name": "Other", "code": "OTH", "management_name": "XY", "username": "OTHER"}
    for override, code in [
        ({"code": "IFT"}, "DEPARTMENT_CODE_TAKEN"),
        ({"name": "information technology"}, "DEPARTMENT_NAME_TAKEN"),
        ({"username": "naits"}, "USERNAME_TAKEN"),
    ]:
        response = admin_client.post(DEPARTMENTS, json=base | override)
        assert response.status_code == 409, override
        assert response.json()["error"]["code"] == code


def test_invalid_inputs_are_rejected(admin_client: TestClient) -> None:
    base = {"name": "Other", "code": "OTH", "management_name": "X1", "username": "OTHER"}
    for override in [
        {"code": "I1"},
        {"code": "A"},
        {"username": "a b"},
        {"matric_pattern": "^[A-Z]+$"},  # no dept group
        {"department_id": "00000000-0000-0000-0000-000000000000"},  # smuggled field
    ]:
        response = admin_client.post(DEPARTMENTS, json=base | override)
        assert response.status_code == 422, override


def test_update_department_and_code_change_is_audited(
    admin_client: TestClient, ift: DepartmentFixture, db: Session
) -> None:
    response = admin_client.patch(
        f"{DEPARTMENTS}/{ift.id}", json={"code": "INT", "management_name": "NAITS-MAU"}
    )
    assert response.status_code == 200
    assert response.json()["code"] == "INT"

    entry = db.scalar(select(AuditLog).where(AuditLog.action == "department.code_changed"))
    assert entry is not None
    assert entry.meta == {"before": "IFT", "after": "INT"}

    reset = admin_client.patch(f"{DEPARTMENTS}/{ift.id}", json={"name": None})
    assert reset.status_code == 422


def test_matric_pattern_override_and_reset(
    admin_client: TestClient, ift: DepartmentFixture
) -> None:
    pattern = r"^(?P<dept>[A-Z]{3})/(?P<serial>[0-9]{4})$"
    response = admin_client.patch(f"{DEPARTMENTS}/{ift.id}", json={"matric_pattern": pattern})
    assert response.json()["effective_matric_pattern"] == pattern
    response = admin_client.patch(f"{DEPARTMENTS}/{ift.id}", json={"matric_pattern": None})
    assert response.json()["matric_pattern"] is None


def test_deactivating_department_ends_elcom_sessions_and_blocks_login(
    admin_client: TestClient, naits_client: TestClient, ift: DepartmentFixture, client: TestClient
) -> None:
    assert admin_client.post(f"{DEPARTMENTS}/{ift.id}/deactivate").json()["is_active"] is False
    assert naits_client.get("/api/v1/auth/me").status_code == 401
    response = client.post(
        "/api/v1/auth/login", json={"username": ift.username, "password": ift.password}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "DEPARTMENT_INACTIVE"

    admin_client.post(f"{DEPARTMENTS}/{ift.id}/activate")
    login(client, ift.username, ift.password)


def test_disable_and_enable_account(
    admin_client: TestClient, naits_client: TestClient, ift: DepartmentFixture, client: TestClient
) -> None:
    body = admin_client.post(f"{DEPARTMENTS}/{ift.id}/account/disable").json()
    assert body["account"]["is_active"] is False
    assert naits_client.get("/api/v1/auth/me").status_code == 401
    response = client.post(
        "/api/v1/auth/login", json={"username": ift.username, "password": ift.password}
    )
    assert response.json()["error"]["code"] == "ACCOUNT_DISABLED"

    admin_client.post(f"{DEPARTMENTS}/{ift.id}/account/enable")
    login(client, ift.username, ift.password)


def test_admin_password_reset_invalidates_old_password_and_sessions(
    admin_client: TestClient,
    naits_client: TestClient,
    ift: DepartmentFixture,
    client: TestClient,
    db: Session,
) -> None:
    response = admin_client.post(f"{DEPARTMENTS}/{ift.id}/account/reset-password")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    link = response.json()["link"]
    assert response.json()["purpose"] == "RESET"

    assert naits_client.get("/api/v1/auth/me").status_code == 401
    old = client.post(
        "/api/v1/auth/login", json={"username": ift.username, "password": ift.password}
    )
    assert old.status_code == 401

    new_password = "brand new orange passphrase"
    done = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token_from_link(link), "new_password": new_password},
    )
    assert done.status_code == 204
    login(client, ift.username, new_password)

    # The link itself must never be written to the audit log.
    for meta in db.scalars(select(AuditLog.meta)):
        assert token_from_link(link) not in str(meta)


def test_new_reset_link_replaces_previous(
    admin_client: TestClient, ift: DepartmentFixture, client: TestClient
) -> None:
    first = admin_client.post(f"{DEPARTMENTS}/{ift.id}/account/reset-password").json()["link"]
    admin_client.post(f"{DEPARTMENTS}/{ift.id}/account/reset-password")
    response = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token_from_link(first), "new_password": "another orange passphrase"},
    )
    assert response.status_code == 400


def test_list_departments_with_search(
    admin_client: TestClient, ift: DepartmentFixture, csc: DepartmentFixture
) -> None:
    body = admin_client.get(DEPARTMENTS).json()
    assert body["total"] == 2
    assert [d["code"] for d in body["items"]] == ["CSC", "IFT"]
    assert admin_client.get(DEPARTMENTS, params={"q": "naits"}).json()["total"] == 1


def test_unknown_department_is_404(admin_client: TestClient) -> None:
    response = admin_client.get(f"{DEPARTMENTS}/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
