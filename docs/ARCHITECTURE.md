# MAU VOTE — System Architecture (HLD v0.1, for approval)

Status: **APPROVED 2026-10-12** — all recommendations in §22 accepted (D1–D17).
Scope: Departmental elections inside one university (single installation, no tenancy).

---

## 0. Reading guide

| §  | Section                              | §  | Section                          |
|----|--------------------------------------|----|----------------------------------|
| 1  | Executive architecture summary       | 11 | Results architecture             |
| 2  | High-level design (HLD)              | 12 | API architecture                 |
| 3  | System architecture diagram          | 13 | Frontend architecture            |
| 4  | Role / permission matrix             | 14 | Backend architecture             |
| 5  | Database ERD                         | 15 | Security architecture            |
| 6  | Database table specification         | 16 | Threat model                     |
| 7  | Election state machine               | 17 | Deployment architecture          |
| 8  | Voter registration flow              | 18 | Backup / recovery architecture   |
| 9  | Voting flow                          | 19 | Testing strategy                 |
| 10 | Separated ballot architecture        | 20 | MVP roadmap                      |
|    |                                      | 21 | Answers to the critical design questions (spec §44) |
|    |                                      | 22 | **Decisions requiring approval** |

---

## 1. Executive architecture summary

MAU VOTE is a **modular monolith**: a FastAPI backend, a Next.js frontend, PostgreSQL as the
system of record and Redis for rate limiting and short-lived voter sessions. Everything runs on one
Ubuntu VPS behind Nginx with Docker Compose.

The key ideas:

