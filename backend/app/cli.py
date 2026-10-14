"""Operator commands, run on the server:

python -m app.cli create-admin --username admin
python -m app.cli issue-reset-link --username admin
python -m app.cli verify-audit-chain
python -m app.cli verify-results
"""

import argparse
import getpass
import os
import sys

from sqlalchemy import select

from app.core.db import new_session
from app.core.errors import AppError
from app.core.security import hash_password, validate_new_password
from app.modules.audit import service as audit
from app.modules.auth import service as auth_service
from app.modules.users.models import User, UserRole


def _read_password(username: str) -> str:
    # Non-interactive bootstrap (e.g. first deploy) may pass it via env; the
    # variable should be removed from the environment afterwards.
    from_env = os.environ.get("MV_BOOTSTRAP_ADMIN_PASSWORD")
    if from_env:
        return from_env
    first = getpass.getpass(f"Password for {username}: ")
    if first != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match.")
    return first


def create_admin(username: str) -> None:
    with new_session() as db:
        if db.scalar(select(User.id).where(User.username == username)):
            sys.exit(f"User '{username}' already exists.")
        password = _read_password(username)
        try:
            validate_new_password(password, username=username)
        except AppError as exc:
            sys.exit(exc.message)
        user = User(
            username=username, password_hash=hash_password(password), role=UserRole.SYSTEM_ADMIN
        )
        db.add(user)
        db.flush()
        audit.record(
            db,
            audit.SYSTEM_ACTOR,
            "account.admin_created",
            target_type="user",
            target_id=user.id,
            meta={"username": username, "via": "cli"},
        )
        db.commit()
    print(f"System admin '{username}' created.")


def issue_reset_link(username: str) -> None:
    """Recovery path for a System Admin who has lost their password."""
    with new_session() as db:
        user = db.scalar(select(User).where(User.username == username))
        if user is None:
            sys.exit(f"User '{username}' not found.")
        user.password_hash = None
        auth_service.revoke_sessions(db, user.id)
        token, expires_at = auth_service.issue_reset_token(
            db, user, purpose="RESET", created_by=None
        )
        audit.record(
            db,
            audit.SYSTEM_ACTOR,
            "account.password_reset_issued",
            department_id=user.department_id,
            target_type="user",
            target_id=user.id,
            meta={"via": "cli", "expires_at": expires_at.isoformat()},
        )
        db.commit()
    print(f"One-time link (expires {expires_at:%Y-%m-%d %H:%M} UTC):")
    print(auth_service.reset_link(token))


def reset_totp(username: str) -> None:
    """Turn off two-factor sign-in for someone who lost their phone (verify them first)."""
    with new_session() as db:
        user = db.scalar(select(User).where(User.username == username))
        if user is None:
            sys.exit(f"User '{username}' not found.")
        auth_service.clear_totp(user)
        auth_service.revoke_sessions(db, user.id)
        audit.record(
            db,
            audit.SYSTEM_ACTOR,
            "auth.totp_reset",
            department_id=user.department_id,
            target_type="user",
            target_id=user.id,
            meta={"via": "cli"},
        )
        db.commit()
    print(f"Two-factor sign-in turned off for '{username}'. They must set it up again.")


def audit_anchor() -> None:
    """Print the newest audit hash to record somewhere off this server
    (e.g. a printed register or an email). Truncating the log is then detectable."""
    from app.modules.audit.models import AuditLog

    with new_session() as db:
        entry = db.scalar(select(AuditLog).order_by(AuditLog.id.desc()).limit(1))
    if entry is None:
        sys.exit("The audit log is empty.")
    print(f"entry {entry.id} at {entry.occurred_at.isoformat()}: {entry.hash}")


def verify_audit_chain() -> None:
    with new_session() as db:
        result = audit.verify_chain(db)
    if result.ok:
        print(f"Audit chain OK ({result.checked} entries).")
    else:
        sys.exit(f"Audit chain BROKEN at entry id {result.first_broken_id}.")


def verify_results() -> None:
    """Re-check every counted election (run after restoring a backup)."""
    from app.modules.results.service import recheck_all

    with new_session() as db:
        checked = recheck_all(db)
        failed = 0
        for election, problems in checked:
            print(f"{'OK  ' if not problems else 'FAIL'} {election.title} ({election.slug})")
            for problem in problems:
                print(f"     {problem}")
            failed += bool(problems)
    if failed:
        sys.exit(f"{failed} of {len(checked)} elections FAILED the re-check.")
    print(f"All {len(checked)} counted elections re-checked OK.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create-admin", help="Create a SYSTEM_ADMIN account")
    p.add_argument("--username", required=True)
    p = sub.add_parser("issue-reset-link", help="Issue a one-time password reset link")
    p.add_argument("--username", required=True)
    sub.add_parser("verify-audit-chain", help="Recompute and check the audit hash chain")
    sub.add_parser("audit-anchor", help="Print the newest audit hash for off-site recording")
    sub.add_parser("verify-results", help="Re-check every counted election's ballots and results")
    p = sub.add_parser("seed-demo", help="Create a demo election with voters (development only)")
    p.add_argument("--voters", type=int, default=30)
    p.add_argument("--scheduled", action="store_true", help="schedule but do not open voting")
    p.add_argument("--out", default="demo-voting-codes.csv")
    p.add_argument("--elcom-password", help="set the NAITS password (automated tests)")
    p = sub.add_parser("reset-totp", help="Turn off two-factor sign-in for a user")
    p.add_argument("--username", required=True)
    args = parser.parse_args()

    if args.command == "create-admin":
        create_admin(args.username)
    elif args.command == "issue-reset-link":
        issue_reset_link(args.username)
    elif args.command == "reset-totp":
        reset_totp(args.username)
    elif args.command == "audit-anchor":
        audit_anchor()
    elif args.command == "verify-results":
        verify_results()
    elif args.command == "seed-demo":
        from pathlib import Path

        from app.demo import seed

        seed(args.voters, not args.scheduled, Path(args.out), args.elcom_password)
    else:
        verify_audit_chain()


if __name__ == "__main__":
    main()
