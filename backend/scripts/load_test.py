"""Simulate many students voting at once against a running API.

    python -m app.cli seed-demo --voters 500
    MV_RATE_LIMIT_MULTIPLIER=1000 python run.py --no-reload      # in another terminal
    python scripts/load_test.py --concurrency 40

Every simulated voter checks in with their own code and casts a random valid
ballot. Reports throughput, latency percentiles and any errors, then checks
that every voter is recorded exactly once.
"""

import argparse
import csv
import random
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx


def vote(base: str, slug: str, matric: str, code: str) -> tuple[str, float]:
    started = time.perf_counter()
    with httpx.Client(base_url=base, timeout=30) as client:
        r = client.post(
            f"/api/v1/public/elections/{slug}/check-in",
            json={"matric": matric, "voting_code": code},
        )
        if r.status_code != 200:
            return f"check-in {r.status_code} {r.json().get('error', {}).get('code')}", 0.0
        selections = []
        for position in r.json()["positions"]:
            if position["unopposed"]:
                selections.append(
                    {"position_id": position["id"], "decision": random.choice(["YES", "NO"])}
                )
            else:
                pick = random.choice(position["candidates"])["id"]
                selections.append({"position_id": position["id"], "candidate_ids": [pick]})
        r = client.post(f"/api/v1/public/elections/{slug}/ballots", json={"selections": selections})
        if r.status_code != 201:
            return f"cast {r.status_code} {r.json().get('error', {}).get('code')}", 0.0
    return "ok", time.perf_counter() - started


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://localhost:8000")
    parser.add_argument("--codes", default="demo-voting-codes.csv")
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument(
        "--repeat-fraction", type=float, default=0.05, help="voters who try to vote twice"
    )
    args = parser.parse_args()

    with open(args.codes, newline="") as handle:
        voters = [(r["slug"], r["matric"], r["voting_code"]) for r in csv.DictReader(handle)]
    attempts = voters + random.sample(voters, int(len(voters) * args.repeat_fraction))
    random.shuffle(attempts)

    lock = threading.Lock()
    outcomes: dict[str, int] = {}
    latencies: list[float] = []

    def run(item: tuple[str, str, str]) -> None:
        outcome, latency = vote(args.base, *item)
        with lock:
            outcomes[outcome] = outcomes.get(outcome, 0) + 1
            if latency:
                latencies.append(latency)

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        list(pool.map(run, attempts))
    elapsed = time.perf_counter() - started

    latencies.sort()
    print(
        f"{len(attempts)} attempts ({len(voters)} voters) in {elapsed:.1f}s "
        f"= {outcomes.get('ok', 0) / elapsed:.1f} votes/s"
    )
    if latencies:
        p95 = latencies[int(len(latencies) * 0.95) - 1]
        print(
            f"check-in + cast latency: median {statistics.median(latencies):.3f}s, p95 {p95:.3f}s"
        )
    for outcome, count in sorted(outcomes.items(), key=lambda kv: -kv[1]):
        print(f"  {outcome}: {count}")
    expected_ok = len(voters)
    print(
        "PASS: every voter recorded exactly once"
        if outcomes.get("ok") == expected_ok
        else f"CHECK: expected {expected_ok} successful votes"
    )


if __name__ == "__main__":
    main()