1. **Two roles, one department boundary.** `SYSTEM_ADMIN` (global) and `DEPARTMENT_ELCOM`
   (one account per department; the department's management body *is* the ELCOM). Every
   department-scoped query is built from `principal.department_id`, which comes from the
   server-side session and never from the request. Request schemas reject unknown fields, so a
   client-supplied `department_id` causes a 422 error instead of being silently ignored.
2. **Election-scoped voter identity, no student accounts.** A voter exists only as a
   `voter_submission` inside one election, either from the registry form (REGISTRY mode) or
   created at check-in (OPEN mode). Each eligible submission gets exactly one
   `voting_entitlement`.
3. **Ballot separation.** Voting is a single database transaction that (a) consumes the
   entitlement with an atomic conditional `UPDATE` and (b) inserts a ballot that has **no voter
   reference, no timestamp and a random UUID**. The entitlement records *that* someone voted. The
   ballot records *what* was chosen. No column, API, log or report joins the two.
4. **Server-enforced state machine.** The election `status` changes only through explicit
   transition endpoints and a scheduler, each guarded by a row lock and a compare-and-set.
   Configuration is mutable only in `DRAFT`.
5. **Tamper evidence without blockchain.** The app DB role has no UPDATE/DELETE privilege on
   ballot tables, and triggers block modification. Results carry a SHA-256 ballot-set digest and
   a result hash that is shown publicly. Audit logs are append-only and hash-chained.
6. **Honest limits.** The platform cannot prove enrolment. A department-code prefix proves only
   that a matric is *well-formed for this department*. Ballot separation is application-level,
   not cryptographic: someone who controls the live server or database during voting could
   correlate votes. Section 16 lists these residual risks plainly.

### 1.1 Contradictions and risks found in the specification

| # | Issue | Resolution proposed |
|---|-------|---------------------|
| R1 | REGISTRY mode with no voter credential means anyone who knows a classmate's matric can vote as them. That makes REGISTRY barely stronger than OPEN. | Issue a **one-time voting code** at registration (not an account, not an OTP). → Decision D1 |
| R2 | Spec lists `positions`/`election_positions` and `candidates`/`election_candidates` join tables. Shared, mutable position/candidate rows put historical integrity at risk and add complexity. | Make positions and candidates **election-scoped and immutable after DRAFT**. Add "copy positions from a previous election" for convenience. → D2 |
| R3 | "ELCOM can reject voter records" conflicts with unlinkable ballots. Once someone has voted, their ballot **cannot** be found or removed. | Freeze the registry when voting opens. During OPEN, only *unused* entitlements can be revoked. Voters who already voted can only be flagged as *disputed*. → D3 |
| R4 | Live per-voter "voted/not voted" (spec §21) **plus** a live tally would let the ELCOM watch a voter flip to "voted" and see which candidate's count rose at that moment. | **No tally of any kind before CLOSED**, for anyone, including System Admin. Live turnout only. |
| R5 | Ballot timestamps, sequential IDs, time-ordered UUIDs (v7) and insertion order can all re-link ballots to entitlements. | Ballots: random UUIDv4, no timestamps. A post-close "seal" step scrubs DB-level ordering artefacts (§10.4). |
| R6 | The ELCOM is one **shared** account used by several NAITS members. The audit log can say "NAITS did X" but not which person did it. | Accepted per spec. Mitigations: active-session list, per-session audit IDs, forced password change at handover, admin can revoke sessions. Optional 2FA → D11 |
| R7 | The ELCOM runs the election *and* controls the registry, so it can register "ghost voters" with valid-looking matrics. The platform has no independent check. | System Admin oversight reports, optional public register display for objections, optional class-list import. → D14 |
| R8 | A department code changed by Admin would silently change how old elections validate matrics. | Each election **snapshots** `department_code` (plus optional aliases) when it is created. The snapshot is frozen at SCHEDULED. → D13 |
| R9 | `RESULTS_PENDING` is ambiguous: it could mean "calculating" or "awaiting review". | Tallying is near-instant at this scale, so `RESULTS_PENDING` = *tally computed, awaiting ELCOM review*. |
| R10 | Argon2id on every voter check-in (thousands of voters × 64 MiB) could exhaust VPS memory at peak. | Voting codes are high-entropy random secrets, so HMAC-SHA256 with a server pepper is enough for them. Argon2id stays for human passwords only. |
| R11 | Campus Wi-Fi and mobile CGNAT put hundreds of students behind one IP. Strict per-IP rate limits would lock out legitimate voters. | Generous per-IP limits plus strict **per-matric** limits. |
| R12 | No state exists for annulling a compromised election. | Add terminal `CANCELLED` state, which keeps the record. → D8 |

---

## 2. High-level design (HLD)

### 2.1 Bounded areas

| Area | Responsibility | Primary tables |
|------|----------------|----------------|
| Identity & Access | Login, sessions, password change/reset, RBAC | `users`, `sessions`, `password_reset_tokens` |
| Departments | Department records, the single ELCOM account per department | `departments` |
| Election Management | Elections, positions, candidates, lifecycle | `elections`, `positions`, `candidates` |
| Voter Registry | Form builder, submissions, eligibility review, voting codes | `voter_forms`, `voter_form_fields`, `voter_submissions` |
| Voting | Check-in, entitlement consumption, ballot casting | `voting_entitlements`, `ballots`, `ballot_choices`, `vote_rejection_events` |
| Results | Tally, verification, publication, immutability | `election_results`, `result_entries` |
| Audit & Reports | Hash-chained audit, exports, oversight reports | `audit_logs`, `turnout_snapshots` |
| Platform | Settings, scheduler, maintenance | `system_settings` |

### 2.2 Runtime components

| Component | Tech | Role |
|-----------|------|------|
| `nginx` | Nginx | TLS termination, security headers, static/media serving, request size limits, routing `/api/*` → api and `/*` → web |
| `web` | Next.js (App Router, TS, Tailwind) | UI only. No database access and no business logic. Calls `/api/v1` on the same origin |
| `api` | FastAPI + Pydantic v2 + SQLAlchemy 2.x (sync, psycopg 3) under Uvicorn workers | All business rules and authorization |
| `worker` | Same codebase, separate process | Scheduler loop (auto open/close), tally, seal, turnout snapshots, retention purge |
| `postgres` | PostgreSQL 16 | System of record, constraints, triggers |
| `redis` | Redis 7 | Rate-limit counters, voter check-in sessions (TTL), small caches |

Sync SQLAlchemy is chosen on purpose: transaction and locking code is easier to reason about,
FastAPI runs sync endpoints in a threadpool, and the load is modest (§17.3).

### 2.3 Core invariants (enforced in the database where possible)

1. A `DEPARTMENT_ELCOM` user has exactly one `department_id`, and a department has at most one ELCOM user.
2. An election belongs to exactly one department. Positions and candidates belong to exactly one election.
3. A candidate belongs to a position **of the same election** (composite foreign key).
4. A ballot choice references a position and candidate **of the ballot's election** (composite foreign keys).
5. At most one live (non-revoked) entitlement exists per `(election, normalized matric)`.
6. An entitlement goes `AVAILABLE → CONSUMED` at most once, in the same transaction as the ballot insert.
7. `count(ballots) == count(entitlements WHERE status = CONSUMED)` for every election, at all times.
8. Ballots can be inserted only while the election is `OPEN`. They can never be updated or deleted.
9. Published results can never be updated or deleted.

---

## 3. System architecture diagram

```mermaid
flowchart LR
    subgraph Clients
        V[Student browser<br/>public voter / registration / results]
        E[ELCOM browser<br/>NAITS portal]
        A[System Admin browser]
    end

    CF[(Cloudflare<br/>optional: DNS, WAF, Turnstile)]

    subgraph VPS["Ubuntu VPS — Docker Compose"]
        NG[Nginx<br/>TLS, headers, rate caps,<br/>/media static]
        WEB[web: Next.js]
        API[api: FastAPI<br/>modular monolith]
        WK[worker: scheduler,<br/>tally, seal, purge]
        PG[(PostgreSQL 16)]
        RD[(Redis 7)]
        MEDIA[/media volume<br/>candidate photos/]
    end

    BK[(Off-site encrypted backups<br/>S3-compatible)]

    V & E & A --> CF --> NG
    NG -->|/*| WEB
    NG -->|/api/*| API
    NG -->|/media/*| MEDIA
    WEB -->|SSR fetch, same origin| API
    API --> PG
    API --> RD
    API --> MEDIA
    WK --> PG
    WK --> RD
    PG -->|base backups + WAL| BK
```

Request paths:

- `/` and the public pages are served by `web`. Data comes from `/api/v1/public/*`.
- `/admin/*` and `/elcom/*` pages are served by `web`. Data comes from `/api/v1/admin/*` and `/api/v1/elcom/*`, which authorize every request with the session cookie.
- Everything is same-origin, so there is no CORS and cookies can be `SameSite=Strict`.

---

## 4. Role / permission matrix

Legend: ✅ allowed · 👁 read-only · ❌ denied · **own** = only the account's own department (derived server-side).
"Public" = unauthenticated student using an election link.

| Capability | SYSTEM_ADMIN | DEPARTMENT_ELCOM | Public |
|---|---|---|---|
| **Departments** |  |  |  |
| Create / edit / deactivate department | ✅ | ❌ | ❌ |
| Change department code | ✅ (audited; does not affect existing elections) | ❌ | ❌ |
| View departments | ✅ all | 👁 own | ❌ |
| **Accounts** |  |  |  |
| Create ELCOM account for a department | ✅ | ❌ | ❌ |
| Issue password-reset link for ELCOM | ✅ | ❌ | ❌ |
| Enable / disable ELCOM account, revoke its sessions | ✅ | ❌ | ❌ |
| Change own password, list/revoke own sessions | ✅ | ✅ | ❌ |
| **Elections** |  |  |  |
| Create / edit election (DRAFT only) | ❌ | ✅ own | ❌ |
| Delete election (DRAFT only, no submissions) | ❌ | ✅ own | ❌ |
| Positions & candidates CRUD (DRAFT only) | ❌ | ✅ own | ❌ |
| Choose voting mode, dates (DRAFT only) | ❌ | ✅ own | ❌ |
| Schedule / unschedule / open now / extend / close early | ❌ | ✅ own | ❌ |
| Cancel election (emergency) | ✅ (D8) | ✅ own (D8) | ❌ |
| View elections, positions, candidates | 👁 all | 👁 own | 👁 once SCHEDULED or later (public info) |
| **Voter registry** |  |  |  |
| Configure voter form (until first submission) | ❌ | ✅ own | ❌ |
| Open / close registration | ❌ | ✅ own | ❌ |
| Submit registration | ❌ | ❌ | ✅ (while registration open) |
| Check own registration status (matric + code) | ❌ | ❌ | ✅ |
| View submissions (phone/email masked) | 👁 all | 👁 own | ❌ |
| Reveal masked contact fields (audited) | ✅ | ✅ own | ❌ |
| Approve / reject / bulk review | ❌ | ✅ own | ❌ |
| Reissue voting code (audited) | ❌ | ✅ own | ❌ |
| Export registry (audited) | ✅ | ✅ own | ❌ |
| **Voting** |  |  |  |
| Check in and cast ballot | ❌ | ❌ | ✅ (OPEN, eligible) |
| Live turnout (counts, voted/not voted list) | 👁 all | 👁 own | ❌ |
| Live per-candidate tally | ❌ **nobody** | ❌ **nobody** | ❌ |
| **Results** |  |  |  |
| View draft results (RESULTS_PENDING) | 👁 | 👁 own | ❌ |
| Verify results | ❌ | ✅ own | ❌ |
| Publish results | ❌ | ✅ own | ❌ |
| View published results | 👁 | 👁 | 👁 |
| Archive election | ✅ | ✅ own | ❌ |
| **Audit, reports, settings** |  |  |  |
| View audit log | 👁 all + chain verification | 👁 own department's entries | ❌ |
| Reports / history | 👁 all | 👁 own | 👁 published only |
| System settings | ✅ | ❌ | ❌ |

Design notes:

- The System Admin is read-only on election *content*. This is deliberate separation of duties:
  the platform operator cannot quietly alter a department's ballot. The emergency powers are
  disabling the ELCOM account and (if D8 is approved) cancelling an election.
- A cross-department access attempt returns **404**, not 403, so resource IDs from other
  departments cannot be confirmed.

---

## 5. Database ERD

```mermaid
erDiagram
    DEPARTMENTS ||--o| USERS : "has ELCOM account"
    DEPARTMENTS ||--o{ ELECTIONS : owns
    USERS ||--o{ SESSIONS : has
    USERS ||--o{ PASSWORD_RESET_TOKENS : has
    ELECTIONS ||--o{ POSITIONS : has
    POSITIONS ||--o{ CANDIDATES : has
    ELECTIONS ||--o| VOTER_FORMS : has
    VOTER_FORMS ||--o{ VOTER_FORM_FIELDS : has
    ELECTIONS ||--o{ VOTER_SUBMISSIONS : collects
    VOTER_SUBMISSIONS ||--o| VOTING_ENTITLEMENTS : grants
    ELECTIONS ||--o{ VOTING_ENTITLEMENTS : scopes
    ELECTIONS ||--o{ BALLOTS : receives
    BALLOTS ||--|{ BALLOT_CHOICES : contains
    POSITIONS ||--o{ BALLOT_CHOICES : "for"
    CANDIDATES ||--o{ BALLOT_CHOICES : "selects"
    ELECTIONS ||--o| ELECTION_RESULTS : produces
    ELECTION_RESULTS ||--|{ RESULT_ENTRIES : contains
    ELECTIONS ||--o{ TURNOUT_SNAPSHOTS : samples
    ELECTIONS ||--o{ VOTE_REJECTION_EVENTS : counts
    USERS ||--o{ AUDIT_LOGS : performs

    DEPARTMENTS {
        uuid id PK
        text name
        varchar code UK
        text management_name
        text matric_pattern
        bool is_active
    }
    USERS {
        uuid id PK
        citext username UK
        text password_hash
        enum role
        uuid department_id FK "NULL for SYSTEM_ADMIN"
        bool is_active
        bool must_change_password
    }
    ELECTIONS {
        uuid id PK
        uuid department_id FK
        varchar department_code "snapshot"
        text title
        smallint year
        varchar slug UK
        enum voting_mode
        enum status
        timestamptz opens_at
        timestamptz closes_at
    }
    POSITIONS {
        uuid id PK
        uuid election_id FK
        text title
        smallint max_selections
        bool allow_abstain
    }
    CANDIDATES {
        uuid id PK
        uuid election_id FK
        uuid position_id FK
        text full_name
        varchar matric_normalized
    }
    VOTER_SUBMISSIONS {
        uuid id PK
        uuid election_id FK
        varchar matric_normalized
        text full_name
        jsonb answers
        enum status
        bytea voting_code_hmac
    }
    VOTING_ENTITLEMENTS {
        uuid id PK
        uuid election_id FK
        uuid submission_id FK
        varchar matric_normalized
        enum status "AVAILABLE|CONSUMED|REVOKED"
    }
    BALLOTS {
        uuid id PK "random v4, no timestamp"
        uuid election_id FK
    }
    BALLOT_CHOICES {
        bigint id PK
        uuid ballot_id FK
        uuid election_id FK
        uuid position_id FK
        uuid candidate_id FK "nullable"
        enum kind
    }
    ELECTION_RESULTS {
        uuid id PK
        uuid election_id FK
        enum status
        char ballot_digest
        char result_hash
        jsonb snapshot
    }
    RESULT_ENTRIES {
        uuid id PK
        uuid result_id FK
        uuid position_id
        uuid candidate_id
        int votes
        bool is_winner
        bool is_tie
    }
    AUDIT_LOGS {
        bigint id PK
        timestamptz occurred_at
        text action
        jsonb metadata
        char prev_hash
        char hash
    }
```

There is **no edge from `BALLOTS` or `BALLOT_CHOICES` to `VOTER_SUBMISSIONS` or
`VOTING_ENTITLEMENTS`**. That gap is the separation boundary.

---

## 6. Database table specification

Conventions: UUID primary keys from `gen_random_uuid()` (v4, not time-ordered). All timestamps
are `timestamptz`, stored in UTC and displayed as `Africa/Lagos`. Enums are PostgreSQL enums.
Every FK is `ON DELETE RESTRICT` unless stated otherwise. Extensions: `pgcrypto`, `citext`,
`pg_trgm`.

### 6.1 `departments`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| name | text NOT NULL | "Information Technology" |
| code | varchar(10) NOT NULL UNIQUE | `CHECK (code ~ '^[A-Z]{2,10}$')`, e.g. `IFT` |
| management_name | text NOT NULL | "NAITS" |
| matric_pattern | text NULL | Regex with a named group `(?P<dept>…)`; NULL → system default (§6.18) |
| is_active | bool NOT NULL default true | Inactive: login blocked, public pages hidden for new elections |
| created_at, updated_at | timestamptz | |

### 6.2 `users`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| username | citext UNIQUE NOT NULL | e.g. `NAITS` (case-insensitive) |
| password_hash | text NULL | Argon2id (PHC string). NULL until the account owner sets a password via the one-time setup/reset link (D10) — such an account cannot log in |
| role | enum(`SYSTEM_ADMIN`,`DEPARTMENT_ELCOM`) | |
| department_id | uuid FK NULL | |
| is_active | bool default true | |
| failed_login_count | int default 0 | Progressive lockout |
| locked_until | timestamptz NULL | |
| password_changed_at, last_login_at | timestamptz | |
| created_at, updated_at | timestamptz | |

Constraints:
- `CHECK ((role='SYSTEM_ADMIN' AND department_id IS NULL) OR (role='DEPARTMENT_ELCOM' AND department_id IS NOT NULL))`
- `UNIQUE (department_id) WHERE role='DEPARTMENT_ELCOM'` (one ELCOM account per department)

### 6.3 `sessions`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | Public "session id", shown in the active-sessions list and audit |
| user_id | uuid FK → users ON DELETE CASCADE | |
| token_hash | bytea UNIQUE | SHA-256 of the 256-bit random cookie token; the raw token is never stored |
| user_agent_summary | text | "Chrome on Android", for the session list only |
| created_at, last_seen_at, expires_at, revoked_at | timestamptz | Idle timeout 30 min (admin) / 2 h (ELCOM); absolute timeout 12 h |

### 6.4 `password_reset_tokens`
id, user_id FK, token_hash bytea UNIQUE, created_by (admin user id), expires_at (24 h), used_at.

### 6.5 `elections`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| department_id | uuid FK NOT NULL | **Set from the principal only** |
| department_code | varchar(10) NOT NULL | Snapshot at creation |
| accepted_codes | varchar(10)[] NOT NULL | Default `{department_code}`; aliases per D13 |
| matric_pattern | text NULL | Election override; NULL → department → system default |
| title | text NOT NULL | "NAITS General Election 2026" |
| year | smallint NOT NULL | |
| slug | varchar(40) UNIQUE | `ift-2026-k3x9qp` (public link) |
| description | text | |
| voting_mode | enum(`REGISTRY`,`OPEN`) NULL | NULL allowed only in DRAFT |
| open_mode_ack_at | timestamptz NULL | ELCOM acknowledged the OPEN-mode limitation warning |
| status | enum (§7) NOT NULL default `DRAFT` | Changes only via the transition service |
| opens_at, closes_at | timestamptz | `CHECK (closes_at > opens_at)` |
| scheduled_at, opened_at, closed_at, published_at, archived_at, cancelled_at | timestamptz | Lifecycle stamps |
| cancel_reason | text | |
| created_by | uuid FK users | |
| version | int | Optimistic concurrency for PATCH |
| created_at, updated_at | timestamptz | |

Indexes: `(department_id, year DESC)`, `(status, opens_at)`, `(status, closes_at)` for the scheduler.

### 6.6 `positions`
id, election_id FK, title, description, display_order smallint, `max_selections smallint default 1 CHECK (max_selections >= 1)`,
`allow_abstain bool`, `unopposed_rule enum('YES_NO','AUTO_ELECT')` (D5).
`UNIQUE(election_id, title)`, `UNIQUE(id, election_id)` (target of composite FKs).

### 6.7 `candidates`
id, election_id, position_id, full_name, ballot_name (optional nickname), matric_normalized NULL, level,
photo_path, manifesto (plain text, ≤ 5,000 chars), display_order, timestamps.
- `FOREIGN KEY (position_id, election_id) REFERENCES positions(id, election_id)`
- `UNIQUE(id, position_id)` (target for ballot_choices)
- `UNIQUE(election_id, matric_normalized) WHERE matric_normalized IS NOT NULL`: one position per person per election

### 6.8 `voter_forms`
id, election_id UNIQUE, title, description, `status enum('DRAFT','OPEN','CLOSED')`, opens_at, closes_at,
`auto_approve bool` (spec §11; D4), `schema_locked_at` (set on first submission; afterwards
only *new optional* fields can be added), timestamps.

### 6.9 `voter_form_fields`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| form_id | uuid FK | |
| field_key | varchar(40) | Slug, `UNIQUE(form_id, field_key)` |
| system_role | enum(`MATRIC`,`FULL_NAME`) NULL | Reserved fields: created automatically, cannot be deleted. MATRIC is always required |
| field_type | enum(`TEXT`,`NUMBER`,`PHONE`,`EMAIL`,`DROPDOWN`,`RADIO`,`CHECKBOX`,`TEXTAREA`) | |
| label, placeholder, help_text | text | |
| required | bool | Phone/email default **optional** |
| options | jsonb | For DROPDOWN/RADIO/CHECKBOX: `[{"value":"100","label":"100 Level"}]` |
| validation | jsonb | `{min_length,max_length,pattern,min,max}`, checked server-side |
| is_sensitive | bool | Default true for PHONE/EMAIL → masked in dashboards |
| display_order | smallint | |

The same form definition is reused as the **OPEN-mode check-in form**, so there is one builder
for both modes.

### 6.10 `voter_submissions`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| election_id | uuid FK | |
| source | enum(`REGISTRY_FORM`,`OPEN_CHECKIN`) | |
| matric_raw | varchar(40) | As typed |
| matric_normalized | varchar(40) | §8.2 |
| full_name | text | |
| level | varchar(10) NULL | If collected |
| answers | jsonb | Custom fields keyed by `field_key`; validated against the field definitions |
| status | enum(`PENDING`,`ELIGIBLE`,`REJECTED`) | |
| disputed | bool default false | For voters who already voted and were later challenged (R3) |
| rejection_reason | text | |
| reviewed_by, reviewed_at | | |
| voting_code_hmac | bytea NULL | HMAC-SHA256(pepper, election_id ‖ code) |
| code_reissue_count | smallint default 0 | |
| created_at, updated_at | timestamptz | |

- `UNIQUE(election_id, matric_normalized) WHERE status <> 'REJECTED'`. This blocks duplicates while letting the real student re-register after an impostor's entry is rejected.
- Indexes: `(election_id, status)`, GIN trigram on `full_name`, btree on `matric_normalized`.

### 6.11 `voting_entitlements`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| election_id | uuid FK | |
| submission_id | uuid FK UNIQUE | |
| matric_normalized | varchar(40) | Duplicated so the uniqueness rule is enforced here |
| status | enum(`AVAILABLE`,`CONSUMED`,`REVOKED`) | |
| created_at | timestamptz | Time of *eligibility*, not of voting |

- `UNIQUE(election_id, matric_normalized) WHERE status <> 'REVOKED'` is the **one-vote guarantee**.
- **Deliberately no `consumed_at` column** (§10).

### 6.12 `ballots`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | `gen_random_uuid()` (random v4) |
| election_id | uuid FK | |

`UNIQUE(id, election_id)`. **No timestamps, no voter reference, no session/IP.**
Trigger `ballots_insert_guard`: rejects INSERT unless `elections.status = 'OPEN'`.
Trigger `forbid_update_delete`: rejects UPDATE and DELETE.

### 6.13 `ballot_choices`
| Column | Type | Notes |
|---|---|---|
| id | bigint identity PK | Physical order is scrubbed at seal (§10.4) |
| ballot_id, election_id | | `FK (ballot_id, election_id) → ballots(id, election_id)` |
| position_id | uuid | `FK (position_id, election_id) → positions(id, election_id)` |
| candidate_id | uuid NULL | `FK (candidate_id, position_id) → candidates(id, position_id)` |
| kind | enum(`CANDIDATE`,`ABSTAIN`,`NO`) | `NO` = vote against an unopposed candidate (D5) |

- `CHECK ((kind='ABSTAIN') = (candidate_id IS NULL))`
- `UNIQUE NULLS NOT DISTINCT (ballot_id, position_id, candidate_id)`
- Same update/delete prohibition as `ballots`.

Because of the composite FKs, **the database itself refuses a choice whose candidate belongs to a
different position or election**, even if application validation has a bug.

### 6.14 `vote_rejection_events`
election_id, reason enum (`NOT_OPEN`,`WRONG_DEPARTMENT`,`BAD_MATRIC_FORMAT`,`NOT_ELIGIBLE`,
`BAD_CODE`,`ALREADY_VOTED`,`INVALID_BALLOT`,`SESSION_EXPIRED`), occurred_at.
**No identity, no IP.** Feeds "invalid/rejected attempt" statistics (spec §17).

### 6.15 `turnout_snapshots`
election_id, taken_at, eligible_count, voted_count. The worker writes one every 5 min while the
election is OPEN. This gives the turnout timeline without per-vote timestamps or a hot counter row.

### 6.16 `election_results` / `result_entries`
`election_results`: id, election_id UNIQUE, `status enum('DRAFT','VERIFIED','PUBLISHED')`,
total_ballots, eligible_count (NULL in OPEN mode), consumed_count, ballot_digest char(64),
result_hash char(64), snapshot jsonb (the full canonical result document including position and
candidate names), tally_version, computed_at, verified_by, verified_at, verification_note,
published_by, published_at.

`result_entries`: id, result_id FK, position_id, candidate_id NULL, kind, votes int, rank,
is_winner, is_tie. `UNIQUE(result_id, position_id, candidate_id, kind)`.

Trigger: once `election_results.status = 'PUBLISHED'`, UPDATE/DELETE on the row and its entries
is rejected.

### 6.17 `audit_logs`
| Column | Type | Notes |
|---|---|---|
| id | bigint identity PK | |
| occurred_at | timestamptz | |
| actor_type | enum(`SYSTEM_ADMIN`,`DEPARTMENT_ELCOM`,`SYSTEM`) | |
| actor_user_id, actor_session_id | uuid NULL | Session id distinguishes devices on the shared ELCOM account |
| ip_address | inet NULL | Admin/ELCOM actions only; never voters |
| department_id, election_id | uuid NULL | For scoping and filtering |
| action | text | Dotted verb, e.g. `election.opened`, `registry.exported` |
| target_type, target_id | | |
| metadata | jsonb | Changed fields (before/after) for config; **never ballot choices, codes, passwords or tokens** |
| request_id | uuid | Correlates with application logs |
| prev_hash, hash | char(64) | `hash = SHA256(prev_hash ‖ canonical_json(row))` |

Append-only (grants and trigger). Inserts take a transaction-scoped advisory lock so the chain is
serialized. Audit volume is low because voters never generate audit rows.

### 6.18 `system_settings`
key text PK, value jsonb, updated_by, updated_at.
Examples: `default_matric_pattern`, `pii_retention_days`, `rate_limits`, `branding`.

Default matric pattern (overridable per department or election):
```
^(?P<dept>[A-Z]{2,6})(?P<entry>(?:/[0-9]{2}[A-Z]{1,2}){1,2})/(?P<serial>[0-9]{3,6})$
```
One or two entry segments are accepted. Validated against the real samples supplied at approval:

| Sample | dept | entry | serial |
|---|---|---|---|
| `IFT/23U/1234` | IFT | `/23U` | 1234 |
| `CSC/24U/1821` | CSC | `/24U` | 1821 |
| `ACC/20D/1992` | ACC | `/20D` | 1992 |
| `AGR/23U/21U/4174` | AGR | `/23U/21U` | 4174 |

---

## 7. Election state machine

```mermaid
stateDiagram-v2
    [*] --> DRAFT: create (ELCOM)
    DRAFT --> SCHEDULED: schedule (ELCOM, passes readiness checks)
    SCHEDULED --> DRAFT: unschedule (ELCOM, only before opens_at)
    SCHEDULED --> OPEN: opens_at reached (worker) / open now (ELCOM)
    OPEN --> OPEN: extend closes_at (ELCOM, audited)
    OPEN --> CLOSED: closes_at reached (worker) / close early (ELCOM, reason required)
    CLOSED --> RESULTS_PENDING: tally + seal complete (worker, automatic)
    RESULTS_PENDING --> RESULTS_VERIFIED: verify (ELCOM; re-tally must match)
    RESULTS_VERIFIED --> PUBLISHED: publish (ELCOM; ballot digest re-checked)
    PUBLISHED --> ARCHIVED: archive (ELCOM/Admin, or auto after N days)
    DRAFT --> [*]: delete (no submissions)
    SCHEDULED --> CANCELLED: cancel (reason)
    OPEN --> CANCELLED: cancel (reason)
    CLOSED --> CANCELLED
    RESULTS_PENDING --> CANCELLED
    RESULTS_VERIFIED --> CANCELLED
    CANCELLED --> [*]
    ARCHIVED --> [*]
```

### 7.1 What each state allows

| State | Config editable | Registration | Voting | Tally visible | Public page |
|---|---|---|---|---|---|
| DRAFT | ✅ all | ✅ if form open (D3) | ❌ | ❌ | ❌ (registration link only) |
| SCHEDULED | ❌ (unschedule to edit) | ✅ if form open | ❌ | ❌ | ✅ info + candidates |
| OPEN | ❌ (extend closes_at only) | ❌ frozen (D3) | ✅ | ❌ turnout only | ✅ |
| CLOSED | ❌ | ❌ | ❌ | ❌ (transient, seconds) | ✅ "counting" |
| RESULTS_PENDING | ❌ | ❌ | ❌ | ELCOM + Admin | ✅ "awaiting verification" |
| RESULTS_VERIFIED | ❌ | ❌ | ❌ | ELCOM + Admin | ✅ "awaiting publication" |
| PUBLISHED | ❌ | ❌ | ❌ | everyone | ✅ results |
| ARCHIVED | ❌ | ❌ | ❌ | everyone | ✅ history |
| CANCELLED | ❌ | ❌ | ❌ | ❌ (ballots retained, never tallied publicly) | ✅ "cancelled: reason" |

### 7.2 Readiness checks for `schedule`
- voting_mode set. If OPEN: `open_mode_ack_at` is set (the ELCOM saw and accepted the warning).
- `opens_at > now() + 5 min`, `closes_at > opens_at`.
- ≥ 1 position. Each position has ≥ 1 candidate. Every position with `max_selections > 1` has more candidates than `max_selections`, or abstain is allowed.
- REGISTRY: a voter form exists and its registration window ends at or before `opens_at`.
- Matric pattern compiles and contains a `dept` group.

### 7.3 Transition implementation
- A single `ElectionLifecycleService.transition(election_id, action, principal, payload)` holds a table of `(from_state, action) → (to_state, guard, side_effects)`.
- Each transition runs `SELECT … FROM elections WHERE id = :id FOR UPDATE`, checks the guard, then `UPDATE … WHERE id = :id AND status = :expected`, writes the audit row and commits.
- There are no generic `PATCH status` endpoints. `status` is not accepted in any request schema.
- Worker transitions use the same service with `principal = SYSTEM` and are idempotent: if the state was already changed by the ELCOM, the worker does nothing.
- Time comparisons use DB `clock_timestamp()`, not `now()`, because `now()` is frozen at transaction start. They never use client time.

---

## 8. Voter registration flow (REGISTRY mode)

### 8.1 Sequence

```mermaid
sequenceDiagram
    autonumber
    actor S as Student
    participant W as Web (/e/{slug}/register)
    participant API
    participant DB as PostgreSQL

    S->>W: open registration link
    W->>API: GET /public/elections/{slug}/registration-form
    API-->>W: form fields (only if form OPEN and window active)
    S->>W: fill matric, name, level, optional phone/email, custom fields
    W->>API: POST /public/elections/{slug}/registrations
    API->>API: rate-limit (IP generous, matric strict)
    API->>API: validate every field vs definition (server-side)
    API->>API: normalize matric, match pattern, dept ∈ accepted_codes
    API->>API: generate voting code (60-bit), HMAC it
    API->>DB: BEGIN; INSERT voter_submissions (status = auto_approve ? ELIGIBLE : PENDING)
    alt duplicate matric (unique violation)
        API-->>W: 409 "already registered — contact ELCOM if this wasn't you"
    else auto-approve
        API->>DB: INSERT voting_entitlements (AVAILABLE)
    end
    API->>DB: COMMIT
    API-->>W: 201 {status, voting_code (shown ONCE)}
    W-->>S: "Save this code: K7QM-4XPD-2NRA" (+ download / screenshot prompt)
```

ELCOM review (manual mode): `PENDING → ELIGIBLE` creates the entitlement in the same
transaction. `PENDING/ELIGIBLE → REJECTED` revokes an unused entitlement (`AVAILABLE → REVOKED`)
in the same transaction. Rejecting a voter whose entitlement is `CONSUMED` is **refused**. The
ELCOM can only mark them `disputed`. Every review action is audited.

Lost code: the ELCOM verifies the student in person, then calls `reissue-code`. A new code is
shown once to the ELCOM, the old HMAC is replaced, `code_reissue_count` is incremented and the
action is audited. This only works while the entitlement is still `AVAILABLE`.

### 8.2 Matric normalization (single shared function, property-tested)

1. Unicode NFKC, then `strip()`.
2. Uppercase.
3. Map separators `\`, `|`, `-`, `.`, and whitespace-around-separators to `/`. Remove all remaining whitespace.
4. Collapse repeated `/` and strip leading/trailing `/`.
5. Match against the effective pattern. Extract the `dept` group.
6. Require `dept ∈ election.accepted_codes`.

Examples: ` ift / 23u / 1234 ` → `IFT/23U/1234` ✅ · `IFT\23U\1234` → `IFT/23U/1234` ✅ ·
`CSC/23U/1234` in an IFT election → `WRONG_DEPARTMENT` ❌.

Whether `-` counts as a separator is configurable in case some department's format uses hyphens
inside a segment.

### 8.3 Status lookup
`POST /public/elections/{slug}/registrations/status` with `{matric, voting_code}` returns
`PENDING | ELIGIBLE | REJECTED (reason)`. It shows nothing without a correct code and is
rate-limited per matric.

---

## 9. Voting flow

Voting is two steps. **Check-in** proves the voter's right to vote and creates a short-lived
server-side voter session. **Cast** submits only the choices. The cast request body therefore
never contains the matric.

### 9.1 Check-in

```mermaid
sequenceDiagram
    autonumber
    actor S as Student
    participant API
    participant R as Redis
    participant DB as PostgreSQL

    S->>API: POST /public/elections/{slug}/check-in
    Note right of S: REGISTRY: {matric, voting_code}<br/>OPEN: {matric, full_name, configured fields}
    API->>API: rate-limit; normalize + pattern + dept code check
    API->>DB: SELECT election (status OPEN and opens_at ≤ clock < closes_at)
    alt REGISTRY
        API->>DB: SELECT submission+entitlement WHERE matric AND status ELIGIBLE
        API->>API: constant-time compare HMAC(code)
        Note over API: wrong code / not found → same generic error
        API->>API: entitlement CONSUMED → "already voted"
    else OPEN
        API->>DB: SELECT live entitlement for matric
        API->>API: exists → "a vote has already been cast with this matric"
    end
    API->>R: SET voter_session:{sha256(token)} = {election_id, entitlement_id | open identity} EX 900
    API-->>S: Set-Cookie mv_voter=token (HttpOnly, Secure, SameSite=Strict, Path=/api/v1/public/elections/{slug})
    API-->>S: ballot definition (positions, candidates, rules)
```

### 9.2 Cast (the critical transaction)

```mermaid
sequenceDiagram
    autonumber
    actor S as Student
    participant API
    participant R as Redis
    participant DB as PostgreSQL

    S->>API: POST /public/elections/{slug}/ballots {selections:[...]}
    API->>R: GET voter_session (missing/expired → 401 SESSION_EXPIRED)
    API->>API: Pydantic structural validation (extra=forbid, bounded sizes)
    API->>DB: BEGIN
    API->>DB: SELECT election FOR SHARE → status OPEN and within window, id == session.election_id
    API->>API: validate selections against election's positions/candidates (§9.3)
    alt REGISTRY
        API->>DB: UPDATE voting_entitlements SET status='CONSUMED'<br/>WHERE id=:eid AND election_id=:e AND status='AVAILABLE' RETURNING id
        Note over API,DB: 0 rows → ROLLBACK → 409 ALREADY_VOTED
    else OPEN
        API->>DB: INSERT voter_submissions (OPEN_CHECKIN, ELIGIBLE)
        API->>DB: INSERT voting_entitlements (CONSUMED) ON CONFLICT DO NOTHING RETURNING id
        Note over API,DB: no row → ROLLBACK → 409 ALREADY_VOTED
    end
    API->>DB: INSERT ballots (id = gen_random_uuid(), election_id)
    API->>DB: INSERT ballot_choices (...)  -- composite FKs re-verify membership
    API->>DB: COMMIT
    API->>R: DEL voter_session
    API-->>S: 201 {"status":"RECORDED"}  (no ballot id, no choices echoed)
```

On any failure the whole transaction rolls back, so nothing is partially written. The rejection
reason is then recorded in `vote_rejection_events` in a **separate** transaction with no identity.

### 9.3 Ballot validation (server-side, before touching the entitlement)

The checks from spec §16, in order:

1. Election exists, `slug` matches `session.election_id` → else 404/403.
2. `status = OPEN` and `opens_at ≤ clock_timestamp() < closes_at` → else `ELECTION_NOT_OPEN`.
3. Election department equals the department the voter checked in for (implicit: the session is bound to the election id).
4. Voter session valid (authorized).
5. Entitlement unused (atomic UPDATE above).
6. Every `position_id` belongs to the election. **Every position appears exactly once**, with no missing and no extra positions.
7. Every `candidate_id` belongs to the election **and** to that position.
8. `1 ≤ len(candidate_ids) ≤ max_selections`, or `abstain: true` if `allow_abstain`. No duplicate candidates.
9. Unopposed positions: `YES`/`NO` per D5.
10. Body size and array lengths are bounded, and unknown fields are rejected.

The position/candidate set is immutable once the election leaves DRAFT, so it is cached in
process per election to keep the cast transaction short.

### 9.4 Request shape

```json
{
  "selections": [
    { "position_id": "6f1c…", "candidate_ids": ["a3e9…"] },
    { "position_id": "9b20…", "abstain": true },
    { "position_id": "c771…", "candidate_ids": ["d0aa…"], "decision": "YES" }
  ]
}
```

### 9.5 Duplicate-vote safety under concurrency

PostgreSQL `READ COMMITTED` plus the conditional `UPDATE … WHERE status='AVAILABLE'` gives
exactly-once semantics. Two concurrent transactions on the same entitlement serialize on the row
lock. The second one re-evaluates the `WHERE` against the committed `CONSUMED` row, matches 0 rows
and rolls back. OPEN mode relies on the partial unique index instead. The ballot insert sits in
the same transaction, so a ballot cannot exist without a consumed entitlement and the reverse is
also impossible (invariant 7). This is verified by concurrency tests (§19).

---

## 10. Separated ballot architecture

### 10.1 What is stored where

| Data | Location | Linked to identity? |
|---|---|---|
| Who registered / checked in | `voter_submissions` | yes (it is the identity) |
| Whether they voted | `voting_entitlements.status` | yes, but **no time** |
| What was chosen | `ballots` + `ballot_choices` | **no**: random UUID, no timestamp, no FK to the voter |
| When votes happened (aggregate) | `turnout_snapshots` (5-min samples) | no |
| Failed attempts | `vote_rejection_events` | no |

### 10.2 Linkage channels and how each is closed

| Channel | Mitigation |
|---|---|
| Ballot has voter id | No such column; no FK |
| Ballot timestamp vs entitlement timestamp | Neither stores a vote time |
| Sequential / time-ordered ballot ids | UUIDv4 only. `ballot_choices.id` is internal and never exposed |
| Live tally + live voted list (ELCOM watching) | **No tally before CLOSED** for any role |
| Ballot id receipt shown to voter | No receipt ID. Confirmation says "recorded" only. This also reduces vote-selling proof |
| Application logs | Request bodies never logged. Cast and check-in log lines contain no matric. Error reporters scrub bodies |
| Nginx access logs | Contain IP + path + time for both check-in and cast, but **no content**. Short retention (14 days) |
| PostgreSQL logs | `log_statement=none`, `log_parameter_max_length=0` for the app role |
| Audit logs | Voters never produce audit rows. ELCOM/Admin actions never include choices |
| DB internals: `xmin` (same transaction id on entitlement and ballot), heap order, dead tuples | Post-close **seal** (§10.4) |
| WAL archives and backups taken during voting | Encrypted, access-restricted, retention-limited (D12). **Residual risk** |
| Live server/DB operator during voting | **Residual risk.** Inherent without a cryptographic protocol (§16) |

### 10.3 What we claim, and do not claim

We claim **strong application-level separation**. Within the application, nobody (ELCOM, System
Admin, public) can determine how a given voter voted, and the stored data does not record it.

We do **not** claim cryptographic anonymity or end-to-end verifiability. Someone with root or
superuser access to the live system during voting could log or correlate votes. Protecting
against that requires blind signatures or mixnets, which are out of scope for the MVP.

### 10.4 Post-close seal (run by the worker before tally)
1. `UPDATE voting_entitlements SET status = status WHERE election_id = :e`, and in OPEN mode the same for `voter_submissions`. All rows then share one new `xmin`, which erases per-vote transaction ids.
2. Rewrite `ballots` and `ballot_choices` for the election in random order (maintenance role, inside the seal procedure). This erases insertion order.
3. `VACUUM` the touched tables so dead tuple versions are removed.
4. Record `election.sealed_at`.

---

## 11. Results architecture

### 11.1 Pipeline

```
OPEN ──close──▶ CLOSED ──worker: seal → integrity checks → tally──▶ RESULTS_PENDING
      ──ELCOM verify (re-tally, compare hash)──▶ RESULTS_VERIFIED
      ──ELCOM publish (re-check ballot digest)──▶ PUBLISHED (immutable)
```

1. **Close.** The lifecycle service takes `FOR UPDATE` on the election row. It waits for in-flight casts holding `FOR SHARE` to commit, then flips to CLOSED. Any cast arriving later sees CLOSED and is rejected. Every ballot is therefore either fully in or fully out.
2. **Integrity checks (worker).** `count(ballots) == count(CONSUMED entitlements)`. Every ballot has exactly one choice-set per position. Any failure blocks the transition and raises an alert to Admin and ELCOM.
3. **Tally.** A single `GROUP BY position_id, candidate_id, kind` over `ballot_choices`. This takes milliseconds for thousands of ballots, so no async queue is needed.
4. **Winners.** Plurality per position (top `max_selections`). A tie at the cut-off sets `is_tie` and declares **no winner** for that slot (D6). For an unopposed YES/NO position, the candidate wins if YES > NO (D5).
5. **Digests.**
   - `ballot_digest = SHA256(sorted lines "ballot_id|position_id|candidate_id|kind")`
   - `result_hash = SHA256(canonical_json(result document incl. ballot_digest, election id, counts))`
6. **Verify (ELCOM).** The server re-runs the tally and compares it to the draft. It must be identical. The ELCOM sees totals, the turnout reconciliation and tie flags, and can add a verification note (for example how a tie was resolved off-platform). The result status becomes VERIFIED.
7. **Publish (ELCOM).** The server recomputes `ballot_digest` and requires a match with the verified one. The result status becomes PUBLISHED, `published_at` is stamped, and the public page shows results plus `result_hash`.

### 11.2 Immutability of published results
- The app DB role has `INSERT, SELECT` only on `ballots` and `ballot_choices`, and on `result_entries` after publish (enforced by trigger).
- `forbid_update_delete` triggers apply to ballots, choices, audit logs and published results.
- `result_hash` is public, so any later alteration is detectable by comparison.
- Published state appears in the hash-chained audit log (`results.published` with `result_hash`).
- There is no "unpublish" transition. Corrections require CANCELLED (if approved) plus a new election, and both stay on record.

### 11.3 Statistics produced
Total ballots, votes per position and candidate, abstentions and NO votes per position, turnout
(REGISTRY: consumed ÷ eligible; OPEN: absolute count only, since the denominator is unknown),
registry stats (submitted/pending/eligible/rejected/disputed), the rejected-attempt breakdown by
reason, and the turnout timeline from snapshots.

---

## 12. API architecture

### 12.1 Conventions
- Base path `/api/v1`. JSON only. OpenAPI generated by FastAPI, and the TS client is generated from it.
- Namespaced by **audience** instead of the spec's flat `/elections`. This is the one deliberate deviation. Each router gets one authorization dependency at mount time (`require_admin`, `require_elcom`, none for public), so an endpoint cannot be "forgotten" by the auth layer, and public and admin surfaces never share handlers.
- ELCOM routes never take a department parameter. The department is `principal.department_id`.
- All request schemas use `model_config = ConfigDict(extra="forbid")`.
- Pagination: `?page=&page_size=` (max 100). List responses carry `{items,total,page,page_size}`.
- Error envelope: `{"error":{"code":"ELECTION_NOT_OPEN","message":"…","details":{…}}}`.
- Optimistic concurrency on PATCH via `If-Match: <version>`.
- Lifecycle changes are **action endpoints** (`POST …/open`), never `PATCH status`.

### 12.2 Auth — `/api/v1/auth`
| Method | Path | Notes |
|---|---|---|
| POST | `/auth/login` | `{username,password}` → sets `mv_session` + `mv_csrf` cookies. Generic failure message; progressive lockout |
| POST | `/auth/logout` | Revokes current session |
| GET | `/auth/me` | `{id, username, role, department:{id,name,code,management_name}}` |
| POST | `/auth/change-password` | `{current_password,new_password}`; revokes other sessions |
| POST | `/auth/reset-password` | `{token,new_password}` (from admin-issued link; D10) |
| GET | `/auth/sessions` | Active sessions of this account |
| DELETE | `/auth/sessions/{id}` | Revoke one session |

### 12.3 System Admin — `/api/v1/admin` (role SYSTEM_ADMIN)
| Method | Path | Notes |
|---|---|---|
| GET | `/admin/dashboard` | Department overview cards, active elections, alerts |
| GET / POST | `/admin/departments` | POST `{name, code, management_name, username}` creates department + ELCOM account and returns a one-time password-setup link |
| GET / PATCH | `/admin/departments/{id}` | Code change audited with before/after |
| POST | `/admin/departments/{id}/deactivate` · `/activate` | |
| POST | `/admin/departments/{id}/account/reset-password` | Revokes all sessions; returns a one-time link (shown once) |
| POST | `/admin/departments/{id}/account/disable` · `/enable` · `/revoke-sessions` | |
| GET | `/admin/elections` | Filters: department, status, year |
| GET | `/admin/elections/{id}` | Includes positions, candidates, lifecycle stamps |
| GET | `/admin/elections/{id}/voters` | Masked contact fields |
| POST | `/admin/elections/{id}/voters/{sid}/reveal` | Audited reveal of masked fields |
| GET | `/admin/elections/{id}/voters/export` | Audited CSV |
| GET | `/admin/elections/{id}/turnout` | Live counts + snapshots |
| GET | `/admin/elections/{id}/results` | 404 before RESULTS_PENDING |
| POST | `/admin/elections/{id}/cancel` | `{reason}`: emergency only (D8) |
| POST | `/admin/elections/{id}/archive` | |
| GET | `/admin/candidates` | Cross-election search (history) |
| GET | `/admin/audit-logs` | Filters: actor, department, `election_id`, action prefix, date |
| GET | `/admin/audit-logs/verify` | Recomputes the hash chain and reports the first break, if any |
| GET | `/admin/reports/{type}` | `department-history`, `registry-oversight`, `participation` |
| GET / PATCH | `/admin/settings` | |

### 12.4 Department ELCOM — `/api/v1/elcom` (role DEPARTMENT_ELCOM, own department implied)
| Method | Path | Notes |
|---|---|---|
| GET | `/elcom/dashboard` | Department, current election card (status, voters, votes, positions, candidates) |
| GET / POST | `/elcom/elections` | POST `{title, year, description}`; `department_id` is not accepted |
| GET / PATCH / DELETE | `/elcom/elections/{id}` | PATCH `{title, description, voting_mode, opens_at, closes_at, matric_pattern?}` (DRAFT only) |
| POST | `/elcom/elections/{id}/acknowledge-open-mode` | Records the OPEN-mode warning acknowledgment |
| GET | `/elcom/elections/{id}/readiness` | Checklist for DRAFT → SCHEDULED (`{ready, checks[]}`) |
| GET / POST | `/elcom/elections/{id}/positions` | |
| PATCH / DELETE | `/elcom/elections/{id}/positions/{pid}` | |
| POST | `/elcom/elections/{id}/positions/reorder` | `{ordered_ids:[…]}` |
| POST | `/elcom/elections/{id}/positions/copy-from/{other_id}` | Other election must be own department |
| GET / POST | `/elcom/elections/{id}/candidates` | POST `{position_id, full_name, …}`; position must belong to this election |
| PATCH / DELETE | `/elcom/elections/{id}/candidates/{cid}` | |
| PUT | `/elcom/elections/{id}/candidates/{cid}/photo` | multipart, ≤ 2 MB, re-encoded |
| GET / PUT | `/elcom/elections/{id}/voter-form` | PUT replaces field list (reserved fields preserved; locked after first submission) |
| POST | `/elcom/elections/{id}/voter-form/open` · `/close` | |
| GET | `/elcom/elections/{id}/voters` | `?status=&voted=&level=&q=` (matric/name), masked contact fields |
| GET | `/elcom/elections/{id}/voters/summary` | total/pending/eligible/rejected/voted/not-voted |
| POST | `/elcom/elections/{id}/voters/{sid}/approve` · `/reject` · `/dispute` · `/reissue-code` · `/reveal` | |
| POST | `/elcom/elections/{id}/voters/bulk` | `{action:"approve"\|"reject", ids:[…], reason?}` |
| GET | `/elcom/elections/{id}/voters/export` | Audited CSV, formula-escaped |
| POST | `/elcom/elections/{id}/schedule` · `/unschedule` · `/open` · `/extend` · `/close` · `/cancel` · `/archive` | Lifecycle actions; `close`/`cancel` require `{reason}`; `extend` requires `{closes_at}` |
| GET | `/elcom/elections/{id}/turnout` | Live counts + timeline (no tally) |
| GET | `/elcom/elections/{id}/results` | Available from RESULTS_PENDING |
| POST | `/elcom/elections/{id}/results/verify` | `{note?}` |
| POST | `/elcom/elections/{id}/results/publish` | |
| GET | `/elcom/elections/{id}/reports/{type}` | `results-pdf`, `turnout`, `registry-stats` |
| GET | `/elcom/history` | Past elections, winners, candidates |
| GET | `/elcom/audit-logs` | Own department only |

### 12.5 Public — `/api/v1/public` (no auth; rate-limited)
| Method | Path | Notes |
|---|---|---|
| GET | `/public/elections` | Currently scheduled/open/published elections (non-DRAFT) |
| GET | `/public/elections/{slug}` | Info, status, mode, positions + candidates |
| GET | `/public/elections/{slug}/registration-form` | Only while registration open |
| POST | `/public/elections/{slug}/registrations` | Returns voting code once |
| POST | `/public/elections/{slug}/registrations/status` | `{matric, voting_code}` |
| POST | `/public/elections/{slug}/check-in` | Sets voter session cookie, returns ballot definition |
| POST | `/public/elections/{slug}/ballots` | Cast |
| GET | `/public/elections/{slug}/results` | PUBLISHED/ARCHIVED only; includes `result_hash` |
| GET | `/public/departments/{code}/history` | Published elections for a department |

---

## 13. Frontend architecture

### 13.1 Principles
- Next.js App Router + TypeScript + Tailwind, with shadcn/ui (Radix) for accessible primitives.
- **The UI is not a security boundary.** `proxy.ts` (Next 16's renamed middleware) only redirects unauthenticated users for UX. Layouts call `/auth/me` and redirect on role mismatch, but every API call is authorized server-side.
- No Next.js API routes or server actions touching data. One backend owns all rules.
- Data fetching: React Server Components for public pages (fast first paint on mobile data). TanStack Query for dashboards (polling turnout every 15 s while OPEN).
- Forms: react-hook-form + zod mirrors server rules for UX only. The typed API client is generated from OpenAPI (`openapi-typescript`).
- **Voter pages are mobile-first and light.** Most students will vote on phones over mobile data, so the target is < 150 KB JS on vote pages, no heavy charts, and candidate photos served as small WebP.
- Rich text: none. Manifestos and labels render as plain text, so `dangerouslySetInnerHTML` is never needed.

### 13.2 Route map

```
PUBLIC (no auth)
/                                   landing: current & upcoming elections
/e/[slug]                           election info, candidates, status
/e/[slug]/register                  registry form (REGISTRY, window open)
/e/[slug]/register/done             voting code shown once (+ save/download)
/e/[slug]/register/status           check registration status (matric + code)
/e/[slug]/vote                      check-in (matric + code | OPEN-mode fields)
/e/[slug]/vote/ballot               ballot, one position per step
/e/[slug]/vote/review               review all selections → confirm
/e/[slug]/vote/done                 "Your vote has been recorded"
/e/[slug]/results                   published results + result hash
/history/[deptCode]                 department's published elections

AUTH
/login
/reset-password/[token]

SYSTEM ADMIN  (/admin, role SYSTEM_ADMIN)
/admin                              dashboard: department cards, active elections, alerts
/admin/departments                  list, create
/admin/departments/[id]             tabs: Overview | Elections | History | Account
/admin/elections                    all elections (filters)
/admin/elections/[id]               tabs: Overview | Positions & Candidates | Voters | Turnout | Results | Audit
/admin/candidates                   cross-election search (name / matric)
/admin/voters                       election picker → registry (read-only)
/admin/results                      published & pending results
/admin/audit                        audit log + chain verification
/admin/accounts                     ELCOM accounts: status, sessions, reset
/admin/reports
/admin/settings
/admin/profile

DEPARTMENT ELCOM  (/elcom, role DEPARTMENT_ELCOM)
/elcom                              overview + current election card
/elcom/elections                    list, create
/elcom/elections/[id]               overview + lifecycle action bar
/elcom/elections/[id]/ballot        positions & candidates on one screen (implemented Phase 2)
/elcom/elections/[id]/voter-form    form builder (drag ordering, field editor, preview)
/elcom/elections/[id]/registry      summary chips, search, filter, review, export
/elcom/elections/[id]/settings      voting mode (+ OPEN-mode warning modal), dates, matric rules
/elcom/elections/[id]/monitor       live turnout (no tally)
/elcom/elections/[id]/results       review → verify → publish
/elcom/elections/[id]/reports
/elcom/history                      past elections, winners, candidates
/elcom/profile                      password, active sessions
```

### 13.3 Key UX safeguards
- The OPEN-mode modal must be acknowledged before schedule. It reads: *"Open mode checks only that the matric number has this department's code. It does not verify that the student exists or is enrolled. Anyone who knows or guesses a valid-looking matric number can vote with it, and the real student will then be blocked."*
- Destructive or irreversible actions (schedule, close early, publish, cancel) use a typed-confirmation dialog showing the consequences.
- The ballot review screen lists every position before final submit. After submit there is no back navigation into the ballot.
- Voting code screen: large monospace code, a "Download as image" button, and an explicit warning that it cannot be shown again.

---

## 14. Backend architecture

### 14.1 Module structure

```
backend/
├── app/
│   ├── main.py                     # app factory, router mounting, middleware
│   ├── core/
│   │   ├── config.py               # pydantic-settings; all secrets from env
│   │   ├── db.py                   # engine, session-per-request, transaction helpers
│   │   ├── security.py             # argon2id, HMAC, token generation, constant-time compare
│   │   ├── principal.py            # Principal dataclass; require_admin / require_elcom deps
│   │   ├── csrf.py, rate_limit.py, headers.py
│   │   ├── errors.py               # error codes + envelope
│   │   ├── matric.py               # normalization + pattern validation (pure functions)
│   │   └── logging.py              # structured JSON logs, body redaction
│   ├── modules/
│   │   ├── auth/                   # router, service, schemas
│   │   ├── users/
│   │   ├── departments/
│   │   ├── elections/              # incl. lifecycle.py (state machine)
│   │   ├── positions/
│   │   ├── candidates/             # incl. media handling
│   │   ├── voter_registry/         # forms, fields, submissions, voting codes
│   │   ├── voting/                 # check-in, cast (the ONLY writer of entitlement consumption)
│   │   ├── ballots/                # ballot models, insert, tally queries, digest (no router)
│   │   ├── results/                # tally orchestration, verify, publish
│   │   ├── audit/                  # audit writer + chain verify
│   │   ├── reports/                # CSV/PDF exports
│   │   └── system_admin/           # admin dashboards/settings routers composing other services
│   ├── worker/
│   │   ├── main.py                 # loop: every 10 s
│   │   └── jobs.py                 # auto_open, auto_close, seal_and_tally, snapshot_turnout, purge_retention
│   └── cli.py                      # create-admin, verify-audit-chain, recount <election>
├── migrations/                     # Alembic (incl. triggers, grants, partial indexes)
├── tests/
│   ├── unit/  integration/  concurrency/  authz/
└── pyproject.toml
```

Each module contains `models.py`, `schemas.py`, `service.py` and (if exposed) `router.py`.
Routers stay thin and services hold the rules. A separate repository layer is not used because
SQLAlchemy already serves that role.

### 14.2 Boundary rules
- `voting` is the only module that writes `voting_entitlements.status` to `CONSUMED`. It calls `ballots.insert_ballot()` inside its own transaction.
- `ballots` has no router. Its read API is `tally(election_id)` and `digest(election_id)`, used only by `results` and only when status ≥ CLOSED.
- Department scoping goes through one helper, `get_owned_election(db, principal, election_id, for_update=False)`. It returns 404 when `principal.department_id` differs (admins pass through on read paths). Every ELCOM handler for a child resource (position, candidate, submission) loads the election through it first, then the child **filtered by `election_id`**.
- Every mutating service call writes its audit row in the **same transaction** as the change.

### 14.3 Database roles
| Role | Used by | Privileges |
|---|---|---|
| `mv_owner` | Alembic, worker maintenance (seal, vacuum) | Owner |
| `mv_app` | api, worker jobs | DML on most tables; **INSERT/SELECT only** on `ballots`, `ballot_choices`, `audit_logs`; no DDL |
| `mv_readonly` | optional reporting / backups | SELECT |

---

## 15. Security architecture

| Concern | Control |
|---|---|
| Transport | HTTPS only (Let's Encrypt or Cloudflare origin cert), HSTS (1 y, includeSubDomains), TLS 1.2+ |
| Passwords | Argon2id (argon2-cffi; m=64 MiB, t=3, p=2; tuned on the VPS to ~250 ms). Min 12 chars, breached/common-password list check |
| Sessions | Opaque 256-bit tokens; SHA-256 stored server-side; cookie `HttpOnly; Secure; SameSite=Strict; Path=/`; idle + absolute timeouts; rotated on login; all revoked on password change/reset/disable |
| CSRF | SameSite=Strict + double-submit token (`mv_csrf` cookie ↔ `X-CSRF-Token` header; token = HMAC(`CSRF_SECRET`, session id), so nothing extra is stored) + `Origin` check on all state-changing requests |
| Authorization | Router-level role dependency + `get_owned_election` scoping + child-by-parent filtering; 404 on cross-department access; authz test matrix |
| Mass assignment | `extra="forbid"` on all request schemas; `department_id`, `status`, `id`, audit fields never in input schemas |
| Input validation | Pydantic types and bounds; server-side form-field validation; matric normalization; request body cap at Nginx (1 MB; 2 MB on photo upload) |
| SQL injection | SQLAlchemy bound parameters only; no string-built SQL; lint rule against `text()` with f-strings |
| Voting codes | 60-bit random (Crockford base32, `XXXX-XXXX-XXXX`), HMAC-SHA256 with a pepper from env, constant-time compare, per-matric attempt limit |
| Rate limiting (Redis) | Login: 5/min per username + 20/min per IP, then exponential lockout. Check-in/status: 5 failures per matric per 15 min; 120/min per IP (campus NAT). Registration: 30/min per IP. Cast: 10/min per voter session |
| Bot abuse (optional) | Cloudflare Turnstile on registration and check-in (D14) |
| Headers | CSP (`default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'`), `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin`, `Permissions-Policy` minimal |
| Uploads | Images only; magic-byte check; re-encode with Pillow (strips EXIF and polyglots); random filenames; served by Nginx from a non-executable volume with a fixed content-type |
| Exports | CSV formula-injection escaping; audited with row count and filters; masked fields stay masked unless explicitly included (separate audit flag) |
| Secrets | `.env` on the server (mode 600) or Docker secrets: DB passwords, `SESSION_PEPPER`, `VOTING_CODE_PEPPER`, backup encryption key. Never in the repo |
| Logging | Structured JSON; request bodies never logged; authorization/cookie headers redacted; voter endpoints log no matric |
| Admin hardening | Optional TOTP 2FA (D11); optional IP allowlist for `/admin` at Nginx |
| Time | NTP-synced host; all election timing from DB `clock_timestamp()` |
| Dependencies | `pip-audit`, `npm audit`, Dependabot/Renovate; pinned versions; minimal base images |
| Host | UFW (22/80/443 only), SSH key-only + no root login, unattended security upgrades, fail2ban; Postgres/Redis not exposed outside the Docker network |

---

## 16. Threat model

Assets: ballot integrity, ballot secrecy, voter eligibility list, voter PII, ELCOM/admin
credentials, published results, availability during the voting window.

| # | Threat | Actor | Mitigations | Residual risk |
|---|---|---|---|---|
| T1 | **Impersonation in OPEN mode**: someone votes with a classmate's matric | Any student | Dept-code check, per-matric single use, rate limits, optional Turnstile, required name field, post-election review of check-ins | **High, inherent.** A prefix check is not identity. The real student is locked out and there is no remedy short of cancellation. Disclosed to ELCOM via the mandatory warning |
| T2 | Impersonation in REGISTRY mode | Any student | Voting code (D1) required at check-in; HMAC + rate limit | Low–medium: codes can be shared, sold or shoulder-surfed |
| T3 | **Registration hijack**: someone registers another student's matric first | Any student | Duplicate shows "contact ELCOM"; ELCOM rejects impostor; real student re-registers (partial unique index) | Medium: depends on the ELCOM's offline verification |
| T4 | **Ghost voters**: fabricated matrics with valid prefix | Student or ELCOM | Manual review mode, oversight report (registration spikes, sequential matrics, reissue counts), optional public register display / class-list import (D14) | **Medium–high.** No authoritative student DB exists |
| T5 | Double voting via race / replay | Voter | Atomic conditional UPDATE, partial unique index, same-transaction ballot insert, invariant 7 check at close | Negligible (tested) |
| T6 | Tampered ballot (foreign candidate/position ids, extra selections) | Voter | Server validation (§9.3) + composite FKs + `extra=forbid` | Negligible |
| T7 | Cross-department access (IDOR) | ELCOM | Principal-derived scoping, 404s, authz test matrix over every endpoint | Low |
| T8 | Client-supplied `department_id` | ELCOM | Not in schemas; `extra=forbid` → 422 | Negligible |
| T9 | ELCOM learns how a voter voted via the app | ELCOM | No live tally, no ballot timestamps, no receipt ids, no ballot APIs | Low. Small electorates can still be inferred from aggregates (e.g. a position where the result was 1 vote vs 0). That is inherent to any election |
| T10 | DB operator links ballots forensically | Server operator | Seal step, log hygiene, encrypted and time-limited WAL/backups | **Medium** for backups from the voting window |
| T11 | **Malicious server operator** (modifies code to log votes, alters ballots during voting) | Host admin | Least-privilege DB roles, triggers, digests, hash-chained audit, deploys from tagged releases, two-person access to production | **Inherent.** Without cryptographic voting the operator must be trusted. Should be stated in governance documents |
| T12 | Results altered after close | Insider | INSERT-only privileges, triggers, ballot digest re-check at publish, public `result_hash`, audit chain | Low (detectable) |
| T13 | Shared ELCOM credential leaks or a member leaves | ELCOM member | Session list, revoke, forced change on reset, admin disable, optional 2FA | Medium. Shared accounts are weak by nature (accepted per spec) |
| T14 | Admin account compromise | External | Strong password, Argon2id, lockout, optional TOTP + IP allowlist, audit | Medium without 2FA, low with |
| T15 | Credential stuffing / code brute force | External | Rate limits, lockout, 60-bit codes | Low |
| T16 | DoS during the voting window | External / rival camp | Cloudflare (optional), Nginx connection limits, Redis rate limits, capacity headroom, **extend closing time** action | Medium. Recovery: extend window, audited |
| T17 | XSS via candidate names/manifestos/form labels | ELCOM or crafted input | React escaping, plain-text rendering only, strict CSP | Low |
| T18 | CSV formula injection in exports | Voter (crafted answers) | Escape `= + - @ \t \r` prefixes | Low |
| T19 | Vote buying / coercion | Anyone | No receipts proving choices | **Inherent to remote voting.** Voters can be watched while voting |
| T20 | Phishing clone of the voting page collecting matric + code | External | Official domain communicated by ELCOM, HSTS, the code is useless after voting | Medium |
| T21 | Early/late voting via clock skew | Voter | DB time only, re-check inside the cast transaction | Negligible |
| T22 | Backup theft exposes voter PII | External | Encrypted backups (age/GPG or wal-g encryption), separate credentials, retention limits | Low |
| T23 | ELCOM closes early or extends to manipulate turnout | ELCOM | Reason required, audit, Admin visibility, public page shows schedule changes | Low–medium (governance) |

---

## 17. Deployment architecture

### 17.1 Topology
A single VPS (Ubuntu 24.04 LTS) running Docker Compose:

```
                    Internet ──(optional Cloudflare proxy)──▶ :443
┌────────────────────────────────── VPS ───────────────────────────────────┐
│  nginx:443 ──▶ web:3000 (Next.js standalone)                             │
│        └────▶ api:8000 (uvicorn, 4 workers)                              │
│        └────▶ /media (read-only volume)                                  │
│  worker (python -m app.worker)                                           │
│  postgres:5432 (internal network only, volume pgdata)                    │
│  redis:6379 (internal only, appendonly no, maxmemory 256mb)              │
│  backup (wal-g / pgBackRest sidecar → off-site S3-compatible, encrypted) │
└──────────────────────────────────────────────────────────────────────────┘
```

- Networks: `edge` (nginx ↔ web/api) and `internal` (api/worker ↔ postgres/redis). Only nginx publishes ports.
- Environments: `dev` (compose with hot reload), `staging` (same compose on a small VPS, used for load tests and rehearsals), `prod`.
- Releases: CI (GitHub Actions) runs lint, type check, tests, builds images and tags them. Deploy with `docker compose pull && docker compose up -d` and run migrations as a one-shot job before the api restarts.
- **Change freeze**: no deploys while any election is OPEN. The deploy script checks this and refuses.

### 17.2 Sizing
- Baseline: 2 vCPU / 4 GB RAM / 80 GB SSD.
- Election-week recommendation: 4 vCPU / 8 GB.

### 17.3 Capacity reasoning
A department of ~2,000 voters with a heavy peak is ~300 casts/min (≈5/s). Even 20 departments
voting simultaneously is ~50 casts/s at worst. Each cast is one short transaction (~5–10 row
writes). PostgreSQL on this VPS handles that with a wide margin, so no queue or horizontal scaling
is needed. Staging load tests (§19) will confirm it.

---

## 18. Backup / recovery architecture

| Item | Approach |
|---|---|
| PostgreSQL | Continuous WAL archiving + nightly base backup (wal-g or pgBackRest) to off-site S3-compatible storage (e.g. Backblaze B2, Wasabi), client-side encrypted |
| Logical dumps | Nightly `pg_dump -Fc` (encrypted) kept 14 days: an independent restore path |
| Event-triggered backups | Automatic base backup **at SCHEDULED → OPEN** and **after PUBLISHED** |
| Media | Nightly rsync/rclone of the media volume (encrypted) |
| Config | `.env` and compose files stored encrypted in a separate secret store |
| Retention | Daily 7 / weekly 4 / monthly 6. WAL and backups from voting windows are purged on the D12 schedule to limit forensic linkage |
| Targets | RPO ≤ 5 min (WAL). RTO ≤ 2 h (scripted restore on a fresh VPS) |
| Drills | Restore rehearsal before each election season on staging; verify invariant 7 and the audit chain on the restored copy |
| Mid-election failure runbook | Restore to the latest WAL point → verify invariants → ELCOM **extends** the closing time by the outage duration (audited, announced) |

---

## 19. Testing strategy

| Layer | Tooling | Focus |
|---|---|---|
| Unit | pytest, Hypothesis | Matric normalization (property tests: idempotent, separator/case/whitespace invariant), pattern/dept extraction, ballot rule validation, tally/winner/tie logic, digest determinism, state-machine transition table |
| Integration | pytest + httpx TestClient + **real PostgreSQL via testcontainers** (no SQLite, since locks, partial indexes and triggers matter) | Every endpoint, happy and failure paths, triggers and grants (prove that the app role *cannot* UPDATE/DELETE ballots) |
| Authorization matrix | Parametrized tests generated from the route table | For each ELCOM route: other department's resource → 404; admin-only route as ELCOM → 403; unauthenticated → 401; `department_id` in body → 422 |
| Concurrency | pytest + threads/processes against real PG | 50 parallel casts on one entitlement → exactly 1 ballot; parallel OPEN-mode casts for the same matric → exactly 1; close racing with casts → every ballot fully in or fully out, invariant 7 holds; parallel registrations of the same matric → 1 row |
| Lifecycle | Integration | Every illegal transition is rejected; config edits rejected outside DRAFT; early voting and late voting rejected; scheduler idempotency |
| Privacy | Integration | Schema test asserting ballots/ballot_choices have no timestamp or identity columns; no API returns a ballot id; tally endpoints 404 before CLOSED; log-capture test that cast/check-in logs contain no matric or choices |
| Audit | Integration | Each critical action writes exactly one audit row; chain verifies; tampering with a row is detected |
| E2E | Playwright | Admin creates department → ELCOM sets password → builds election → registry → vote (mobile viewport) → close → verify → publish → public results |
| Load | k6 or Locust on staging | 2,000 voters check-in + cast in 10 min; p95 cast < 500 ms; zero errors |
| Security | OWASP ZAP baseline, bandit, pip-audit, npm audit, header check | Pre-release gate |

Spec §43 coverage: every listed item maps to at least one of the rows above. A traceability table
will be kept in `docs/TESTING.md` during implementation.

---

## 20. MVP development roadmap

| Phase | Scope | Exit criteria |
|---|---|---|
| **0. Foundations** | Repo layout, Docker Compose dev stack, CI (lint/type/test), Alembic baseline, config/secrets handling, error envelope, structured logging | `docker compose up` gives a healthy api, web, db and redis; CI green |
| **1. Auth, RBAC, Departments** | Users, sessions, CSRF, Argon2id, lockout, `create-admin` CLI, department CRUD, ELCOM account creation, reset link, disable/enable, session list, audit writer (basic) | Authz matrix tests pass; password reset revokes sessions; audit rows for all admin actions |
| **2. Elections, positions, candidates, lifecycle** | Election CRUD (DRAFT), positions/candidates, photos, copy positions, state machine, readiness checks, scheduler auto open/close, public election page | Every illegal transition rejected; scheduler idempotent; config frozen outside DRAFT |
| **3. Voter registry** | Form builder (reserved fields), registration, matric normalization, voting codes, review/bulk review, entitlements, status lookup, registry dashboard, masked fields, audited export | Duplicate/wrong-dept tests pass; entitlement created/revoked transactionally |
| **4. Voting** | Check-in (both modes), Redis voter sessions, cast transaction, ballot validation, rejection stats, live turnout + snapshots, OPEN-mode warning | Concurrency suite green; invariant 7 holds under load test; privacy tests pass |
| **5. Results** | Close semantics, seal, integrity checks, tally, ties, verify, publish, immutability triggers, public results + hash | Re-tally determinism; publish blocked on digest mismatch; published rows provably immutable |
| **6. Audit, reports, history, hardening** | Hash chain + verify UI, oversight reports, history views, PDF/CSV reports, retention purge, CSP/headers, optional 2FA/Turnstile, backup automation + restore drill, load + ZAP tests, runbooks | Security gate passes; restore drill documented; staging rehearsal of a full election |

Before using it in a real election, run a **pilot**: one department, a mock election with real
students, then a retrospective.

---

## 21. Answers to the critical design questions (spec §44)

1. **One-vote without linking the ballot to the voter.** The entitlement is the one-vote token: one row per eligible voter, consumed by an atomic conditional UPDATE in the same transaction that inserts an unlinked ballot. The entitlement keeps *whether* the voter voted (no time). The ballot keeps *what* was chosen (no identity, no time, random id). §9.5, §10.
2. **Registry voters → entitlements.** On transition to ELIGIBLE (auto-approve at submit, or ELCOM approval), an `AVAILABLE` entitlement is created in the same transaction. Rejection revokes it if still unused. The registry freezes at OPEN. §8.1.
3. **OPEN-mode identity.** The voter supplies matric + name + configured fields at check-in. The system checks format and department code, and the partial unique index makes the normalized matric single-use. A submission and a `CONSUMED` entitlement are written together with the ballot. Nothing anywhere claims that this proves enrolment, and the ELCOM must acknowledge a written warning. §9.1, §13.3, T1.
4. **Separated ballots safely.** No identity or time columns on ballots; UUIDv4; no tally before close; no receipts; log hygiene; post-close seal; DB-enforced immutability. Limits are stated in §10.3.
5. **Concurrent duplicate votes.** Row-level locking through conditional UPDATE (REGISTRY) or partial unique index + `ON CONFLICT` (OPEN), all in one transaction. Covered by concurrency tests.
6. **Transactionally safe closing and tally.** Casts hold `FOR SHARE` on the election row and close takes `FOR UPDATE`, so a cast either commits before the close or sees CLOSED. The insert-guard trigger blocks any later ballot. The tally runs only after CLOSED over a now-static set, after integrity checks and the seal.
7. **Published results immutable.** Status-conditional triggers, INSERT/SELECT-only DB grants, a ballot digest re-checked at publish, a public result hash, a hash-chained audit entry, and no unpublish path.
8. **Audit content without compromising secrecy.** Admin/ELCOM actions with actor, session, IP, target and changed fields. Never ballot choices, voting codes, passwords, tokens or per-voter vote events. Voter-side activity appears only as identity-free aggregates (`vote_rejection_events`, `turnout_snapshots`).

---

## 22. Decisions requiring approval

Each item has a recommendation. You can reply "approve all recommendations", or approve or
override individual items by number.

| # | Decision | Options | Recommendation |
|---|---|---|---|
| **D1** | How a REGISTRY voter proves identity at check-in | (a) **voting code issued at registration**, shown once; ELCOM can reissue after in-person check · (b) voter-chosen PIN at registration · (c) matric + re-enter registered name · (d) matric only | **(a).** Without it REGISTRY is almost as weak as OPEN. It is not an account and not an OTP |
| **D2** | Position/candidate data model | (a) **election-scoped positions & candidates** (drop `election_positions`/`election_candidates`) + "copy from previous election" · (b) reusable department-level positions/candidates with join tables | **(a).** Simpler and preserves history automatically |
| **D3** | Registry vs voting timing | (a) **registration closes at or before voting opens; during OPEN only unused entitlements can be revoked; voters who already voted can only be marked disputed** · (b) allow registration during voting | **(a).** (b) creates unresolvable disputes because cast ballots cannot be removed |
| **D4** | Default eligibility mode | (a) **manual review (PENDING) by default, auto-approve toggle per election** · (b) auto-approve by default | **(a).** Ghost-voter risk (T4) |
| **D5** | Abstain and unopposed positions | Abstain: allow per position (**default on**)? Unopposed: (a) **YES/NO vote** · (b) auto-elected without vote | **Abstain default on; unopposed = YES/NO** (common in Nigerian student elections). Please confirm what your department constitutions require |
| **D6** | Ties | (a) **flag tie, declare no winner for that slot, ELCOM records how it was resolved off-platform in the verification note** · (b) in-system runoff election | **(a)** for MVP; runoff = create a new election |
| **D7** | ELCOM manual timing powers | Open now (from SCHEDULED) · extend closing time · close early | **All three allowed**, each audited; close early requires a reason; schedule changes visible on the public page |
| **D8** | Add `CANCELLED` state and who may cancel | (a) **add it; ELCOM and System Admin can cancel with a reason; ballots are retained but never publicly tallied** · (b) no cancellation | **(a).** Needed for compromised elections, especially OPEN mode |
| **D9** | System Admin powers over election content | (a) **read-only on content + emergency cancel + account disable** · (b) full edit | **(a).** Separation of duties |
| **D10** | ELCOM password reset mechanism | (a) **one-time reset link (24 h) generated by admin, shown once, ELCOM sets own password** · (b) admin-generated temporary password + forced change | **(a).** Admin never knows the password |
| **D11** | Two-factor auth (TOTP authenticator app, not SMS/email OTP) | Admin: required / optional / none · ELCOM: optional / none | **Required for SYSTEM_ADMIN, optional for ELCOM**, Phase 6. Confirm this does not conflict with your "no OTP" intent, which I read as applying to voters |
| **D12** | Data retention | Contact fields (phone/email/custom answers) purged **90 days** after publication; matric + name + voted flag kept **1 year** for disputes, then reduced to aggregates; voting-window WAL/backups purged **30 days** after publication | As stated. Please set the numbers to match university policy |
| **D13** | Matric format configuration | Per-department regex with a named `dept` group (system default provided) + per-election accepted department-code aliases for renamed departments | **Approved.** Default pattern set from samples `IFT/23U/1234`, `CSC/24U/1821`, `ACC/20D/1992`, `AGR/23U/21U/4174` (§6.18) |
| **D14** | Optional anti-abuse features | (a) Cloudflare Turnstile on registration/check-in · (b) public eligible-voter list display (matric only) for an objection window · (c) ELCOM uploads class-list CSV to cross-check registrations · (d) OPEN-mode election access code shared by ELCOM | **(a) and (b) in Phase 6; (c) and (d) post-MVP**, pending your call |
| **D15** | Public results detail | (a) **per-candidate vote counts + turnout + result hash** · (b) winners only | **(a).** Transparency |
| **D16** | Hosting | Domain (e.g. `vote.<university domain>` vs own domain), VPS provider/region, whether Cloudflare proxy is used | Needed before Phase 6 deploy. Not blocking for Phases 0–5 |
| **D17** | API namespace deviation | `/api/v1/{auth,admin,elcom,public}` instead of the flat `/elections` examples | **Approve.** Safer authorization by construction |

Once these are approved, I'll start **Phase 0 + Phase 1** only, and pause for review before Phase 2.

---

## 23. Implementation notes

### Phase 2 (elections, positions, candidates, lifecycle)

- **Ballot frozen outside DRAFT, enforced twice.** The service layer returns `ELECTION_LOCKED`, and
  the trigger `mv_require_draft_election()` on `positions` and `candidates` refuses
  INSERT/UPDATE/DELETE unless the parent election is `DRAFT`.
- **Election writes lock the election row.** Position and candidate writes take
  `SELECT … FOR UPDATE` on the election, so they serialize with lifecycle transitions. A schedule
  and a candidate edit can never interleave.
- **Optimistic concurrency.** `elections.version` is SQLAlchemy's `version_id_col`. `PATCH` accepts
  `If-Match: <version>` and returns `409 VERSION_CONFLICT`, which protects the shared ELCOM account
  across devices.
- **Scheduler.** `python -m app.worker` ticks every 10 s and holds a PostgreSQL advisory lock, so
  only one worker acts. Automatic opens skip the "closing time not passed" guard, so an election
  missed during downtime is opened and then closed on the next tick. It never stays `SCHEDULED`
  forever.
- **Manual "open now"** sets `opens_at = now`. **Close early** requires a reason, stored in
  `close_reason`. **Extend** must move `closes_at` later, and the total window is capped at 14
  days.
- **Readiness rule for seats.** A position needs more candidates than seats, except a single
  candidate for a single seat, which becomes a YES/NO vote (D5).
- **Candidate matric numbers** are optional. When given, they must pass the election's matric
  rules (department code), and are unique per election (one position per student). They are never
  shown on public pages.
- **Department deactivation** is refused while the department has a `SCHEDULED` or `OPEN` election.
  Cancel the election first (D8).
- **Public pages** show every non-draft, non-archived election, including cancelled ones with their
  reason.

### Phase 3 (voter registry)

- **One form per election.** Every election gets a form at creation, with the reserved `matric`
  and `full_name` fields. The same fields serve as the Open-mode check-in form.
- **Schema lock.** The first registration locks the form schema: fields can be relabelled and
  optional fields added, but nothing can be removed, retyped or made required.
- **Registry freeze (D3).** Opening voting closes registration in the same transaction. Approving
  then stops, while revoking an *unused* entitlement stays possible. A voter who has already voted
  can only be marked disputed.
- **Voting codes (D1).** Codes are 12 Crockford-base32 characters (60 bits), stored as
  HMAC-SHA256 with `MV_VOTING_CODE_PEPPER`. A reissue replaces the hash and is audited (the code
  itself never is).
- **Masking.** PHONE and EMAIL fields are sensitive by default: masked in lists and exports;
  revealing them is audited.

### Phase 4 (voting)

- **Voter sessions.** Check-in creates a 15-minute voter session in Redis (in memory in
  development). The cookie is `HttpOnly; SameSite=Strict` and scoped to that one election's API
  path.
- **Cast transaction.**
  1. `FOR SHARE` on the election row, so a close waits for votes in flight.
  2. Validate the selections.
  3. Consume the entitlement: a conditional `UPDATE … WHERE status = 'AVAILABLE'` in Registry
     mode, or `INSERT … ON CONFLICT DO NOTHING` against the partial unique indexes in Open mode.
  4. Insert the ballot and its choices, then commit.

  A rejected attempt is recorded with only the election and the reason, in a separate
  transaction.
- **Database guards on ballots.** Ballots and ballot choices accept inserts only while the
  election is `OPEN`, and refuse every update and delete. The only exception is the seal
  function, gated by a transaction-local setting it sets itself.
- **Turnout timeline.** The worker writes turnout snapshots every 5 minutes; no per-vote time is
  stored anywhere.

### Phase 5 (results)

- **Seal.** `mv_seal_election()` (SECURITY DEFINER, EXECUTE granted to `mv_app`) rewrites the
  election's ballots and choices in random order, then touches every entitlement (and every
  Open-mode identity record) in one statement. The worker then VACUUMs, using
  `MV_MAINTENANCE_DATABASE_URL` in production. Tested: before sealing each entitlement carries a
  distinct transaction ID (`xmin`); afterwards they all share one.
