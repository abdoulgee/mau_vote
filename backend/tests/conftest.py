"""Test fixtures.

Tests run against a real PostgreSQL (locks, partial indexes, triggers and
grants all matter). Point MV_TEST_DATABASE_URL at a disposable database; its
public schema is dropped and rebuilt from the migrations at session start.
"""

import os
from collections.abc import Iterator
from dataclasses import dataclass

import pytest

TEST_DATABASE_URL = os.environ.get(
    "MV_TEST_DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5433/mauvote_test"
)
APP_ORIGIN = "http://testserver"

os.environ.update(
    {
        "MV_ENV": "test",
        "MV_DATABASE_URL": TEST_DATABASE_URL,
        "MV_MIGRATION_DATABASE_URL": TEST_DATABASE_URL,
        "MV_APP_ORIGIN": APP_ORIGIN,
        "MV_CSRF_SECRET": "test-csrf-secret-test-csrf-secret-0123456789",
        "MV_COOKIE_SECURE": "false",
        "MV_ARGON2_TIME_COST": "1",
        "MV_ARGON2_MEMORY_KIB": "1024",
        "MV_ARGON2_PARALLELISM": "1",
        # Empty (not unset) so a developer's backend/.env cannot switch tests to Redis.
        "MV_REDIS_URL": "",
    }
)

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.db import new_session  # noqa: E402
from app.core.rate_limit import MemoryRateLimiter, get_rate_limiter  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.core.voter_sessions import (  # noqa: E402
    MemoryVoterSessionStore,
    get_voter_session_store,
)
from app.main import create_app  # noqa: E402
from app.modules.users.models import User, UserRole  # noqa: E402

TABLES = ", ".join(
    [
        "system_settings",
        "audit_logs",
        "result_entries",
        "election_results",
        "ballot_choices",
        "ballots",
        "vote_rejection_events",
        "turnout_snapshots",
        "voting_entitlements",
        "voter_submissions",
        "voter_form_fields",
        "voter_forms",
        "candidates",
        "positions",
        "elections",
        "password_reset_tokens",
        "sessions",
        "users",
        "departments",
    ]
)
ADMIN_PASSWORD = "correct horse battery staple"
ELCOM_PASSWORD = "orange elcom strong passphrase"


@pytest.fixture(scope="session", autouse=True)
def _migrated_database() -> Iterator[None]:
    engine = create_engine(TEST_DATABASE_URL, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
        conn.execute(
            text(
                "DROP TYPE IF EXISTS user_role, audit_actor_type, election_status, voting_mode,"
                " unopposed_rule CASCADE"
            )
        )
        conn.execute(
            text(
                "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mv_app')"
                " THEN CREATE ROLE mv_app NOLOGIN; END IF; END $$"
            )
        )
    engine.dispose()

    config = Config("alembic.ini")
    config.attributes["configure_logging"] = False
    command.upgrade(config, "head")
    yield


@pytest.fixture(autouse=True)
def _clean_state() -> Iterator[None]:
    with new_session() as db:
        db.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
        db.commit()
    limiter = get_rate_limiter()
    assert isinstance(limiter, MemoryRateLimiter)
    limiter.clear()
    store = get_voter_session_store()
    assert isinstance(store, MemoryVoterSessionStore)
    store.clear()
    yield


@pytest.fixture
def db() -> Iterator[Session]:
    with new_session() as session:
        yield session


@pytest.fixture
def app():  # type: ignore[no-untyped-def]
    return create_app()


@pytest.fixture
def client(app) -> Iterator[TestClient]:  # type: ignore[no-untyped-def]
    with TestClient(app, base_url=APP_ORIGIN) as c:
        yield c


@pytest.fixture
def make_client(app):  # type: ignore[no-untyped-def]
    """Independent browsers (separate cookie jars)."""
    clients: list[TestClient] = []

    def factory() -> TestClient:
        c = TestClient(app, base_url=APP_ORIGIN)
        clients.append(c)
        return c

    yield factory
    for c in clients:
        c.close()


def login(client: TestClient, username: str, password: str) -> TestClient:
    response = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    # The browser frontend copies the readable CSRF cookie into this header.
    client.headers["X-CSRF-Token"] = client.cookies["mv_csrf"]
    return client


@pytest.fixture
def admin_user(db: Session) -> User:
    user = User(
        username="admin", password_hash=hash_password(ADMIN_PASSWORD), role=UserRole.SYSTEM_ADMIN
    )
    db.add(user)
    db.commit()
    return user


@pytest.fixture
def admin_client(make_client, admin_user: User) -> TestClient:  # type: ignore[no-untyped-def]
    return login(make_client(), "admin", ADMIN_PASSWORD)


@dataclass
class DepartmentFixture:
    id: str
    code: str
    username: str
    setup_link: str
    password: str


def create_department(
    admin_client: TestClient,
    *,
    name: str,
    code: str,
    management_name: str,
    username: str,
) -> DepartmentFixture:
    response = admin_client.post(
        "/api/v1/admin/departments",
        json={"name": name, "code": code, "management_name": management_name, "username": username},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return DepartmentFixture(
        id=body["department"]["id"],
        code=body["department"]["code"],
        username=username,
        setup_link=body["setup_link"]["link"],
        password="",
    )


def token_from_link(link: str) -> str:
    return link.rsplit("/", 1)[1]


def activate_department(client: TestClient, dept: DepartmentFixture, password: str) -> None:
    response = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token_from_link(dept.setup_link), "new_password": password},
    )
    assert response.status_code == 204, response.text
    dept.password = password


