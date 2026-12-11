from fastapi.testclient import TestClient

from tests.conftest import ELECTIONS, create_election, ready_election


def test_drafts_are_not_public(naits_client: TestClient, client: TestClient) -> None:
    draft = create_election(naits_client)
    assert client.get("/api/v1/public/elections").json() == []
    assert client.get(f"/api/v1/public/elections/{draft['slug']}").status_code == 404


def test_scheduled_election_is_public_without_private_fields(
    naits_client: TestClient, client: TestClient
) -> None:
    election = ready_election(naits_client)
    eid = election["id"]
    president = election["positions"][0]
    naits_client.patch(
        f"{ELECTIONS}/{eid}/candidates/{president['candidates'][0]['id']}",
        json={"matric": "IFT/23U/1234"},
    )
    naits_client.post(f"{ELECTIONS}/{eid}/schedule")

    listing = client.get("/api/v1/public/elections").json()
    assert [e["slug"] for e in listing] == [election["slug"]]
    assert listing[0]["management_name"] == "NAITS"

    body = client.get(f"/api/v1/public/elections/{election['slug']}").json()
    assert body["status"] == "SCHEDULED"
    assert [p["title"] for p in body["positions"]] == ["President", "PRO"]
    text = str(body)
    for private in ("IFT/23U/1234", "matric", "department_id", "version", "accepted_codes"):
        assert private not in text, private


def test_unknown_slug_is_404(client: TestClient) -> None:
    assert client.get("/api/v1/public/elections/ift-2026-nothere").status_code == 404