- **Integrity checks.** Ballots must equal consumed entitlements; every ballot must cover every
  position once; no position may have too many or contradictory choices. A failure stores a
  FAILED result, writes one audit alert, and leaves the election `CLOSED` (no retry loop).
- **Tie rule (D6).** A tie at the seat cut-off declares no winner for the contested seats; the
  ELCOM records the off-platform resolution in the verification note. An unopposed candidate is
  elected only if Yes > No (D5).
- **Locking results.** `election_results` freezes its numbers at VERIFIED and refuses any change
  at PUBLISHED. `result_entries` is append-only.

### Phase 6 (hardening and operations)

- **Two-factor sign-in (D11).** TOTP (RFC 6238, ±1 step, replay-protected through
  `totp_last_counter`). Seeds are encrypted with AES-GCM (`MV_DATA_ENCRYPTION_KEY`, with the user
  ID bound as associated data). It is required for SYSTEM_ADMIN when `MV_REQUIRE_ADMIN_TOTP` is
  true, which is the production default; until the admin enrols, admin routes return
  `TOTP_ENROLLMENT_REQUIRED`. An admin-issued ELCOM password reset also clears TOTP (lost-phone
  recovery).
- **Retention (D12).** An hourly worker job deletes contact and custom answers after
  `MV_PII_RETENTION_DAYS` (90), then anonymises names and matric numbers after
  `MV_IDENTITY_RETENTION_DAYS` (365). Counts and results are kept.
