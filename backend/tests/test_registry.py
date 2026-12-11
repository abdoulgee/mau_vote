"""Voter registry: form builder, registration, review, entitlements."""

import csv
import io

from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog
from app.modules.voter_registry.models import EntitlementStatus, VotingEntitlement
from tests.conftest import (
    ELECTIONS,
    create_election,
    iso_in,
    open_registration,
    ready_election,
    register_student,
    voter_id,
)

PUBLIC = "/api/v1/public/elections"

LEVEL = {
    "field_key": "level",
    "field_type": "DROPDOWN",
    "label": "Level",
    "required": True,
    "options": [{"value": "100", "label": "100 Level"}, {"value": "200", "label": "200 Level"}],
}
PHONE = {"field_key": "phone", "field_type": "PHONE", "label": "Phone"}
EMAIL = {"field_key": "email", "field_type": "EMAIL", "label": "Email"}
SYSTEM = [
    {"field_key": "matric", "field_type": "TEXT", "label": "Matric number", "required": True},
    {"field_key": "full_name", "field_type": "TEXT", "label": "Full name", "required": True},
]


def _form(client: TestClient, eid: str, *extra: dict, **settings: object):  # type: ignore[no-untyped-def]
    return client.put(
        f"{ELECTIONS}/{eid}/voter-form",
        json={"title": "NAITS 2026 registration", "fields": [*SYSTEM, *extra], **settings},
    )


def _setup(client: TestClient, **settings: object) -> dict:
    election = ready_election(client)
    response = _form(client, election["id"], LEVEL, PHONE, EMAIL, **settings)
    assert response.status_code == 200, response.text
    open_registration(client, election["id"])
    return election


def test_every_election_has_a_default_form(naits_client: TestClient) -> None:
    eid = create_election(naits_client)["id"]
    form = naits_client.get(f"{ELECTIONS}/{eid}/voter-form").json()
    assert [f["field_key"] for f in form["fields"]] == ["matric", "full_name"]
    assert [f["system_role"] for f in form["fields"]] == ["MATRIC", "FULL_NAME"]
    # Registry mode and an open form from the start: the link works at once.
    assert form["status"] == "OPEN"
    assert form["accepting"] is True


def test_students_can_register_while_election_is_a_draft(
    naits_client: TestClient, client: TestClient
) -> None:
    election = create_election(naits_client)
    assert election["status"] == "DRAFT"
    result = register_student(client, election["slug"], "IFT/23U/1234", "Amina Bello")
    assert result["status"] == "PENDING"


def test_form_builder_validation(naits_client: TestClient) -> None:
    eid = create_election(naits_client)["id"]
    saved = _form(naits_client, eid, LEVEL, PHONE).json()
    phone = next(f for f in saved["fields"] if f["field_key"] == "phone")
    assert phone["is_sensitive"] is True  # default for PHONE

    bad = [
        {"title": "x" * 5, "fields": [SYSTEM[0], LEVEL]},  # full_name removed
        {"title": "Form", "fields": [*SYSTEM, {**LEVEL, "options": []}]},  # no options
        {"title": "Form", "fields": [*SYSTEM, PHONE, PHONE]},  # duplicate keys
    ]
    for body in bad:
        response = naits_client.put(f"{ELECTIONS}/{eid}/voter-form", json=body)
        assert response.status_code == 422, body


