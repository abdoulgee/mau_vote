from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import config
from app.core.config import Settings
from app.modules.audit.models import AuditLog
from app.modules.users.models import User, UserSession
from tests.conftest import ADMIN_PASSWORD, login

LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"


def test_login_sets_cookies_and_me_works(client: TestClient, admin_user: User) -> None:
    response = client.post(LOGIN, json={"username": "admin", "password": ADMIN_PASSWORD})
    assert response.status_code == 200
    assert response.json()["role"] == "SYSTEM_ADMIN"
    set_cookie = response.headers.get_list("set-cookie")
    session_cookie = next(c for c in set_cookie if c.startswith("mv_session="))
    assert "HttpOnly" in session_cookie
    assert "SameSite=strict" in session_cookie
    csrf_cookie = next(c for c in set_cookie if c.startswith("mv_csrf="))
    assert "HttpOnly" not in csrf_cookie

    me = client.get(ME)
    assert me.status_code == 200
    assert me.json()["username"] == "admin"
    assert me.json()["department"] is None


def test_username_is_case_insensitive(client: TestClient, admin_user: User) -> None:
    response = client.post(LOGIN, json={"username": "ADMIN", "password": ADMIN_PASSWORD})
    assert response.status_code == 200


def test_wrong_password_and_unknown_user_look_identical(
    client: TestClient, admin_user: User
) -> None:
    wrong = client.post(LOGIN, json={"username": "admin", "password": "nope"})
    unknown = client.post(LOGIN, json={"username": "ghost", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert "mv_session" not in client.cookies


def test_lockout_after_repeated_failures(client: TestClient, admin_user: User, db: Session) -> None:
    for _ in range(5):
        assert client.post(LOGIN, json={"username": "admin", "password": "x"}).status_code == 401
    locked = client.post(LOGIN, json={"username": "admin", "password": ADMIN_PASSWORD})
    assert locked.status_code == 423
    assert locked.json()["error"]["code"] == "ACCOUNT_LOCKED"

    failures = db.scalars(select(AuditLog).where(AuditLog.action == "auth.login_failed")).all()
    assert len(failures) == 5
    assert failures[-1].meta == {"consecutive_failures": 5, "locked": True}


def test_validation_errors_never_echo_input(client: TestClient) -> None:
    response = client.post(LOGIN, json={"username": "admin", "password": "secret", "x": 1})
    assert response.status_code == 422
    assert "secret" not in response.text


def test_unauthenticated_requests_are_rejected(client: TestClient) -> None:
    response = client.get(ME)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"


def test_state_change_without_csrf_token_is_rejected(admin_client: TestClient) -> None:
    del admin_client.headers["X-CSRF-Token"]
    response = admin_client.post("/api/v1/auth/logout")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_csrf_token_from_another_session_is_rejected(
    admin_client: TestClient, make_client, admin_user: User
) -> None:
    other = login(make_client(), "admin", ADMIN_PASSWORD)
    admin_client.headers["X-CSRF-Token"] = other.headers["X-CSRF-Token"]
    assert admin_client.post("/api/v1/auth/logout").status_code == 403


def test_cross_origin_post_is_rejected(client: TestClient, admin_user: User) -> None:
    response = client.post(
        LOGIN,
        json={"username": "admin", "password": ADMIN_PASSWORD},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "BAD_ORIGIN"


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "database_url": "postgresql+psycopg://x/y",
        "csrf_secret": "x" * 40,
        "app_origin": "http://localhost:3000",
    }
    return Settings(**{**base, **overrides})  # type: ignore[arg-type]


def test_development_also_accepts_this_machines_lan_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A phone on the same Wi-Fi opens http://<laptop IP>:3000 instead of localhost.
    monkeypatch.setattr(config, "_own_ipv4_addresses", lambda: {"192.168.1.20"})
    dev = _settings(env="development", extra_origins="https://alias.example, https://two.example/")
    assert dev.allowed_origins == {
        "http://localhost:3000",
        "http://192.168.1.20:3000",
        "https://alias.example",
        "https://two.example",
    }
    # Other hosts on the network, or other ports, are still refused.
    assert "http://192.168.1.21:3000" not in dev.allowed_origins
    assert "http://192.168.1.20:8080" not in dev.allowed_origins


def test_lan_address_is_never_added_outside_development(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "_own_ipv4_addresses", lambda: {"192.168.1.20"})
    assert _settings(env="test").allowed_origins == {"http://localhost:3000"}


def test_production_requires_https_extra_origins() -> None:
    with pytest.raises(ValidationError, match="MV_EXTRA_ORIGINS"):
        _settings(
            env="production",
            app_origin="https://vote.example",
            extra_origins="http://insecure.example",
            redis_url="redis://r",
            cookie_secure=True,
            voting_code_pepper="p" * 40,
            data_encryption_key="k" * 40,
        )


def test_logout_revokes_session(admin_client: TestClient) -> None:
    token = admin_client.cookies["mv_session"]
    assert admin_client.post("/api/v1/auth/logout").status_code == 204
    admin_client.cookies.set("mv_session", token)
    assert admin_client.get(ME).status_code == 401


def test_idle_session_expires(admin_client: TestClient, db: Session) -> None:
    db.execute(update(UserSession).values(last_seen_at=datetime.now(UTC) - timedelta(hours=1)))
    db.commit()
    response = admin_client.get(ME)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "SESSION_EXPIRED"


def test_absolute_session_expiry(admin_client: TestClient, db: Session) -> None:
    db.execute(update(UserSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    assert admin_client.get(ME).status_code == 401


def test_change_password_revokes_other_sessions(
    admin_client: TestClient, make_client, admin_user: User
) -> None:
    other = login(make_client(), "admin", ADMIN_PASSWORD)
    new_password = "a completely new passphrase"
    response = admin_client.post(
        "/api/v1/auth/change-password",
        json={"current_password": ADMIN_PASSWORD, "new_password": new_password},
    )
    assert response.status_code == 204
    assert admin_client.get(ME).status_code == 200  # current session kept
    assert other.get(ME).status_code == 401  # other session revoked
    login(make_client(), "admin", new_password)


def test_change_password_requires_current_password(admin_client: TestClient) -> None:
    response = admin_client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "wrong", "new_password": "a completely new passphrase"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_CURRENT_PASSWORD"


def test_password_policy(admin_client: TestClient) -> None:
    for weak in ["short", "admin-is-my-password", "aaaaaaaaaaaaaaaa", "password1234"]:
        response = admin_client.post(
            "/api/v1/auth/change-password",
            json={"current_password": ADMIN_PASSWORD, "new_password": weak},
        )
        assert response.status_code == 422, weak
        assert response.json()["error"]["code"] == "PASSWORD_POLICY"


def test_list_and_revoke_own_sessions(
    admin_client: TestClient, make_client, admin_user: User
) -> None:
    other = login(make_client(), "admin", ADMIN_PASSWORD)
    sessions = admin_client.get("/api/v1/auth/sessions").json()
    assert len(sessions) == 2
    assert sum(s["is_current"] for s in sessions) == 1
    other_id = next(s["id"] for s in sessions if not s["is_current"])

    assert admin_client.delete(f"/api/v1/auth/sessions/{other_id}").status_code == 204
    assert other.get(ME).status_code == 401


def test_cannot_revoke_another_users_session(
    admin_client: TestClient, naits_client: TestClient
) -> None:
    naits_session = naits_client.get("/api/v1/auth/sessions").json()[0]["id"]
    response = admin_client.delete(f"/api/v1/auth/sessions/{naits_session}")
    assert response.status_code == 404
    assert naits_client.get(ME).status_code == 200


def test_login_rate_limit(client: TestClient, admin_user: User) -> None:
    statuses = [
        client.post(LOGIN, json={"username": "someone", "password": "x"}).status_code
        for _ in range(11)
    ]
    assert statuses[-1] == 429
