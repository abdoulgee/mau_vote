"""Positions and candidates."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from tests.conftest import ELECTIONS, add_candidate, add_position, create_election, ready_election


def _png(size: tuple[int, int] = (1200, 900)) -> bytes:
    buffer = io.BytesIO()
    image = Image.new("RGB", size, (10, 120, 80))
    exif = Image.Exif()
    exif[0x010F] = "SecretCameraMaker"
    image.save(buffer, format="JPEG", exif=exif)
    return buffer.getvalue()


def test_position_crud_and_order(naits_client: TestClient) -> None:
    eid = create_election(naits_client)["id"]
    president = add_position(naits_client, eid, "President")
    vp = add_position(naits_client, eid, "Vice President", max_selections=1, allow_abstain=False)
    assert (president["display_order"], vp["display_order"]) == (0, 1)
    assert vp["allow_abstain"] is False
    assert vp["unopposed_rule"] == "YES_NO"

    dup = naits_client.post(f"{ELECTIONS}/{eid}/positions", json={"title": "president"})
    assert dup.status_code == 409

    reordered = naits_client.post(
        f"{ELECTIONS}/{eid}/positions/reorder", json={"ordered_ids": [vp["id"], president["id"]]}
    ).json()
    assert [p["title"] for p in reordered] == ["Vice President", "President"]
    bad = naits_client.post(
        f"{ELECTIONS}/{eid}/positions/reorder", json={"ordered_ids": [vp["id"]]}
    )
    assert bad.status_code == 422

    renamed = naits_client.patch(
        f"{ELECTIONS}/{eid}/positions/{vp['id']}", json={"title": "Vice-President"}
    )
    assert renamed.json()["title"] == "Vice-President"
    assert naits_client.delete(f"{ELECTIONS}/{eid}/positions/{vp['id']}").status_code == 204


def test_cannot_delete_position_with_candidates(naits_client: TestClient) -> None:
    eid = create_election(naits_client)["id"]
    position = add_position(naits_client, eid, "President")
    add_candidate(naits_client, eid, position["id"], "Amina Bello")
    response = naits_client.delete(f"{ELECTIONS}/{eid}/positions/{position['id']}")
    assert response.json()["error"]["code"] == "POSITION_HAS_CANDIDATES"


def test_copy_positions_from_previous_election(
    naits_client: TestClient, nacos_client: TestClient
) -> None:
    old = ready_election(naits_client, "NAITS 2025")
    new = create_election(naits_client, "NAITS 2026")
    add_position(naits_client, new["id"], "President")
    copied = naits_client.post(f"{ELECTIONS}/{new['id']}/positions/copy-from/{old['id']}").json()
    assert [p["title"] for p in copied] == ["President", "PRO"]
    assert all(p["candidates"] == [] for p in copied)

    foreign = create_election(nacos_client, "NACOS 2025")
    response = naits_client.post(f"{ELECTIONS}/{new['id']}/positions/copy-from/{foreign['id']}")
    assert response.status_code == 404


def test_candidate_matric_rules(naits_client: TestClient) -> None:
    eid = create_election(naits_client)["id"]
    president = add_position(naits_client, eid, "President")
    pro = add_position(naits_client, eid, "PRO")
    created = add_candidate(
        naits_client, eid, president["id"], "Amina Bello", matric=" ift/23u/2032 ", level="300"
    )
    assert created["matric"] == "IFT/23U/2032"

    wrong_dept = naits_client.post(
        f"{ELECTIONS}/{eid}/candidates",
        json={"position_id": pro["id"], "full_name": "Visitor", "matric": "CSC/23U/1111"},
    )
    assert wrong_dept.json()["error"]["code"] == "WRONG_DEPARTMENT"

    twice = naits_client.post(
        f"{ELECTIONS}/{eid}/candidates",
        json={"position_id": pro["id"], "full_name": "Amina Again", "matric": "IFT/23U/2032"},
    )
    assert twice.json()["error"]["code"] == "CANDIDATE_MATRIC_TAKEN"


def test_candidate_must_use_a_position_of_the_same_election(naits_client: TestClient) -> None:
    first = create_election(naits_client, "First")
    second = create_election(naits_client, "Second")
    other_position = add_position(naits_client, second["id"], "President")
    response = naits_client.post(
        f"{ELECTIONS}/{first['id']}/candidates",
        json={"position_id": other_position["id"], "full_name": "Misplaced"},
    )
    assert response.status_code == 404


def test_database_rejects_cross_election_candidate(naits_client: TestClient, db: Session) -> None:
    first = create_election(naits_client, "First")
    second = create_election(naits_client, "Second")
    position = add_position(naits_client, second["id"], "President")
    with pytest.raises(IntegrityError):
        db.execute(
            text(
                "INSERT INTO candidates (election_id, position_id, full_name)"
                " VALUES (:e, :p, 'Bypass')"
            ),
            {"e": first["id"], "p": position["id"]},
        )
    db.rollback()


def test_move_candidate_between_positions(naits_client: TestClient) -> None:
    eid = create_election(naits_client)["id"]
    president = add_position(naits_client, eid, "President")
    vp = add_position(naits_client, eid, "Vice President")
    candidate = add_candidate(naits_client, eid, president["id"], "Amina Bello")
    moved = naits_client.patch(
        f"{ELECTIONS}/{eid}/candidates/{candidate['id']}", json={"position_id": vp["id"]}
    ).json()
    assert moved["position_id"] == vp["id"]


def test_photo_is_reencoded_resized_and_stripped(naits_client: TestClient) -> None:
    eid = create_election(naits_client)["id"]
    position = add_position(naits_client, eid, "President")
    candidate = add_candidate(naits_client, eid, position["id"], "Amina Bello")
    url = f"{ELECTIONS}/{eid}/candidates/{candidate['id']}/photo"

    response = naits_client.put(url, files={"photo": ("me.jpg", _png(), "image/jpeg")})
    assert response.status_code == 200, response.text
    photo_url = response.json()["photo_url"]
    assert photo_url.startswith("/media/candidates/") and photo_url.endswith(".webp")

    stored = get_settings().media_root / photo_url.removeprefix("/media/")
    with Image.open(stored) as image:
        assert image.format == "WEBP"
        assert max(image.size) == 800
        assert not image.getexif()
    assert naits_client.get(photo_url).status_code == 200  # served in development

    replaced = naits_client.put(url, files={"photo": ("me.jpg", _png((300, 300)), "image/jpeg")})
    assert not stored.exists()  # old file removed
    removed = naits_client.delete(url).json()
    assert removed["photo_url"] is None
    assert not (
        get_settings().media_root / replaced.json()["photo_url"].removeprefix("/media/")
    ).exists()


def test_photo_rejects_non_images_and_oversize(naits_client: TestClient) -> None:
    eid = create_election(naits_client)["id"]
    position = add_position(naits_client, eid, "President")
    candidate = add_candidate(naits_client, eid, position["id"], "Amina Bello")
    url = f"{ELECTIONS}/{eid}/candidates/{candidate['id']}/photo"

    fake = naits_client.put(
        url, files={"photo": ("x.png", b"<script>alert(1)</script>", "image/png")}
    )
    assert fake.status_code == 422
    huge = naits_client.put(
        url, files={"photo": ("x.jpg", b"\xff" * (2 * 1024 * 1024 + 10), "image/jpeg")}
    )
    assert huge.status_code == 413


def test_ballot_is_frozen_once_scheduled(naits_client: TestClient, db: Session) -> None:
    election = ready_election(naits_client)
    eid = election["id"]
    assert naits_client.post(f"{ELECTIONS}/{eid}/schedule").status_code == 200
    position = election["positions"][0]
    candidate = position["candidates"][0]

    attempts = [
        naits_client.post(f"{ELECTIONS}/{eid}/positions", json={"title": "Treasurer"}),
        naits_client.patch(f"{ELECTIONS}/{eid}/positions/{position['id']}", json={"title": "XX"}),
        naits_client.post(
            f"{ELECTIONS}/{eid}/candidates",
            json={"position_id": position["id"], "full_name": "Late Entry"},
        ),
        naits_client.delete(f"{ELECTIONS}/{eid}/candidates/{candidate['id']}"),
        naits_client.patch(f"{ELECTIONS}/{eid}", json={"title": "Renamed"}),
        naits_client.delete(f"{ELECTIONS}/{eid}"),
    ]
    assert [r.status_code for r in attempts] == [409] * len(attempts)
    assert {r.json()["error"]["code"] for r in attempts} == {"ELECTION_LOCKED"}

    # Defense in depth: the database trigger refuses too.
    with pytest.raises(DBAPIError, match="ballot is frozen"):
        db.execute(
            text("UPDATE candidates SET full_name = 'Tampered' WHERE id = :id"),
            {"id": candidate["id"]},
        )
    db.rollback()
