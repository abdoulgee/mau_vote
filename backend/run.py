#!/usr/bin/env python3
"""Start the MAU VOTE backend for local development.

    python run.py                 # migrate, then run the API (auto-reload) and the worker
    python run.py --port 8001     # another port
    python run.py --no-worker     # API only
    python run.py --no-migrate    # skip `alembic upgrade head`

It re-launches itself with the project's virtualenv (.venv) if you start it
with another Python, creates .env from .env.example on first run, and stops
everything with Ctrl+C. For production use the Docker setup instead.
"""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENV = HERE / ".venv"
COLORS = {"api": "\033[32m", "worker": "\033[36m"}
RESET = "\033[0m"


def venv_python() -> Path | None:
    for candidate in (VENV / "bin" / "python", VENV / "Scripts" / "python.exe"):
        if candidate.exists():
            return candidate
    return None


def ensure_venv() -> None:
    python = venv_python()
    if python is None:
        sys.exit(
            "No virtualenv found. Create it once with:\n"
            "  python3 -m venv .venv\n"
            '  .venv/bin/pip install -e ".[dev]"      (Windows: .venv\\Scripts\\pip ...)'
        )
    if Path(sys.prefix).resolve() != VENV.resolve():
        # Re-run this script with the virtualenv's interpreter.
        os.execv(str(python), [str(python), str(Path(__file__).resolve()), *sys.argv[1:]])


def ensure_env_file() -> None:
    env, example = HERE / ".env", HERE / ".env.example"
    if not env.exists() and example.exists():
        shutil.copy(example, env)
        print("Created backend/.env from .env.example (development defaults).")


# Development services this launcher can start itself with Docker or Podman.
# PostgreSQL uses port 5433 so it never collides with a system PostgreSQL
# (Fedora and Ubuntu often run one on 5432).
DEV_CONTAINERS = {
    "postgres": (
        "mauvote-dev-pg",
        "docker.io/library/postgres:16-alpine",
        ["-p", "127.0.0.1:5433:5432", "-e", "POSTGRES_PASSWORD=postgres",
         "-e", "POSTGRES_DB=mauvote", "-v", "mauvote-dev-pgdata:/var/lib/postgresql/data"],
    ),
    "redis": ("mauvote-dev-redis", "docker.io/library/redis:7-alpine", ["-p", "127.0.0.1:6379:6379"]),
}  # fmt: skip
REQUIRED_EXTENSIONS = {"citext", "pg_trgm"}


def container_runtime() -> str | None:
    return shutil.which("docker") or shutil.which("podman")


def start_container(runtime: str, service: str) -> bool:
    name, image, args = DEV_CONTAINERS[service]
    exists = (
        subprocess.run(
            [runtime, "container", "inspect", name], capture_output=True, check=False
        ).returncode
        == 0
    )
    command = (
        [runtime, "start", name] if exists else [runtime, "run", "-d", "--name", name, *args, image]
    )
    print(f"Starting {service} ({os.path.basename(runtime)} container {name})…")
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        print(result.stderr.strip())
    return result.returncode == 0


def _is_managed(url, port: int) -> bool:  # type: ignore[no-untyped-def]
    return url.host in ("localhost", "127.0.0.1") and url.port == port


def _try_connect(url) -> Exception | None:  # type: ignore[no-untyped-def]
    from sqlalchemy import create_engine, text

    engine = create_engine(url, connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return None
    except Exception as exc:
        return exc
    finally:
        engine.dispose()


def _create_database(url, name: str) -> None:  # type: ignore[no-untyped-def]
    from sqlalchemy import create_engine, text

    engine = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        if not conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}):
            conn.execute(text(f'CREATE DATABASE "{name}"'))
            print(f"Created database {name}.")
    engine.dispose()


def prepare_database() -> None:
    """Make sure PostgreSQL is running, the databases exist and have what the app needs."""
    from sqlalchemy import create_engine, make_url, text

    from app.core.config import get_settings

    try:
        settings = get_settings()
    except Exception as exc:  # missing/invalid settings
        sys.exit(f"Configuration problem in backend/.env: {exc}")
    url = make_url(settings.database_url)
    runtime = container_runtime()
    started = False

    for attempt in range(30):
        error = _try_connect(url)
        if error is None:
            break
        message = str(error)
        if "does not exist" in message and "database" in message:
            _create_database(url, url.database or "mauvote")
            continue
        if "password authentication failed" in message:
            sys.exit(f"PostgreSQL rejected the username/password in backend/.env:\n  {url!r}")
        if not started and _is_managed(url, 5433) and runtime:
            started = start_container(runtime, "postgres")
        if attempt == 0:
            print("Waiting for PostgreSQL…")
        time.sleep(1)
    else:
        hint = (
            "Install Docker or Podman and run this again (it starts PostgreSQL for you on port 5433),"
            "\nor point MV_DATABASE_URL in backend/.env at a PostgreSQL 16+ server."
            if not runtime
            else f"Could not start or reach it. Check: {os.path.basename(runtime)} logs mauvote-dev-pg"
        )
        sys.exit(f"Cannot reach PostgreSQL at {url.host}:{url.port}.\n{hint}")

    # Developer convenience: the test suite expects a mauvote_test database next to it.
    if settings.env == "development":
        _create_database(url, "mauvote_test")

    engine = create_engine(url)
    with engine.connect() as conn:
        available = set(
            conn.scalars(
                text("SELECT name FROM pg_available_extensions WHERE name = ANY(:names)"),
                {"names": list(REQUIRED_EXTENSIONS)},
            )
        )
    engine.dispose()
    missing = REQUIRED_EXTENSIONS - available
    if missing:
        sys.exit(
            f"This PostgreSQL ({url.host}:{url.port}) lacks the extensions {', '.join(sorted(missing))}.\n"
            "Use the dev container instead (set MV_DATABASE_URL to port 5433 in backend/.env and"
            " run this again), or install your distribution's postgresql-contrib package."
        )