def test_registration_requires_open_form_and_registry_mode(
    naits_client: TestClient, client: TestClient
) -> None:
    election = ready_election(naits_client)
    naits_client.post(f"{ELECTIONS}/{election['id']}/voter-form/close")
    response = client.post(
        f"{PUBLIC}/{election['slug']}/registrations",
        json={"answers": {"matric": "IFT/23U/1234", "full_name": "Amina Bello"}},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "REGISTRATION_CLOSED"

    naits_client.patch(f"{ELECTIONS}/{election['id']}", json={"voting_mode": "OPEN"})
    opened = naits_client.post(f"{ELECTIONS}/{election['id']}/voter-form/open")
    assert opened.json()["error"]["code"] == "NOT_REGISTRY_MODE"


def test_register_and_check_status(naits_client: TestClient, client: TestClient) -> None:
    election = _setup(naits_client)
    form = client.get(f"{PUBLIC}/{election['slug']}/registration-form").json()
    assert form["accepting"] is True
    assert [f["field_key"] for f in form["fields"]] == [
        "matric",
        "full_name",
        "level",
        "phone",
        "email",
    ]

    result = register_student(
        client,
        election["slug"],
        " ift/23u/1234 ",
        "  Amina   Bello ",
        level="200",
        phone="0803 123 4567",
        email="Amina@Example.com",
    )
    assert result["status"] == "PENDING"
    assert result["matric"] == "IFT/23U/1234"
    assert result["full_name"] == "Amina Bello"
    code = result["voting_code"]
    assert len(code) == 14 and code[4] == code[9] == "-"

    status = client.post(
        f"{PUBLIC}/{election['slug']}/registrations/status",
        json={"matric": "IFT/23U/1234", "voting_code": code.lower().replace("-", " ")},
    ).json()
    assert status == {
        "status": "PENDING",
        "full_name": "Amina Bello",
        "rejection_reason": None,
        "has_voted": False,
    }
    wrong = client.post(
        f"{PUBLIC}/{election['slug']}/registrations/status",
        json={"matric": "IFT/23U/1234", "voting_code": "AAAA-BBBB-CCCC"},
    )
    assert wrong.status_code == 404

    voters = naits_client.get(f"{ELECTIONS}/{election['id']}/voters").json()["items"]
    assert voters[0]["answers"]["phone"] == "+234" + "*" * 8 + "67"  # masked
    assert voters[0]["answers"]["email"] == "a***@example.com"
    assert voters[0]["answers"]["level"] == "200"
    assert voters[0]["level"] == "200"


def test_registration_validation(naits_client: TestClient, client: TestClient) -> None:
    election = _setup(naits_client)
    url = f"{PUBLIC}/{election['slug']}/registrations"
    cases = [
        ({"matric": "CSC/23U/1234", "full_name": "Visitor", "level": "100"}, "matric"),
        ({"matric": "IFT/23U/1234", "level": "100"}, "full_name"),
        ({"matric": "IFT/23U/1234", "full_name": "A B", "level": "900"}, "level"),
        ({"matric": "IFT/23U/1234", "full_name": "A B", "level": "100", "phone": "12"}, "phone"),
        ({"matric": "IFT/23U/1234", "full_name": "A B", "level": "100", "email": "nope"}, "email"),
        ({"matric": "IFT/23U/1234", "full_name": "A B", "level": "100", "extra": "x"}, "extra"),
    ]
    for answers, bad_field in cases:
        response = client.post(url, json={"answers": answers})
        assert response.status_code == 422, answers
        assert bad_field in response.json()["error"]["details"]["fields"], answers


def test_duplicate_registration_and_reregistration_after_rejection(
    naits_client: TestClient, client: TestClient
) -> None:
    election = _setup(naits_client)
    register_student(client, election["slug"], "IFT/23U/1234", "Impostor", level="100")
    duplicate = client.post(
        f"{PUBLIC}/{election['slug']}/registrations",
        json={"answers": {"matric": "IFT/23U/1234", "full_name": "Amina Bello", "level": "100"}},
    )
    assert duplicate.json()["error"]["code"] == "ALREADY_REGISTERED"

    vid = voter_id(naits_client, election["id"], "IFT/23U/1234")
    rejected = naits_client.post(
        f"{ELECTIONS}/{election['id']}/voters/{vid}/reject",
        json={"reason": "Not the real student (verified in person)"},
    ).json()
    assert rejected["status"] == "REJECTED"
    register_student(client, election["slug"], "IFT/23U/1234", "Amina Bello", level="100")


def test_approval_creates_entitlement_and_rejection_revokes_it(
    naits_client: TestClient, client: TestClient, db: Session
) -> None:
    election = _setup(naits_client)
    register_student(client, election["slug"], "IFT/23U/1234", "Amina Bello", level="100")
    vid = voter_id(naits_client, election["id"], "IFT/23U/1234")

    approved = naits_client.post(f"{ELECTIONS}/{election['id']}/voters/{vid}/approve").json()
    assert approved["status"] == "ELIGIBLE"
    entitlement = db.scalar(select(VotingEntitlement).where(VotingEntitlement.submission_id == vid))
    assert entitlement is not None and entitlement.status == EntitlementStatus.AVAILABLE

    again = naits_client.post(f"{ELECTIONS}/{election['id']}/voters/{vid}/approve")
    assert again.json()["error"]["code"] == "NOT_PENDING"

    naits_client.post(
        f"{ELECTIONS}/{election['id']}/voters/{vid}/reject", json={"reason": "Duplicate record"}
    )
    db.expire_all()
    assert db.get(VotingEntitlement, entitlement.id).status == EntitlementStatus.REVOKED


def test_cannot_reject_someone_who_already_voted(
    naits_client: TestClient, client: TestClient, db: Session
) -> None:
    election = _setup(naits_client, auto_approve=True)
    result = register_student(client, election["slug"], "IFT/23U/1234", "Amina Bello", level="100")
    assert result["status"] == "ELIGIBLE"  # auto-approve
    vid = voter_id(naits_client, election["id"], "IFT/23U/1234")
    db.execute(
        update(VotingEntitlement)
        .where(VotingEntitlement.submission_id == vid)
        .values(status=EntitlementStatus.CONSUMED)
    )
    db.commit()

    response = naits_client.post(
        f"{ELECTIONS}/{election['id']}/voters/{vid}/reject", json={"reason": "Too late now"}
    )
    assert response.json()["error"]["code"] == "ALREADY_VOTED"
    disputed = naits_client.post(
        f"{ELECTIONS}/{election['id']}/voters/{vid}/dispute",
        json={"reason": "Real student says someone else voted"},
    ).json()
    assert disputed["disputed"] is True
    assert disputed["voted"] is True


def test_reissue_code(naits_client: TestClient, client: TestClient, db: Session) -> None:
    election = _setup(naits_client)
    old = register_student(client, election["slug"], "IFT/23U/1234", "Amina Bello", level="100")
    vid = voter_id(naits_client, election["id"], "IFT/23U/1234")
    new = naits_client.post(f"{ELECTIONS}/{election['id']}/voters/{vid}/reissue-code").json()
    url = f"{PUBLIC}/{election['slug']}/registrations/status"
    assert (
        client.post(
            url, json={"matric": "IFT/23U/1234", "voting_code": old["voting_code"]}
        ).status_code
        == 404
    )
    assert (
        client.post(
            url, json={"matric": "IFT/23U/1234", "voting_code": new["voting_code"]}
        ).status_code
        == 200
    )
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "voter.code_reissued"))
    assert entry is not None and entry.meta["reissue_count"] == 1
    # The code itself never reaches the audit log.
    assert new["voting_code"] not in str(entry.meta)