- **Objections and Turnstile (D14).** An optional public list of approved matric numbers (no
  names), shown until voting starts. Optional Turnstile on registration and check-in.
- **Oversight report.** The System Admin sees per-election registry and attempt statistics, with
  flags for possible ghost voters or code abuse.
- **Audit anchoring.** `audit-anchor` (CLI) and the verify screen show the latest hash to record
  off the server. Truncating the log is then detectable.
- **Developer tools.** `seed-demo` and `scripts/load_test.py`. `MV_RATE_LIMIT_MULTIPLIER` (refused
  in production) lets one machine simulate a whole department.


### Launch readiness (Phase 6 exit criteria)

- **Nonce CSP.** `frontend/src/proxy.ts` sets a per-request nonce with `'strict-dynamic'`, so
  there is no `'unsafe-inline'` for scripts (`'unsafe-eval'` is added in development only).
  Styles keep `'unsafe-inline'` for style attributes, which carry no script. Pages render
  dynamically so that each response can carry its nonce. Nginx no longer sets the page CSP; it
  keeps `default-src 'none'` on `/media/`.
- **E2E (§19).** Playwright in `frontend/e2e/`, run against the production build on its own
  database and ports. A fixture fails any test that logs a CSP violation or a page error. The
  `seed-demo --elcom-password` option exists only for these tests and is refused in production
  like the rest of `seed-demo`.
