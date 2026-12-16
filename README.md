# MAU VOTE

Departmental e-voting for Modibbo Adama University Yola. Each department's management body (for
example NAITS for Information Technology) runs its own elections as the ELCOM. A single System
Administrator manages departments and their accounts. Students need no account: they register
with a form (or simply vote in open mode) and vote from their phone.

The design (threat model, data model, state machine) is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
Election-day procedures, incidents, backups and the restore drill are in
[docs/RUNBOOK.md](docs/RUNBOOK.md). Which test covers which requirement is in [docs/TESTING.md](docs/TESTING.md).
To put it on a server, follow [docs/DEPLOY.md](docs/DEPLOY.md) (one VPS) or
[docs/DEPLOY-CLOUDFLARE.md](docs/DEPLOY-CLOUDFLARE.md) (web app on Cloudflare, API on a VPS, database on Supabase); before the first real election, run the
[pilot](docs/PILOT.md).

## Status

All six roadmap phases are implemented:

| Phase | Scope |
|---|---|
| 0–1 | Docker/Compose, Nginx, CI · sign-in, sessions, CSRF, roles, departments, ELCOM accounts, reset links, hash-chained audit log |
| 2 | Elections, positions, candidates (with photos), lifecycle state machine, automatic open/close |
| 3 | Voter registry: form builder, registration with voting codes, review, eligibility |
| 4 | Voting: check-in, one-vote enforcement, unlinkable ballots, live turnout |
| 5 | Results: seal, integrity checks, tally (ties, Yes/No), verify, publish, history |
| 6 | Two-factor sign-in, data retention, oversight report, public objection list, Turnstile, demo data, load test, backups |
| Launch readiness | Strict nonce-based CSP, browser end-to-end tests, printable / PDF results, dependency audits, runbook and restore drill |
| Admin settings & reports | Default matric format and retention periods editable by the System Admin (audited), participation report with CSV, department results history, ELCOM turnout CSV and per-level registry stats |

---

## Run it locally

### Quick start

You need Python 3.12+, Node.js 24, and **Podman or Docker** (Fedora ships Podman; no compose plugin
is needed). Run everything from the repository root (`elcom/`):

```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -e "backend[dev]"     # backend, once
(cd frontend && npm ci)                              # frontend, once

python3 run.py                                       # every time
```

Open **http://localhost:3000**.

On its first run, `python3 run.py`:

1. creates `backend/.env` with development settings;
2. starts PostgreSQL 16 (container `mauvote-dev-pg`, on **port 5433**, so it never clashes with a
   PostgreSQL already installed on your machine on 5432) and Redis (`mauvote-dev-redis`, port 6379),
   using Podman or Docker;
3. creates the `mauvote` and `mauvote_test` databases and applies the migrations;
4. asks you for the first **System Admin** username and password;
5. starts the API (`[api]`, port 8000), the worker (`[worker]`, which opens, closes and counts
   elections on time) and, once the API is up, the web app (`[web]`, port 3000).

Ctrl+C stops the three app processes; the database containers keep running (and keep your data)
until you stop them with `podman stop mauvote-dev-pg mauvote-dev-redis`.

| Command | What it runs |
|---|---|
| `python3 run.py` | API + worker + web app |
| `python3 run.py --fast` | Same, but serves an optimised build (built once, about a minute): pages open much faster. Use it to click through or demo the app |
| `python3 run.py --backend` | API + worker only |
| `python3 backend/run.py --port 8001` | backend only, other options: `--no-worker`, `--no-migrate`, `--no-reload` |

If Redis cannot be started, the backend falls back to in-memory rate limits and voter sessions
(fine for one developer). To use your own PostgreSQL instead of the container, point
`MV_DATABASE_URL` in `backend/.env` at it. It must be PostgreSQL 16+ **with the contrib
extensions** (`citext`, `pg_trgm`); on Fedora that is the `postgresql-contrib` package.

### Try it with demo data

```bash
cd backend && .venv/bin/python -m app.cli seed-demo --voters 30
```