@pytest.fixture
def ift(admin_client: TestClient, make_client) -> DepartmentFixture:  # type: ignore[no-untyped-def]
    dept = create_department(
        admin_client,
        name="Information Technology",
        code="IFT",
        management_name="NAITS",
        username="NAITS",
    )
    activate_department(make_client(), dept, ELCOM_PASSWORD)
    return dept


@pytest.fixture
def csc(admin_client: TestClient, make_client) -> DepartmentFixture:  # type: ignore[no-untyped-def]
    dept = create_department(
        admin_client, name="Computer Science", code="CSC", management_name="NACOS", username="NACOS"
    )
    activate_department(make_client(), dept, "blue elcom strong passphrase")
    return dept


@pytest.fixture
def naits_client(make_client, ift: DepartmentFixture) -> TestClient:  # type: ignore[no-untyped-def]
    return login(make_client(), ift.username, ift.password)


@pytest.fixture
def nacos_client(make_client, csc: DepartmentFixture) -> TestClient:  # type: ignore[no-untyped-def]
    return login(make_client(), csc.username, csc.password)


@pytest.fixture(autouse=True)
def _media_root(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "media_root", tmp_path / "media")


# ---------------------------------------------------------------------------
# Election helpers
# ---------------------------------------------------------------------------

ELECTIONS = "/api/v1/elcom/elections"


def iso_in(**delta: float) -> str:
    from datetime import UTC, datetime, timedelta

    return (datetime.now(UTC) + timedelta(**delta)).isoformat()


def create_election(client: TestClient, title: str = "NAITS General Election 2026") -> dict:
    response = client.post(ELECTIONS, json={"title": title, "year": 2026})
    assert response.status_code == 201, response.text
    return response.json()