def prepare_redis() -> None:
    """Redis is optional in development: without it, rate limits and voter
    sessions are kept in memory (fine for one API process)."""
    from sqlalchemy import make_url

    from app.core.config import get_settings

    redis_url = get_settings().redis_url
    if not redis_url:
        return
    import redis

    def ping() -> bool:
        try:
            return bool(redis.Redis.from_url(redis_url, socket_connect_timeout=2).ping())
        except redis.RedisError:
            return False

    if ping():
        return
    runtime = container_runtime()
    parsed = make_url(redis_url.replace("redis://", "postgresql://", 1))
    if runtime and _is_managed(parsed, 6379) and start_container(runtime, "redis"):
        for _ in range(10):
            if ping():
                return
            time.sleep(1)
    print("Redis is not reachable; using in-memory rate limits and voter sessions instead.")
    os.environ["MV_REDIS_URL"] = ""
    get_settings.cache_clear()


def offer_first_admin() -> None:
    from sqlalchemy import create_engine, func, select

    from app.core.config import get_settings
    from app.modules.users.models import User, UserRole

    engine = create_engine(get_settings().database_url)
    with engine.connect() as conn:
        admins = conn.scalar(
            select(func.count()).select_from(User).where(User.role == UserRole.SYSTEM_ADMIN)
        )
    engine.dispose()
    if admins:
        return
    if not sys.stdin.isatty():
        print("No System Admin yet: run  python -m app.cli create-admin --username admin")
        return
    print("\nNo System Admin account exists yet. Let's create one.")
    username = input("Username [admin]: ").strip() or "admin"
    # A rejected password (too short, mismatch) asks again instead of starting
    # the app with no account anyone can sign in to.
    for attempt in range(3):
        result = subprocess.run(
            [sys.executable, "-m", "app.cli", "create-admin", "--username", username],
            cwd=HERE,
            check=False,
        )
        if result.returncode == 0:
            return
        if attempt < 2:
            print("Try again (at least 12 characters).")
    sys.exit(
        "No System Admin was created, so nobody could sign in. Run this again, or:\n"
        f"  cd backend && .venv/bin/python -m app.cli create-admin --username {username}"
    )


def migrate() -> None:
    print("Applying database migrations…")
    result = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=HERE)
    if result.returncode != 0:
        sys.exit("Migrations failed (see above).")


def pump(name: str, stream) -> None:  # type: ignore[no-untyped-def]
    color = COLORS.get(name, "") if sys.stdout.isatty() else ""
    reset = RESET if color else ""
    for line in iter(stream.readline, ""):
        sys.stdout.write(f"{color}[{name}]{reset} {line}")
        sys.stdout.flush()


def start(name: str, args: list[str]) -> subprocess.Popen[str]:
    process = subprocess.Popen(
        args,
        cwd=HERE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    threading.Thread(target=pump, args=(name, process.stdout), daemon=True).start()
    return process


def main() -> None:
    sys.stdout.reconfigure(line_buffering=True)  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(description="Run the MAU VOTE backend (development).")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-worker", action="store_true", help="do not start the scheduler")
    parser.add_argument("--no-migrate", action="store_true", help="skip database migrations")
    parser.add_argument("--no-reload", action="store_true", help="disable API auto-reload")
    args = parser.parse_args()

    os.chdir(HERE)
    sys.path.insert(0, str(HERE))
    ensure_env_file()
    prepare_database()
    prepare_redis()
    if not args.no_migrate:
        migrate()
    offer_first_admin()

    api_cmd = [
        sys.executable, "-m", "uvicorn", "app.asgi:app",
        "--host", args.host, "--port", str(args.port), "--no-access-log",
    ]  # fmt: skip
    if not args.no_reload:
        api_cmd += ["--reload", "--reload-dir", "app"]

    processes = {"api": start("api", api_cmd)}
    if not args.no_worker:
        processes["worker"] = start("worker", [sys.executable, "-m", "app.worker"])

    print(f"API:      http://localhost:{args.port}   (docs: http://localhost:{args.port}/api/docs)")
    if not os.environ.get("MAUVOTE_ROOT_LAUNCHER"):
        print("Web app:  run `npm run dev` in frontend/, or use ../run.py to start everything")
    print("Press Ctrl+C to stop.\n")

    def stop(*_: object) -> None:
        for process in processes.values():
            if process.poll() is None:
                process.terminate()
        for process in processes.values():
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()

    signal.signal(signal.SIGTERM, lambda *_: (stop(), sys.exit(0)))
    try:
        while True:
            for name, process in processes.items():
                code = process.poll()
                if code is not None:
                    print(f"\n[{name}] exited with code {code}; stopping.")
                    stop()
                    sys.exit(code or 1)
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping…")
        stop()


if __name__ == "__main__":
    ensure_venv()
    main()
