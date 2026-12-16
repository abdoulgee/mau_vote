"""The university profile on the home page, editable by the System Admin."""

import io

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.audit.models import AuditLog

PUBLIC = "/api/v1/public/university"
ADMIN = "/api/v1/admin/university"


def _png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 50), "navy").save(buffer, format="PNG")
    return buffer.getvalue()


def _editable(profile: dict) -> dict:
    """The GET response turned into a PUT body."""
    body = {k: v for k, v in profile.items() if k != "people"}
    body["people"] = [{k: p[k] for k in ("id", "name", "role", "group")} for p in profile["people"]]
    return body


def test_public_profile_has_built_in_defaults(client: TestClient) -> None:
    body = client.get(PUBLIC).json()
    assert body["name"] == "Modibbo Adama University, Yola"
    vc = [p for p in body["people"] if p["group"] == "vice_chancellor"]
    assert len(vc) == 1 and vc[0]["photo_url"] == "/university/vc.jpg"


def test_admin_replaces_an_officer_and_it_is_public_and_audited(
    admin_client: TestClient, client: TestClient, db: Session
) -> None:
    body = _editable(admin_client.get(ADMIN).json())
    registrar = next(p for p in body["people"] if p["role"] == "Registrar")
    registrar["name"] = "Dr. New Registrar"
    body["people"].append({"name": "Prof. New Dean", "role": "Dean", "group": "principal_officer"})

    saved = admin_client.put(ADMIN, json=body)
    assert saved.status_code == 200, saved.text
    people = saved.json()["people"]
    kept = next(p for p in people if p["id"] == registrar["id"])
    # Same id, so the existing portrait stays with the post.
    assert kept["name"] == "Dr. New Registrar" and kept["photo_url"] == "/university/registrar.jpg"
    dean = next(p for p in people if p["role"] == "Dean")
    assert dean["id"] and dean["photo_url"] is None

    assert any(p["name"] == "Dr. New Registrar" for p in client.get(PUBLIC).json()["people"])
    assert db.scalar(select(AuditLog).where(AuditLog.action == "university.updated")) is not None


def test_portrait_upload_replace_and_remove(admin_client: TestClient) -> None:
    vc = next(p for p in admin_client.get(ADMIN).json()["people"] if p["id"] == "vc")
    url = f"{ADMIN}/people/{vc['id']}/photo"

    first = admin_client.put(url, files={"photo": ("vc.png", _png(), "image/png")})
    assert first.status_code == 200, first.text
    photo = next(p for p in first.json()["people"] if p["id"] == "vc")["photo_url"]
    assert photo.startswith("/media/university/") and photo.endswith(".webp")
    stored = get_settings().media_root / photo.removeprefix("/media/")
    assert stored.exists()

    second = admin_client.put(url, files={"photo": ("vc.png", _png(), "image/png")})
    assert not stored.exists()  # the replaced upload is deleted
    newer = next(p for p in second.json()["people"] if p["id"] == "vc")["photo_url"]

    removed = admin_client.delete(url).json()
    assert next(p for p in removed["people"] if p["id"] == "vc")["photo_url"] is None
    assert not (get_settings().media_root / newer.removeprefix("/media/")).exists()


def test_removing_a_person_deletes_their_uploaded_photo(admin_client: TestClient) -> None:
    admin_client.put(
        f"{ADMIN}/people/bursar/photo", files={"photo": ("b.png", _png(), "image/png")}
    )
    profile = admin_client.get(ADMIN).json()
    photo = next(p for p in profile["people"] if p["id"] == "bursar")["photo_url"]
    body = _editable(profile)
    body["people"] = [p for p in body["people"] if p["id"] != "bursar"]

    assert admin_client.put(ADMIN, json=body).status_code == 200
    assert not (get_settings().media_root / photo.removeprefix("/media/")).exists()


def test_validation(admin_client: TestClient) -> None:
    body = _editable(admin_client.get(ADMIN).json())
    two_vcs = {
        **body,
        "people": body["people"] + [{"name": "X", "role": "VC", "group": "vice_chancellor"}],
    }
    assert (
        admin_client.put(ADMIN, json=two_vcs).json()["error"]["code"] == "TOO_MANY_VICE_CHANCELLORS"
    )
    assert (
        admin_client.put(ADMIN, json={**body, "website": "javascript:alert(1)"}).status_code == 422
    )
    smuggled = {
        **body,
        "people": [{**body["people"][0], "photo_url": "https://evil.example/x.png"}],
    }
    assert admin_client.put(ADMIN, json=smuggled).status_code == 422
    assert (
        admin_client.put(
            f"{ADMIN}/people/nobody/photo", files={"photo": ("x.png", _png(), "image/png")}
        ).status_code
        == 404
    )


def test_elcom_cannot_edit(naits_client: TestClient) -> None:
    assert naits_client.get(ADMIN).status_code == 403