This creates the IFT department (NAITS), an **open** Registry-mode election with four positions,
and 30 approved voters. It prints the election links and the NAITS demo password, and writes every
voter's matric number and voting code to `backend/demo-voting-codes.csv`. Open the printed **Vote**
link and vote with any row from the file. Then sign in as NAITS, close the election, and follow
**Results → Verify → Publish**. Add `--scheduled` to leave voting closed.

### Try the whole flow by hand

1. **Admin → Departments → New department** (e.g. Information Technology / `IFT` / NAITS). Copy the
   one-time setup link it shows.
2. Open the link in a **private window** and choose NAITS's password. Sign in as `NAITS`.
3. **Elections → New election.** Add positions and candidates. In **Settings**, choose the voting
   mode and window (West Africa Time).
4. **Registry mode:** in **Voter form**, add any fields you need and click **Open registration**.
   Share the link: students register and get a voting code. Approve them in **Voters**.
   **Open mode:** there is no registration; students enter their details when voting.
5. **Overview → Schedule**. The worker opens voting at the start time (or click **Open voting
   now**). Students vote at `/e/<slug>/vote`. **Overview** shows live turnout, never a running
   count.
6. When voting closes, the worker seals and counts the ballots. **Results → Verify → Publish**
   makes the results public at `/e/<slug>/results`.

### Tests and checks

```bash
cd backend
.venv/bin/pytest                 # ~400 tests against real PostgreSQL (wipes mauvote_test)
.venv/bin/ruff check . && .venv/bin/mypy app
cd ../frontend && npm run lint && npm run typecheck && npm run build
npm run test:e2e                 # browser tests (see below)
SHOTS_DIR=/tmp/shots npm run screens   # screenshot every page at phone width, for visual review
cd .. && make audit              # known vulnerabilities: pip-audit + npm audit
make zap                         # OWASP ZAP passive scan of the running app (pulls ~1.7 GB once)
```

The tests use `postgresql+psycopg://postgres:postgres@localhost:5433/mauvote_test` (created by
`run.py`). Set
`MV_TEST_DATABASE_URL` to use another database, and `MV_TEST_REDIS_URL` to also test the Redis
rate limiter. After changing the API, run `npm run gen:api` in `frontend/` (CI fails if the types
are stale). After changing frontend dependencies, run `make lock`: older local npm versions drop
optional entries from `package-lock.json` that `npm ci` in Docker and CI needs.

**Browser end-to-end tests** (`frontend/e2e/`, Playwright) drive the real app in Google Chrome:

- an admin creates a department, and the committee sets its password with the one-time link;
- students vote in the booth, and a second vote is refused;
- the ELCOM closes voting, verifies and publishes, and the public sees the winners and the
  printable report;
- the admin changes a setting and reads the participation report.

They run against the **production build**, so the strict Content-Security-Policy is exercised
too: any CSP violation or page error fails the test. They use their own database
(`mauvote_e2e`, on the same container, recreated on every run) and their own ports (API 8100, web 3100), so they never
touch your development data. They need the dev PostgreSQL container (start `python3 run.py`
once) and Google Chrome installed. Without Chrome, run `npx playwright install chromium` and
remove `channel: "chrome"` from `playwright.config.ts`.

```bash
cd frontend && npm run test:e2e        # about a minute, including the production build
```

### Load test

```bash
cd backend
.venv/bin/python -m app.cli seed-demo --voters 500
MV_RATE_LIMIT_MULTIPLIER=1000 .venv/bin/python run.py --no-reload   # terminal 1 (lifts per-IP limits)
.venv/bin/python scripts/load_test.py --concurrency 40              # terminal 2
```

Every simulated voter checks in and votes, and 5% try to vote twice. The script reports
throughput and latency and checks that each voter was recorded exactly once. On a laptop with a
single dev API process: about 27 votes/s, with 398/398 voters recorded and all 19 repeat attempts
refused.

### Troubleshooting