- **Printable results.** `@media print` turns every results view (public, ELCOM, admin) into a
  self-contained report: a title, "Official results" or an "UNOFFICIAL — not for announcement"
  stamp, the bars, and the result hash and ballot digest. The browser's print dialog produces the
  PDF, so no server-side PDF library is added.
- **Security gates (§19).** `pip-audit` and `npm audit --omit=dev` in CI and `make audit`. Ruff's
  `S` rules cover bandit's checks. The E2E job runs in CI after the unit jobs.
- **Restore drill (§18).** `deploy/backup/restore-drill.sh` restores the newest encrypted dump
  into a scratch database. It then runs `verify-audit-chain` and the new `verify-results`, which
  for every counted election re-checks invariant 7, the ballot digest and a fresh tally against
  the stored result hash, and prints `audit-anchor`. The procedures are in `docs/RUNBOOK.md`.

### Settings and reports (closing the §12 gaps)

- **`system_settings` (§6.18)**, migration 0007, `GET/PATCH /admin/settings`. Three keys are
  stored: `default_matric_pattern`, `pii_retention_days` and `identity_retention_days`. A missing
  row means the built-in pattern or the env default. `rate_limits` stay in the environment,
  because the production validator must see them and a UI switch should not be able to weaken
  them. `branding` is not stored: this deployment serves one university. Each change writes one
  `settings.updated` audit entry with its before and after values.