def test_bulk_approve_reports_skips(naits_client: TestClient, client: TestClient) -> None:
    election = _setup(naits_client)
    for n, matric in enumerate(["IFT/23U/2001", "IFT/23U/2002", "IFT/23U/2003"]):
        register_student(client, election["slug"], matric, f"Student {n}", level="100")
    ids = [
        v["id"] for v in naits_client.get(f"{ELECTIONS}/{election['id']}/voters").json()["items"]
    ]
    naits_client.post(f"{ELECTIONS}/{election['id']}/voters/{ids[0]}/approve")
    result = naits_client.post(
        f"{ELECTIONS}/{election['id']}/voters/bulk", json={"action": "approve", "ids": ids}
    ).json()
    assert result["updated"] == 2
    assert len(result["skipped"]) == 1
    summary = naits_client.get(f"{ELECTIONS}/{election['id']}/voters/summary").json()
    assert summary == {
        "total": 3,
        "pending": 0,
        "eligible": 3,
        "rejected": 0,
        "disputed": 0,
        "voted": 0,
        "not_voted": 3,
    }


def test_schema_locks_after_first_registration(
    naits_client: TestClient, client: TestClient
) -> None:
    election = _setup(naits_client)
    register_student(client, election["slug"], "IFT/23U/1234", "Amina Bello", level="100")
    eid = election["id"]
    assert naits_client.get(f"{ELECTIONS}/{eid}/voter-form").json()["locked"] is True

    removed = _form(naits_client, eid, PHONE, EMAIL)  # drops "level"
    assert removed.status_code == 422
    retyped = _form(naits_client, eid, {**LEVEL, "field_type": "RADIO"}, PHONE, EMAIL)
    assert retyped.status_code == 422
    new_required = _form(
        naits_client, eid, LEVEL, PHONE, EMAIL, {**PHONE, "field_key": "alt", "required": True}
    )
    assert new_required.status_code == 422
    relabelled = _form(
        naits_client, eid, {**LEVEL, "label": "Current level"}, PHONE, EMAIL,
        {"field_key": "hostel", "field_type": "TEXT", "label": "Hostel"},
    )  # fmt: skip
    assert relabelled.status_code == 200, relabelled.text