| Symptom | Fix |
|---|---|
| `bash: docker: command not found` | Not needed: `python3 run.py` uses Podman (or Docker) directly |
| `Cannot reach PostgreSQL` | Install Podman (`sudo dnf install podman`) or Docker and run again; or set `MV_DATABASE_URL` in `backend/.env` to your own server |
| `database "mauvote" does not exist` (from `app.cli`) | You pointed at a server where it is not created yet. Run `python3 run.py` once: it creates the databases |
| `lacks the extensions citext, pg_trgm` | That PostgreSQL has no contrib package (e.g. Fedora's system PostgreSQL on 5432). Use the container on 5433 (the default) or install `postgresql-contrib` |
| `npm ci` reports "5 high severity vulnerabilities" | They are in ESLint's dev tooling, not the app (`npm audit --omit=dev` shows 0). Do not run `npm audit fix --force` |
| `address already in use` | Another copy is running; stop it, or `python3 run.py --backend --port 8001` and start the web app with `API_INTERNAL_URL=http://localhost:8001 npm run dev` |
| "Security check failed" / "Cross-site request refused" | Open the site at `http://localhost:3000`, or from a phone on the same Wi-Fi at the address `run.py` prints (`http://<this computer's IP>:3000`); in development the API accepts both. Restart `run.py` if your Wi-Fi address changed. Any other address needs `MV_EXTRA_ORIGINS` in `backend/.env` |
| Sent back to login immediately | `MV_COOKIE_SECURE` must be `false` for plain http (the default in `.env.example`) |
| Tapping a link seems to do nothing | In development mode the first visit to each page compiles for about a second; a skeleton now shows meanwhile. Wait for it instead of tapping again, or use `python3 run.py --fast` |
| Pages are slow to open | `python3 run.py` is development mode: each page compiles the first time you open it. Use `python3 run.py --fast` |
| Election stays *Scheduled* / results never appear | The worker is not running (`python3 run.py` starts it) |
| "Too many attempts" while testing | Rate limits work; wait a minute, or set `MV_RATE_LIMIT_MULTIPLIER` locally |
| Lost the admin password / phone | `python -m app.cli issue-reset-link --username admin` / `python -m app.cli reset-totp --username admin` (inside `backend/`) |
| Start from scratch | `podman rm -f mauvote-dev-pg mauvote-dev-redis && podman volume rm mauvote-dev-pgdata`, then `python3 run.py` |

---

## Operator commands

Run inside `backend/` (or `docker compose run --rm api python -m app.cli …` in production).

| Command | Purpose |
|---|---|
| `python -m app.cli create-admin --username admin` | Create a System Admin |
| `python -m app.cli issue-reset-link --username NAME` | One-time password link (lost password) |
| `python -m app.cli reset-totp --username NAME` | Turn off two-factor sign-in (lost phone, verify the person first) |
| `python -m app.cli verify-audit-chain` | Recompute the audit hash chain |
| `python -m app.cli audit-anchor` | Print the newest audit hash to record off the server |
| `python -m app.cli verify-results` | Re-check every counted election's ballots against its stored results |
| `python -m app.cli seed-demo` | Demo data (refuses to run in production) |

## Layout

```
run.py      start everything for development
backend/    FastAPI + SQLAlchemy + Alembic (modular monolith)
  run.py          start the API + worker
  app/core/       config, db, security, CSRF, rate limits, matric rules, media, TOTP, crypto
  app/modules/    auth, departments, elections, positions, candidates, voter_registry,
                  voting, ballots, results, audit, reports, system_admin
  app/worker/     scheduler: open/close, seal + count, turnout, retention
  migrations/     hand-written migrations (incl. triggers, grants, the seal function)
  scripts/        export_openapi.py, load_test.py
  tests/          pytest against real PostgreSQL
frontend/   Next.js 16 (App Router) + Tailwind + TanStack Query
  src/proxy.ts    per-request CSP nonce, sign-in redirect
  e2e/            Playwright browser tests
deploy/     nginx.conf, PostgreSQL role bootstrap, backup and restore-drill scripts, tls.sh, cron
docs/       architecture, deployment, operations runbook, testing, pilot plan
```

## Security model (summary)

- **Departments are isolated.** A department account's department always comes from its
  server-side session, never from the request. Every ELCOM endpoint is tested against another
  department's real IDs.
- **One vote per voter, unlinkable ballots.** Casting a vote is one transaction: it consumes the
  voter's entitlement (a conditional update or a unique index) and stores a ballot that has a
  random ID, no timestamp and no link to the voter. Concurrent double votes are tested in both
  modes. After voting closes, the ballot table is rewritten in random order and the database's
  internal transaction IDs are scrubbed.
- **No running count.** Nobody, including the System Admin, can see per-candidate counts while
  voting is open.
- **Tamper evidence.**
  - The app's database role can only insert ballots and audit entries, never change them, and
    triggers block changes for every role.
  - Verification re-counts the ballots, and publication re-checks a fingerprint of the full
    ballot set.
  - Published results are immutable and carry a public hash.
  - The audit log is hash-chained, and its latest hash can be recorded off the server.
- **Sign-in.** Argon2id passwords, a progressive lockout, `HttpOnly; SameSite=Strict` sessions,
  CSRF tokens and an Origin check. Two-factor sign-in (TOTP) is required for the System Admin in
  production and optional for ELCOM accounts; TOTP secrets are encrypted at rest.
- **Students.** Voting codes are 60-bit random codes, HMAC-hashed and rate-limited per matric
  number. Optional Cloudflare Turnstile protects registration and check-in.
- **Browser hardening.** Every page gets a Content-Security-Policy with a fresh nonce and
  `'strict-dynamic'`. Injected markup cannot run script, and inline event handlers are refused.
  Pages cannot be framed.
- **Privacy.**
  - Phone numbers and emails are masked; revealing or exporting them is audited.
  - Contact data is deleted 90 days after results, and identities are anonymised after 365 days.
  - CSV exports are protected against formula injection.

### Known limits (read before running a real election)

- **Open mode** checks only the department code in a matric number. Anyone who knows a classmate's
  matric number can vote as them, and the platform has no university student database to stop it.
  Registry mode with voting codes is much stronger.
- **The server operator** (whoever controls the live server and database) could log or correlate
  votes while voting is open. The protection is strong separation inside the application, not
  cryptographic anonymity. Restrict server access, and treat backups taken during voting as
  sensitive.
- **The ELCOM account is shared** by the committee, so the audit log identifies the session and
  device, not the person.
- **PDF results come from the browser**: "Print / Save as PDF" prints a formatted report with the
  result hash. There is no server-side PDF generator, and the file is not digitally signed. Its
  authenticity rests on the hash matching the public results page.

## Deployment (single VPS)

For the split setup (Cloudflare + VPS + Supabase) see [docs/DEPLOY-CLOUDFLARE.md](docs/DEPLOY-CLOUDFLARE.md) instead.

The full step-by-step guide (server preparation, HTTPS with Let's Encrypt, backups, cron, the
staging rehearsal) is [docs/DEPLOY.md](docs/DEPLOY.md). In short:

1. Install Docker. Copy `.env.example` to `.env` and fill in every secret (generate each with
   `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`).
2. Put TLS certificates at `deploy/certs/fullchain.pem` and `privkey.pem`.
3. Run, in this order (migrations before the API and worker start):
   ```bash
   docker compose build
   docker compose up -d postgres redis
   docker compose run --rm migrate
   docker compose up -d
   docker compose run --rm api python -m app.cli create-admin --username admin
   ```
   With Podman, use `podman-compose` and add `--profile tools` to the `migrate` line. On
   SELinux hosts (Fedora, RHEL, Rocky) the bind mounts are already relabelled (`,z`). A staging
   copy on the same server can use other ports via `MV_HTTP_PORT` and `MV_HTTPS_PORT`.
4. Sign in and turn on two-factor sign-in (required for the admin in production).
5. Schedule `deploy/backup/backup.sh` nightly (encrypted with `age`; keep the key off the server)
   and copy the backups off-site. Run `deploy/backup/restore-drill.sh` before the first real
   election ([docs/RUNBOOK.md](docs/RUNBOOK.md) §4–5).

The stack is Nginx, web, API, **one** worker, PostgreSQL and Redis. The API connects as the
restricted `mv_app` database role. The worker uses the owner role only to VACUUM after sealing an
election. PostgreSQL and Redis are not reachable from outside. With Cloudflare in front, set Nginx
`real_ip` so rate limits see client addresses. Turnstile is enabled by setting
`NEXT_PUBLIC_TURNSTILE_SITE_KEY` and `MV_TURNSTILE_SECRET`. Do not deploy while an election is open.
# mau_vote