- **Matric format frozen during live elections.** Elections copy department codes at creation,
  but the matric pattern is resolved when it is used. Changing the platform default
  (`SETTING_IN_USE`) or a department's own pattern (`DEPARTMENT_HAS_LIVE_ELECTION`) is therefore
  refused while a SCHEDULED or OPEN election relies on it. Without this, who may register or vote
  could change mid-election. The department-level check fixes a gap left in Phase 1.
- **Reports.**
  - Admin: `/admin/reports/registry-oversight` (formerly `/oversight`) and
    `/admin/reports/participation`, plus `/export` as CSV with formula-safe cells. Participation
    reads only stored, non-FAILED results, so it can never differ from the published numbers.
  - ELCOM, own elections only: `/elcom/elections/{id}/reports/turnout`, the timeline and refused
    attempts as CSV, and `/reports/registry-stats`, registrations and turnout by level.
  - `department-history` is the existing `/admin/departments/{id}/history`, now shown on the
    admin department page.
  - `results-pdf` is the print view (see Launch readiness).

### Testing completion (§19)

- **Traceability.** `docs/TESTING.md` maps each spec §43 requirement to its tests. Writing it
  turned up two gaps, both now closed: a scheduled-but-not-open election was not tested against
  early voting, and the promised log-capture privacy test did not exist.
