"""Client IP when the frontend runs on another host (Vercel) and proxies /api."""

import pytest
from starlette.requests import Request

from app.core.config import get_settings
from app.modules.auth.deps import client_ip

SECRET = "proxy-secret-proxy-secret-proxy-secret-0123"


def _request(headers: dict[str, str], peer: str = "203.0.113.9") -> Request:
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/auth/me",
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
            "client": (peer, 443),
        }
    )


def test_ignores_forwarded_ip_without_configured_secret() -> None:
    req = _request({"X-MV-Client-IP": "198.51.100.7", "X-MV-Proxy-Secret": SECRET})
    assert client_ip(req) == "203.0.113.9"


def test_trusts_forwarded_ip_with_matching_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "proxy_secret", SECRET)
    req = _request({"X-MV-Client-IP": "198.51.100.7", "X-MV-Proxy-Secret": SECRET})
    assert client_ip(req) == "198.51.100.7"
    v6 = _request({"X-MV-Client-IP": "2001:db8::1", "X-MV-Proxy-Secret": SECRET})
    assert client_ip(v6) == "2001:db8::1"


@pytest.mark.parametrize(
    "headers",
    [
        {"X-MV-Client-IP": "198.51.100.7"},
        {"X-MV-Client-IP": "198.51.100.7", "X-MV-Proxy-Secret": "wrong"},
        {"X-MV-Client-IP": "not-an-ip", "X-MV-Proxy-Secret": SECRET},
        {"X-MV-Proxy-Secret": SECRET},
    ],
)
def test_falls_back_to_peer_address(
    monkeypatch: pytest.MonkeyPatch, headers: dict[str, str]
) -> None:
    monkeypatch.setattr(get_settings(), "proxy_secret", SECRET)
    assert client_ip(_request(headers)) == "203.0.113.9"
