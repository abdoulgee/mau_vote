import contextlib
import socket
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables prefixed with MV_.

    Secrets (database passwords, CSRF secret, peppers) must never be committed;
    see .env.example at the repository root.
    """

    model_config = SettingsConfigDict(env_prefix="MV_", env_file=".env", extra="ignore")

    env: Literal["development", "test", "production"] = "development"

    database_url: str
    # Alembic uses the owner role; the API runs as the restricted mv_app role.
    migration_database_url: str | None = None
    redis_url: str | None = None
    # Optional owner-role URL the worker uses for VACUUM after sealing an
    # election (the restricted app role cannot vacuum tables it does not own).
    maintenance_database_url: str | None = None

    # The public origin the browser uses (scheme + host [+ port]). Used for the
    # Origin check on state-changing requests and to build password setup links.
    app_origin: str = "http://localhost:3000"
    # Further origins allowed by the Origin check, comma-separated (for example
    # a second domain for the same site). Must be https:// in production.
    extra_origins: str = ""

    # Frontend hosted elsewhere (Cloudflare Workers): the web app forwards /api to this
    # server and sends the visitor's IP in X-MV-Client-IP together with this
    # shared secret (X-MV-Proxy-Secret). The IP header is trusted only when the
    # secret matches; otherwise the connecting address is used. Leave unset
    # when Nginx on the same server is the only way in.
    proxy_secret: str | None = Field(default=None, min_length=32)

    # Connection pool per process (the API runs several workers, plus the
    # worker process). Lower these for a hosted database with a connection cap
    # such as Supabase: total = processes x (pool_size + max_overflow).
    db_pool_size: int = Field(default=10, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)

    csrf_secret: str = Field(min_length=32)
    # Key for HMAC-ing voting codes. Required in production; development falls
    # back to a value derived from the CSRF secret.
    voting_code_pepper: str | None = Field(default=None, min_length=32)
    # Key for encrypting secrets at rest (TOTP seeds). Required in production;
    # development falls back to a value derived from the CSRF secret.
    data_encryption_key: str | None = Field(default=None, min_length=32)

    # D11: two-factor sign-in. None means "required in production only".
    require_admin_totp: bool | None = None

    # D12: retention of voter personal data after results are published
    # (or the election is cancelled).
    pii_retention_days: int = 90
    identity_retention_days: int = 365

    # Scales every rate limit (load testing from one machine). Must stay 1 in production.
    rate_limit_multiplier: float = 1.0

    # D14(a): optional Cloudflare Turnstile on registration and check-in.
    turnstile_secret: str | None = None
    cookie_secure: bool = True

    admin_idle_timeout_minutes: int = 30
    elcom_idle_timeout_minutes: int = 120
    session_absolute_timeout_hours: int = 12
    password_reset_ttl_hours: int = 24

    # Argon2id parameters. Production values target ~250 ms per hash on the VPS;
    # the test suite lowers them so it stays fast.
    argon2_time_cost: int = 3
    argon2_memory_kib: int = 65536
    argon2_parallelism: int = 2

    # Uploaded candidate photos. Served by Nginx at /media in production and by
    # the API itself in development.
    media_root: Path = Path("media")
    max_photo_bytes: int = 2 * 1024 * 1024

    # How often the worker checks for elections due to open or close.
    scheduler_interval_seconds: int = 10

    log_level: str = "INFO"

    @model_validator(mode="after")
    def _production_requirements(self) -> "Settings":
        if self.env == "production":
            problems = []
            if not self.redis_url:
                problems.append(
                    "MV_REDIS_URL is required (rate limits must be shared across workers)"
                )
            if not self.cookie_secure:
                problems.append("MV_COOKIE_SECURE must be true")
            if not self.app_origin.startswith("https://"):
                problems.append("MV_APP_ORIGIN must be https://")
            if not self.voting_code_pepper:
                problems.append("MV_VOTING_CODE_PEPPER is required")
            if not self.data_encryption_key:
                problems.append("MV_DATA_ENCRYPTION_KEY is required")
            if self.rate_limit_multiplier != 1.0:
                problems.append("MV_RATE_LIMIT_MULTIPLIER must be 1 in production")
            if any(not o.startswith("https://") for o in self._extra_origin_list()):
                problems.append("MV_EXTRA_ORIGINS must all be https://")
            if self.argon2_memory_kib < 65536:
                problems.append("MV_ARGON2_MEMORY_KIB must be at least 65536")
            if problems:
                raise ValueError("; ".join(problems))
        return self

    def _extra_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.extra_origins.split(",") if o.strip()]

    @property
    def allowed_origins(self) -> frozenset[str]:
        """Origins accepted on state-changing requests.

        In development this also includes the app origin with this machine's
        LAN address instead of localhost, so a phone on the same Wi-Fi can be
        used for testing (e.g. http://192.168.1.20:3000). Only this machine's
        own address is added, never other hosts, and never in production.
        """
        origins = {self.app_origin.rstrip("/"), *self._extra_origin_list()}
        if self.env == "development":
            parts = urlsplit(self.app_origin)
            port = f":{parts.port}" if parts.port else ""
            for address in _own_ipv4_addresses():
                origins.add(f"{parts.scheme}://{address}{port}")
        return frozenset(origins)

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def admin_totp_required(self) -> bool:
        return self.is_production if self.require_admin_totp is None else self.require_admin_totp


def _own_ipv4_addresses() -> set[str]:
    """This machine's LAN IPv4 address(es): the one used for outbound traffic,
    plus whatever the host name resolves to. No packet is sent."""
    addresses: set[str] = set()
    with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))  # TEST-NET address: connect() only picks a route
        addresses.add(probe.getsockname()[0])
    with contextlib.suppress(OSError):
        addresses.update(socket.gethostbyname_ex(socket.gethostname())[2])
    return {a for a in addresses if not a.startswith("127.")}


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