- **Property tests (Hypothesis).** These cover matric normalisation, and they found a real
  defect. Normalisation was not idempotent for a spacing accent followed by a letter, because
  removing whitespace exposed a combining mark that a second NFKC pass recomposed.
  `normalize_matric` now iterates to a fixed point; 20,000 generated inputs were checked.
- **Security gate.** The browser tests check the app's own headers, the per-request nonce,
  cookie flags and the cross-origin refusal. A ZAP passive baseline runs in CI
  (`.zap/rules.tsv` holds the documented exceptions) and locally with `make zap`.

### Production stack rehearsal (2026-10-14)

The production `compose.yaml` was built and run for the first time, under rootless Podman on
Fedora, with `MV_ENV=production`, TLS through Nginx and Redis. Four deployment defects were
found and fixed:

- **Frontend image would not build.** `package-lock.json` lacked optional WebAssembly
  dependencies (`@emnapi/*`) that newer npm requires, so `npm ci` failed in the image (and would
  have failed in CI). The lock was regenerated with the container's npm, adding packages only.
- **SELinux blocked the bind mounts.** PostgreSQL could not read its init script, which creates
  `mv_app`, and Nginx its config and certificates. The mounts now use `,z`.
- **Deploy order.** The documented order started the worker before migrations, causing
  tracebacks until `migrate` ran. The README now migrates first.
