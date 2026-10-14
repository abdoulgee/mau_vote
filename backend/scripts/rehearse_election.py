"""Rehearse a complete election against a STAGING deployment (docs/DEPLOY.md).

    # on the server: a throwaway admin just for this (staging only)
    docker compose run --rm api python -m app.cli create-admin --username rehearsal
    # on your machine, from backend/:
    MV_REHEARSAL_PASSWORD=... .venv/bin/python scripts/rehearse_election.py \\
        https://staging.example.edu.ng --yes-this-is-staging

It signs in as that admin (setting up two-factor sign-in if needed), creates a
test department, builds and runs a registry election with five students, and
checks every step: duplicate and early votes refused, no results while open,
the worker counts after closing, verify, publish, public hash, audit chain.

It leaves a department, an election and an admin behind, so NEVER point it at
production. Staging data should be wiped before production goes live anyway.
"""

import argparse
import os
import random
import string
import sys
import time
import warnings
from datetime import UTC, datetime, timedelta

import httpx

from app.core import totp

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("url", help="staging base URL, e.g. https://staging.example.edu.ng")
parser.add_argument("--admin", default="rehearsal", help="throwaway System Admin username")
parser.add_argument("--totp-secret", help="if that admin already has two-factor sign-in")
parser.add_argument("--insecure", action="store_true", help="accept a self-signed certificate")
parser.add_argument("--yes-this-is-staging", action="store_true", required=True)
args = parser.parse_args()
if args.insecure:
    warnings.filterwarnings("ignore")
BASE = args.url.rstrip("/")
API = BASE + "/api/v1"
CODE = "RH" + "".join(random.choices(string.ascii_uppercase, k=4))


def client() -> httpx.Client:
    # The API refuses state changes whose Origin is not the site itself.
    return httpx.Client(verify=not args.insecure, headers={"Origin": BASE}, timeout=30)


def check(condition: object, detail: object) -> None:
    # Not `assert`: python -O would silently skip every check.
    if not condition:
        sys.exit(f"REHEARSAL FAILED: {detail}")


def ok(response: httpx.Response, status: int = 200) -> dict:
    check(
        response.status_code == status,
        f"{response.request.method} {response.url}: {response.status_code} {response.text}",
    )
    return response.json() if response.content else {}


def login(c: httpx.Client, username: str, password: str, code: str | None = None) -> httpx.Response:
    body = {"username": username, "password": password}
    if code:
        body["totp_code"] = code
    r = c.post(f"{API}/auth/login", json=body)
    if r.status_code == 200:
        c.headers["X-CSRF-Token"] = c.cookies["mv_csrf"]
    return r


def iso(minutes: float) -> str:
    return (datetime.now(UTC) + timedelta(minutes=minutes)).isoformat()


def step(text: str) -> None:
    print(f"- {text}", flush=True)


admin_pw = os.environ.get("MV_REHEARSAL_PASSWORD") or sys.exit("Set MV_REHEARSAL_PASSWORD.")
admin = client()
if args.totp_secret:
    secret = args.totp_secret
else:
    ok(login(admin, args.admin, admin_pw))
    setup = ok(admin.post(f"{API}/auth/totp/setup", json={"current_password": admin_pw}))
    secret = setup["secret"]
    ok(
        admin.post(
            f"{API}/auth/totp/confirm", json={"code": totp.code_at(secret, time.time() - 30)}
        ),
        204,
    )
    step("two-factor sign-in set up for the rehearsal admin")
    admin = client()
needs = login(admin, args.admin, admin_pw)
check(needs.status_code == 200 or needs.json()["error"]["code"] == "TOTP_REQUIRED", needs.text)
if needs.status_code != 200:
    ok(login(admin, args.admin, admin_pw, totp.code_at(secret)))
step("admin signed in with an authenticator code")

dept = ok(
    admin.post(
        f"{API}/admin/departments",
        json={
            "name": f"Rehearsal {CODE}",
            "code": CODE,
            "management_name": f"{CODE} ELCOM",
            "username": f"{CODE}ELCOM",
        },
    ),
    201,
)
token = dept["setup_link"]["link"].rsplit("/", 1)[1]
elcom_pw = "rehearsal committee pass phrase"
public = client()
ok(public.post(f"{API}/auth/reset-password", json={"token": token, "new_password": elcom_pw}), 204)
elcom = client()
ok(login(elcom, f"{CODE}ELCOM", elcom_pw))
step(f"department {CODE} created; ELCOM set its password with the one-time link")

E = f"{API}/elcom/elections"
election = ok(
    elcom.post(E, json={"title": f"{CODE} Rehearsal Election", "year": datetime.now(UTC).year}), 201
)
eid, slug = election["id"], election["slug"]
pres = ok(elcom.post(f"{E}/{eid}/positions", json={"title": "President"}), 201)
for name in ("Amina Bello", "Chinedu Okafor"):
    ok(
        elcom.post(f"{E}/{eid}/candidates", json={"position_id": pres["id"], "full_name": name}),
        201,
    )
