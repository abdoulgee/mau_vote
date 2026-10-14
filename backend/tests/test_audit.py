import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.modules.audit import service as audit
from app.modules.audit.models import AuditLog
from tests.conftest import DepartmentFixture


def test_chain_verifies(admin_client: TestClient, ift: DepartmentFixture, db: Session) -> None:
    result = admin_client.get("/api/v1/admin/audit-logs/verify").json()
    assert result["ok"] is True
    assert result["checked"] == db.scalar(select(text("count(*)")).select_from(AuditLog))
    assert result["checked"] >= 4


def test_audit_rows_cannot_be_updated_or_deleted(
    admin_client: TestClient, ift: DepartmentFixture, db: Session
) -> None:
    for statement in ("UPDATE audit_logs SET action = 'x'", "DELETE FROM audit_logs"):
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text(statement))
        db.rollback()


def test_runtime_role_has_insert_only_on_audit_logs(db: Session) -> None:
    privileges = {
        p: db.scalar(text(f"SELECT has_table_privilege('mv_app', 'audit_logs', '{p}')"))
        for p in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE")
    }
    assert privileges == {
        "SELECT": True,
        "INSERT": True,
        "UPDATE": False,
        "DELETE": False,
        "TRUNCATE": False,
    }


def test_tampering_is_detected(
    admin_client: TestClient, ift: DepartmentFixture, db: Session
) -> None:
    target = db.scalars(select(AuditLog.id).order_by(AuditLog.id)).all()[1]
    # Simulate an attacker with owner rights who bypasses the trigger.
    db.execute(text("ALTER TABLE audit_logs DISABLE TRIGGER audit_logs_append_only"))
    db.execute(
        text("UPDATE audit_logs SET metadata = '{\"forged\": true}' WHERE id = :id"), {"id": target}
    )
    db.execute(text("ALTER TABLE audit_logs ENABLE TRIGGER audit_logs_append_only"))
    db.commit()

    result = audit.verify_chain(db)
    assert result.ok is False
    assert result.first_broken_id == target


def test_admin_can_filter_audit_log(admin_client: TestClient, ift: DepartmentFixture) -> None:
    body = admin_client.get(
        "/api/v1/admin/audit-logs", params={"action": "department.", "department_id": ift.id}
    ).json()
    assert [e["action"] for e in body["items"]] == ["department.created"]
    assert body["items"][0]["actor_username"] == "admin"
    assert body["items"][0]["department_code"] == "IFT"


def test_admin_dashboard_counts(
    admin_client: TestClient, ift: DepartmentFixture, csc: DepartmentFixture
) -> None:
    admin_client.post(f"/api/v1/admin/departments/{csc.id}/account/disable")
    body = admin_client.get("/api/v1/admin/dashboard").json()
    assert body["departments_total"] == 2
    assert body["departments_active"] == 2
    assert body["accounts_disabled"] == 1
    assert body["accounts_pending_setup"] == 0
    # admin login + 3 entries per department (created, account created, password set) + disable
    assert len(body["recent_activity"]) == 8


def test_admin_can_filter_audit_log_by_election(
    admin_client: TestClient, naits_client: TestClient
) -> None:
    from tests.conftest import create_election

    first = create_election(naits_client, "First election")
    create_election(naits_client, "Second election")
    body = admin_client.get("/api/v1/admin/audit-logs", params={"election_id": first["id"]}).json()
    assert [e["action"] for e in body["items"]] == ["election.created"]