def test_registry_freezes_when_voting_opens(naits_client: TestClient, client: TestClient) -> None:
    election = _setup(naits_client)
    eid = election["id"]
    register_student(client, election["slug"], "IFT/23U/2001", "Pending Student", level="100")
    register_student(client, election["slug"], "IFT/23U/2002", "Eligible Student", level="100")
    eligible = voter_id(naits_client, eid, "IFT/23U/2002")
    naits_client.post(f"{ELECTIONS}/{eid}/voters/{eligible}/approve")

    naits_client.post(f"{ELECTIONS}/{eid}/schedule")
    opened = naits_client.post(f"{ELECTIONS}/{eid}/open").json()
    assert opened["status"] == "OPEN"
    assert naits_client.get(f"{ELECTIONS}/{eid}/voter-form").json()["status"] == "CLOSED"

    late = client.post(
        f"{PUBLIC}/{election['slug']}/registrations",
        json={"answers": {"matric": "IFT/23U/2003", "full_name": "Late", "level": "100"}},
    )
    assert late.json()["error"]["code"] == "REGISTRATION_CLOSED"
    reopen = naits_client.post(f"{ELECTIONS}/{eid}/voter-form/open")
    assert reopen.json()["error"]["code"] == "REGISTRY_FROZEN"

    pending = voter_id(naits_client, eid, "IFT/23U/2001")
    approve = naits_client.post(f"{ELECTIONS}/{eid}/voters/{pending}/approve")
    assert approve.json()["error"]["code"] == "REGISTRY_FROZEN"
    # Revoking an unused entitlement is still allowed during voting.
    revoke = naits_client.post(
        f"{ELECTIONS}/{eid}/voters/{eligible}/reject", json={"reason": "Graduated last session"}
    )
    assert revoke.status_code == 200


def test_mode_and_deletion_locked_after_registrations(
    naits_client: TestClient, client: TestClient
) -> None:
    election = _setup(naits_client)
    register_student(client, election["slug"], "IFT/23U/1234", "Amina Bello", level="100")
    eid = election["id"]
    mode = naits_client.patch(f"{ELECTIONS}/{eid}", json={"voting_mode": "OPEN"})
    assert mode.json()["error"]["code"] == "MODE_LOCKED"
    delete = naits_client.delete(f"{ELECTIONS}/{eid}")
    assert delete.json()["error"]["code"] == "ELECTION_HAS_REGISTRATIONS"


def test_registration_window_readiness(naits_client: TestClient) -> None:
    election = ready_election(naits_client)
    eid = election["id"]
    response = _form(naits_client, eid, closes_at=iso_in(days=2))
    assert response.json()["error"]["code"] == "INVALID_WINDOW"  # closes after voting opens


def test_export_is_audited_and_formula_safe(
    naits_client: TestClient, client: TestClient, db: Session
) -> None:
    election = _setup(naits_client)
    register_student(
        client,
        election["slug"],
        "IFT/23U/1234",
        "=HYPERLINK(evil)",
        level="100",
        phone="08031234567",
    )
    response = naits_client.get(f"{ELECTIONS}/{election['id']}/voters/export")
    assert response.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(response.text)))
    assert rows[0][:2] == ["matric", "full_name"]
    assert "Phone" not in rows[0]  # sensitive columns excluded by default
    assert rows[1][1] == "'=HYPERLINK(evil)"

    full = naits_client.get(
        f"{ELECTIONS}/{election['id']}/voters/export", params={"include_sensitive": "true"}
    )
    assert "+2348031234567" in full.text
    exports = db.scalars(select(AuditLog.meta).where(AuditLog.action == "voter.exported")).all()
    assert [e["include_sensitive"] for e in exports] == [False, True]


def test_reveal_is_audited_and_admin_read_only(
    naits_client: TestClient, admin_client: TestClient, client: TestClient, db: Session
) -> None:
    election = _setup(naits_client)
    register_student(
        client, election["slug"], "IFT/23U/1234", "Amina Bello", level="100", phone="08031234567"
    )
    vid = voter_id(naits_client, election["id"], "IFT/23U/1234")
    revealed = admin_client.post(
        f"/api/v1/admin/elections/{election['id']}/voters/{vid}/reveal"
    ).json()
    assert revealed["answers"]["phone"] == "+2348031234567"
    listing = admin_client.get(f"/api/v1/admin/elections/{election['id']}/voters").json()
    assert listing["total"] == 1
    # The admin cannot review voters (no such route for the admin).
    assert (
        admin_client.post(f"{ELECTIONS}/{election['id']}/voters/{vid}/approve").status_code == 403
    )
    assert (
        db.scalar(text("SELECT count(*) FROM audit_logs WHERE action = 'voter.contact_revealed'"))
        == 1
    )


def test_registration_rate_limited_per_matric(naits_client: TestClient, client: TestClient) -> None:
    election = _setup(naits_client)
    url = f"{PUBLIC}/{election['slug']}/registrations"
    body = {"answers": {"matric": "IFT/23U/1234", "full_name": "Amina Bello", "level": "100"}}
    statuses = [client.post(url, json=body).status_code for _ in range(7)]
    assert statuses[0] == 201
    assert statuses[-1] == 429


def test_entitlements_cannot_be_deleted_by_app_role(db: Session) -> None:
    allowed = db.scalar(
        text("SELECT has_table_privilege('mv_app', 'voting_entitlements', 'DELETE')")
    )
    assert allowed is False