pro = ok(elcom.post(f"{E}/{eid}/positions", json={"title": "PRO"}), 201)
ok(
    elcom.post(
        f"{E}/{eid}/candidates", json={"position_id": pro["id"], "full_name": "Fatima Musa"}
    ),
    201,
)
ok(
    elcom.patch(
        f"{E}/{eid}", json={"voting_mode": "REGISTRY", "opens_at": iso(30), "closes_at": iso(120)}
    )
)
ok(
    elcom.put(
        f"{E}/{eid}/voter-form",
        json={
            "title": "Registration",
            "auto_approve": True,
            "fields": [
                {"field_key": "matric", "field_type": "TEXT", "label": "Matric", "required": True},
                {"field_key": "full_name", "field_type": "TEXT", "label": "Name", "required": True},
            ],
        },
    )
)
ok(elcom.post(f"{E}/{eid}/voter-form/open"))
step("election built: 2 positions, 3 candidates, registration open")

students = [(f"{CODE}/24U/{2000 + i}", f"Student {i}") for i in range(5)]
codes = {}
for matric, name in students:
    r = ok(
        client().post(
            f"{API}/public/elections/{slug}/registrations",
            json={"answers": {"matric": matric.lower().replace("/", "-"), "full_name": name}},
        ),
        201,
    )
    codes[matric] = r["voting_code"]
dup = client().post(
    f"{API}/public/elections/{slug}/registrations",
    json={"answers": {"matric": students[0][0], "full_name": "Again"}},
)
check(dup.status_code == 409, dup.text)
step(
    "5 students registered (typed in lower case with dashes); a duplicate registration was refused"
)

ok(elcom.post(f"{E}/{eid}/schedule"))
early = client().post(
    f"{API}/public/elections/{slug}/check-in",
    json={"matric": students[0][0], "voting_code": codes[students[0][0]]},
)
check(early.json()["error"]["code"] == "ELECTION_NOT_OPEN", early.text)
ok(elcom.post(f"{E}/{eid}/open"))
step("scheduled (early check-in refused), then opened")

for i, (matric, _) in enumerate(students[:4]):
    voter = client()
    ballot = ok(
        voter.post(
            f"{API}/public/elections/{slug}/check-in",
            json={"matric": matric, "voting_code": codes[matric]},
        )
    )
    p, q = ballot["positions"]
    ok(
        voter.post(
            f"{API}/public/elections/{slug}/ballots",
            json={
                "selections": [
                    {
                        "position_id": p["id"],
                        "candidate_ids": [p["candidates"][0 if i < 3 else 1]["id"]],
                    },
                    {"position_id": q["id"], "decision": "YES"},
                ]
            },
        ),
        201,
    )
again = client().post(
    f"{API}/public/elections/{slug}/check-in",
    json={"matric": students[0][0], "voting_code": codes[students[0][0]]},
)
check(again.json()["error"]["code"] == "ALREADY_VOTED", again.text)
hidden = elcom.get(f"{E}/{eid}/results")
check(hidden.status_code != 200, "results visible while voting is open")
turnout = ok(elcom.get(f"{E}/{eid}/turnout"))
check((turnout["voted"], turnout["eligible"]) == (4, 5), turnout)
step("4 of 5 voted; second vote refused; no results visible while open; turnout 4/5")

ok(elcom.post(f"{E}/{eid}/close", json={"reason": "End of rehearsal voting"}))
deadline = time.time() + 120
while time.time() < deadline:
    status = ok(elcom.get(f"{E}/{eid}"))["status"]
    if status == "RESULTS_PENDING":
        break
    time.sleep(3)
check(status == "RESULTS_PENDING", status)
step(
    f"closed; the worker sealed and counted the ballots ({round(120 - (deadline - time.time()))} s)"
)

result = ok(elcom.get(f"{E}/{eid}/results"))
president = result["positions"][0]
check(
    [(c["name"], c["votes"], c["is_winner"]) for c in president["candidates"]]
    == [
        ("Amina Bello", 3, True),
        ("Chinedu Okafor", 1, False),
    ],
    president,
)
ok(elcom.post(f"{E}/{eid}/results/verify", json={"note": "Rehearsal"}))
ok(elcom.post(f"{E}/{eid}/results/publish"))
published = ok(client().get(f"{API}/public/elections/{slug}/results"))
check(published["result_hash"] == result["result_hash"], "public result hash differs")
step(f"verified and published; public result hash {published['result_hash'][:16]}…")

chain = ok(admin.get(f"{API}/admin/audit-logs/verify"))
check(chain["ok"], chain)
participation = ok(admin.get(f"{API}/admin/reports/participation"))
row = next(r for r in participation if r["election_id"] == eid)
check(row["turnout_percent"] == 80.0, row)
step(f"audit chain OK ({chain['checked']} entries); participation report shows 80% turnout")
print("REHEARSAL PASSED")
