#!/usr/bin/env python3
"""Start the whole MAU VOTE app for local development.

    python run.py            # backend (API + worker) and the web app, live-reloading
    python run.py --fast     # same, but serve an optimised build: pages open much faster
    python run.py --backend  # backend only (same as backend/run.py)

Development mode (the default) recompiles pages as you edit, so each page is
slow the first time it opens. Use --fast to click through the app or demo it;
it builds the web app once (about a minute) before starting.

Needs PostgreSQL and Redis running first:
    docker compose -f compose.dev.yaml up -d

Then open http://localhost:3000. Ctrl+C stops everything.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"


def pump(stream) -> None:  # type: ignore[no-untyped-def]
    prefix = "\033[35m[web]\033[0m " if sys.stdout.isatty() else "[web] "
    for line in iter(stream.readline, ""):
        sys.stdout.write(prefix + line)
        sys.stdout.flush()


def wait_for_api(backend: subprocess.Popen, args: list[str]) -> bool:  # type: ignore[type-arg]
    """Start the web app only once the API answers, so its output does not
    interleave with first-run prompts and its first requests do not fail."""
    port = args[args.index("--port") + 1] if "--port" in args else "8000"
    url = f"http://127.0.0.1:{port}/api/health"
    while backend.poll() is None:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:  # noqa: S310 - local URL
                if response.status == 200:
                    return True
        except OSError:
            pass
        time.sleep(1)
    return False


def _interrupt(*_: object) -> None:
    raise KeyboardInterrupt


def _lan_address() -> str | None:
    """This machine's address on the local network (no packet is sent)."""
    import socket

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            address = probe.getsockname()[0]
    except OSError:
        return None
    return None if address.startswith("127.") else address


def main() -> None:
    sys.stdout.reconfigure(line_buffering=True)  # type: ignore[union-attr]
    backend_only = "--backend" in sys.argv
    fast = "--fast" in sys.argv
    forwarded = [a for a in sys.argv[1:] if a not in ("--backend", "--fast")]

    backend = subprocess.Popen(
        [sys.executable, str(BACKEND / "run.py"), *forwarded],
        cwd=BACKEND,
        env={**os.environ, "MAUVOTE_ROOT_LAUNCHER": "1"},
    )
    processes = [backend]

    if not backend_only and not wait_for_api(backend, forwarded):
        return
    if not backend_only:
        npm = shutil.which("npm")
        if npm is None:
            print("npm not found: install Node.js 24, or run with --backend.")
        else:
            if not (FRONTEND / "node_modules").exists():
                print("Installing frontend dependencies (first run)…")
                subprocess.run([npm, "ci"], cwd=FRONTEND, check=True)
            # Local runs are plain http (also from a phone on the Wi-Fi): tell the
            # web app not to make browsers upgrade its files to https.
            web_env = {**os.environ, "FORCE_COLOR": "1", "MV_LOCAL_HTTP": "1"}
            if fast:
                print("Building the web app for --fast (about a minute)…")
                if subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=False, env=web_env).returncode != 0:
                    print("The web build failed; see the errors above.")
                    backend.terminate()
                    return
            web = subprocess.Popen(
                [npm, "run", "start", "--", "-p", "3000"] if fast else [npm, "run", "dev"],
                cwd=FRONTEND,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                env=web_env,
            )
            threading.Thread(target=pump, args=(web.stdout,), daemon=True).start()
            processes.append(web)
            print("Web app:  http://localhost:3000")
            lan = _lan_address()
            if lan:
                print(f"On a phone on the same Wi-Fi:  http://{lan}:3000")

    # Ctrl+C reaches every process in the terminal's group; SIGTERM (from a
    # process manager or `kill`) reaches only us, so forward it.
    signal.signal(signal.SIGTERM, _interrupt)
    try:
        while all(p.poll() is None for p in processes):
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    for process in processes:
        if process.poll() is None:
            process.terminate()
    for process in processes:
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()


if __name__ == "__main__":
    main()