- **Backup file mode.** Backups were world-readable; `backup.sh` now sets `umask 077`.

Then a scripted full election ran over HTTPS:
- the admin was blocked until TOTP enrolment, then signed in with a code;
- the department was onboarded through its one-time link;
- registration normalised `rht-24u-2000`, a duplicate was refused, and early check-in was
  refused;
- 4 of 5 voters voted, a second vote was refused, and no results were visible while open;
- the worker counted 3 seconds after closing, then verify, publish, a matching public hash,
  the audit chain and participation all checked out.

Public pages loaded in headless Chrome with no CSP violations. `backup.sh` and
`restore-drill.sh` ran against the stack (with `age` stubbed); the drill passed.
The runtime role was confirmed insert-only on ballots, ballot choices, audit logs and result
entries.

### Visual design and mobile pass (2026-11-07)

- **Palette.** `#000000`, `#B2C8ED`, `#E4E4E4` and `#C8C8C8`, defined once as theme tokens in
  `frontend/src/app/globals.css`.
  - `brand-*` is a single blue hue built around `#B2C8ED` (brand-300).
  - `neutral-*` is pure grey: the page is `#E4E4E4`, borders `#C8C8C8`, text and primary
    buttons black.
  - Red and amber are kept only for errors, warnings and destructive actions.
  - Chart marks (result bars, turnout meters) use brand-500 `#5C86CC`: `#B2C8ED` is 1.7:1 on
    white, below the 3:1 needed for a visible mark (checked with the dataviz palette validator).
- **Phones first.**
  - Form fields use 16px text below the `sm` breakpoint, so iOS does not zoom on focus.
  - Buttons and navigation items are at least 44px tall on phones.
  - Every data table carries `stack-table`, and becomes labelled cards below `sm` instead of
    scrolling sideways. Before this, the admin dashboard was wider than a phone screen.
  - The header stays at the top, and the menu has a backdrop and a close icon.
  - The election tab bar scrolls with an edge fade and keeps the current tab in view.
  - The public election page pins "Vote now" or "View results" to the bottom of the screen.
- **Next.js 16.4.0 → 16.4.5** for a critical advisory, GHSA-2464-fhr4-w9xw: remote code
  execution in the image optimisation API. `make lock` regenerates `package-lock.json` with the
  container's npm, because the local npm drops optional `@emnapi/*` entries.
- `npm run screens` (Playwright, skipped in normal runs) screenshots every page at phone or
  desktop width for visual review.

### Restyle after a Dribbble reference (2026-11-07)

The UI now follows the style of "Polling Mobile App" by Farhan Bagas
(dribbble.com/shots/20127980). Its patterns are adopted; its artwork, photos and sample content
are not.

- **Palette** (`frontend/src/app/globals.css`):
  - royal blue `#3D4BF5` (brand-500) for primary buttons, highlight cards, links, focus rings
    and chart marks; white on it is 6:1, and it passes the dataviz validator;
  - charcoal `#1C1C22` (neutral-900) for summary cards and the phone tab bar;
  - page `#F4F4F6`, with white cards that have a soft shadow instead of a border.
  - The earlier light blue `#B2C8ED` survives as a tint step (between brand-200 and brand-300).
- **Type and shape.** Poppins, self-hosted by `next/font` so it stays within the CSP. Rounded
  corners: 12px for controls, 16–24px for cards.
- **Layout patterns.**
  - `Greeting` ("Good morning, …" in Lagos time, with an initials avatar).
  - `SummaryCard` (charcoal, with a round arrow link).
  - `SectionHeader` ("Title · See all").
  - A royal-blue feature card on the public election page.
  - Pastel initials avatars, coloured from each name.
- **Phone navigation.** A floating charcoal tab bar with labelled icons replaces the hamburger
  menu. The ELCOM has 4 tabs. The admin has 4 tabs plus "More", which opens a sheet with the
  rest. Desktop keeps a sidebar, with the active item in charcoal.

### Artwork, simpler flows and speed (2026-11-07)

- **Artwork.** Original inline-SVG illustrations in `frontend/src/components/illustrations.tsx`:
  - the logo (a ticked slip going into a ballot box), also the favicon `app/icon.svg`;
  - the home hero;
  - the "vote recorded" celebration;
  - the sign-in shield;
  - empty states;
  - department badges coloured from the department code.
  Inline SVG needs no network request and no CSP exception.
- **Simpler flows.**
  - Each election card on the home page carries the student's next action: Vote now, Register,
    or See results.
  - The ELCOM's draft election opens on a numbered setup stepper (Ballot, Voting rules,
    Registration, Schedule), built from the readiness checks, with the current step
    highlighted.
  - Both dashboards have quick-action tiles.
  - The admin dashboard shows the latest five audit entries.
- **"N" badge.** That was the Next.js development indicator, which sat on the phone tab bar. It
  is off (`devIndicators: false`); errors still show.
- **Speed.** Measured locally:
  - API responses take about 10ms;
  - a page's server render about 80ms;
  - in the browser, about 150ms for the production build against about 550ms in development
    mode, plus a first-visit compile for each page in development mode.
  The slowness was development mode, so `python3 run.py --fast` builds once and serves the
  production build. `buttonClass` moved to `components/button-class.ts` so that server
  components can use it.

### Loading feedback and clearer election pages (2026-11-08)

- **Taps always respond.**
  - Route `loading.tsx` files (admin, ELCOM, election tabs, public election) show a skeleton
    in the shape of the coming page the instant a link is tapped.
  - `Loading` itself is now a shimmer skeleton.
  - Navigation items and election tabs pulse while pending (`useLinkStatus`, in
    `components/pending.tsx`).
  - Before this, a page compiling in development mode showed nothing for about a second, and
    users tapped again and again.
- **Election pages explain themselves.**
  - The tabs match the setup steps: Overview, Ballot, Voting rules, Registration (Check-in
    form in open mode), Voters, Results.
  - A status sentence under the title, and a one-line purpose for the current tab.
  - "Schedule election" is disabled until the readiness checks pass, so it never produces an
    error.
- **Copy buttons** use `lib/clipboard.ts`. The Clipboard API exists only on https and
  localhost, so on a phone testing over plain-http LAN the buttons used to throw; now they fall
  back to `execCommand("copy")`, or select the text for copying by hand.

### Manual voting, open-from-start registration, photo cropping (2026-12-08)

Changes asked for by the ELCOM side after trying the setup flow:

- **No voting window.** The readiness checks `schedule_set`, `opens_in_future` and
  `window_length` are gone. Scheduling makes the election public; the ELCOM presses **Start
  voting** (`open`, sets `opens_at = now`) and **Close voting** (`close`, sets `closes_at = now`
  when none was set). The close reason is now optional. `opens_at`/`closes_at` stay in the API
  and the scheduler still honours them if set, and `extend` is offered only when a closing time
  exists. Voting accepts ballots while the election is OPEN and, if a closing time is set,
  before it.
- **Registration open from creation.** New elections start in Registry mode with the voter form
  OPEN, so the registration link works while the election is still a draft. The ELCOM opens and
  closes it by hand; it still freezes when voting starts (D3). The registration time-window
  fields are no longer shown in the UI (saving the form clears them).
- **Matric codes.** Besides the department's own code, an election accepts at most 3 extra
  codes (`MAX_EXTRA_CODES`; the API limit is 4 codes in total).
- **Dates** are shown as dd/mm/yyyy (`formatDate` / `formatDateTime` in `lib/format.ts`).
- **Candidate photos** are cropped in the browser before upload (`components/photo-picker.tsx`):
  square crop with a round guide, drag, zoom, rotate; the result is an 800×800 JPEG, so phone
  photos up to 15 MB can be picked even though the server limit stays 2 MB. The server still
  re-encodes every upload.