def add_position(client: TestClient, election_id: str, title: str, **extra: object) -> dict:
    response = client.post(f"{ELECTIONS}/{election_id}/positions", json={"title": title, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def add_candidate(
    client: TestClient, election_id: str, position_id: str, name: str, **extra: object
) -> dict:
    response = client.post(
        f"{ELECTIONS}/{election_id}/candidates",
        json={"position_id": position_id, "full_name": name, **extra},
    )
    assert response.status_code == 201, response.text
    return response.json()


def ready_election(client: TestClient, title: str = "NAITS General Election 2026") -> dict:
    """A DRAFT election that passes every readiness check."""
    election = create_election(client, title)
    eid = election["id"]
    president = add_position(client, eid, "President")
    add_candidate(client, eid, president["id"], "Amina Bello")
    add_candidate(client, eid, president["id"], "Chinedu Okafor")
    pro = add_position(client, eid, "PRO")
    add_candidate(client, eid, pro["id"], "Fatima Musa")  # unopposed: YES/NO vote
    response = client.patch(
        f"{ELECTIONS}/{eid}",
        json={"voting_mode": "REGISTRY", "opens_at": iso_in(hours=1), "closes_at": iso_in(hours=9)},
    )
    assert response.status_code == 200, response.text
    return response.json()


# ---------------------------------------------------------------------------
# Voter registry helpers
# ---------------------------------------------------------------------------


def open_registration(client: TestClient, election_id: str) -> dict:
    response = client.post(f"{ELECTIONS}/{election_id}/voter-form/open")
    assert response.status_code == 200, response.text
    return response.json()


def register_student(
    public: TestClient, slug: str, matric: str, name: str, **answers: object
) -> dict:
    response = public.post(
        f"/api/v1/public/elections/{slug}/registrations",
        json={"answers": {"matric": matric, "full_name": name, **answers}},
    )
    assert response.status_code == 201, response.text
    return response.json()


def voter_id(client: TestClient, election_id: str, matric: str) -> str:
    voters = client.get(f"{ELECTIONS}/{election_id}/voters", params={"q": matric}).json()
    return voters["items"][0]["id"]


# ---------------------------------------------------------------------------
# Voting helpers
# ---------------------------------------------------------------------------

STUDENTS = [
    ("IFT/23U/2001", "Amina Bello"),
    ("IFT/23U/2002", "Chinedu Okafor"),
    ("IFT/23U/2003", "Fatima Musa"),
]


def scheduled_registry_election(
    naits: TestClient, public: TestClient
) -> tuple[dict, dict[str, str]]:
    """A SCHEDULED registry election (opens in an hour) with three approved voters."""
    election = ready_election(naits)
    eid = election["id"]
    response = naits.put(
        f"{ELECTIONS}/{eid}/voter-form",
        json={
            "title": "Registration",
            "auto_approve": True,
            "fields": [
                {"field_key": "matric", "field_type": "TEXT", "label": "Matric", "required": True},
                {"field_key": "full_name", "field_type": "TEXT", "label": "Name", "required": True},
            ],
        },
    )
    assert response.status_code == 200, response.text
    open_registration(naits, eid)
    codes = {
        m: register_student(public, election["slug"], m, n)["voting_code"] for m, n in STUDENTS
    }
    scheduled = naits.post(f"{ELECTIONS}/{eid}/schedule")
    assert scheduled.status_code == 200, scheduled.text
    return scheduled.json(), codes


def open_registry_election(naits: TestClient, public: TestClient) -> tuple[dict, dict[str, str]]:
    """An OPEN registry election with three approved voters; returns (election, codes)."""
    election, codes = scheduled_registry_election(naits, public)
    opened = naits.post(f"{ELECTIONS}/{election['id']}/open")
    assert opened.status_code == 200, opened.text
    return opened.json(), codes


def open_mode_election(naits: TestClient) -> dict:
    election = ready_election(naits)
    eid = election["id"]
    naits.patch(f"{ELECTIONS}/{eid}", json={"voting_mode": "OPEN"})
    naits.post(f"{ELECTIONS}/{eid}/acknowledge-open-mode")
    assert naits.post(f"{ELECTIONS}/{eid}/schedule").status_code == 200
    return naits.post(f"{ELECTIONS}/{eid}/open").json()


def full_ballot(ballot: dict, *, president: int = 0, pro: str = "YES") -> dict:
    """A valid selection for the ready_election ballot (President + unopposed PRO)."""
    president_pos, pro_pos = ballot["positions"]
    return {
        "selections": [
            {
                "position_id": president_pos["id"],
                "candidate_ids": [president_pos["candidates"][president]["id"]],
            },
            {"position_id": pro_pos["id"], "decision": pro},
        ]
    }
