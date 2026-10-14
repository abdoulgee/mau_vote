"""Demo data for local development (refuses to run in production).

    python -m app.cli seed-demo --voters 50

Creates the IFT department (management NAITS), a Registry-mode election with
candidates, N approved voters, and opens voting. Voting codes are written to
demo-voting-codes.csv so you can vote in the browser or run the load test.
"""

import csv
import secrets
import sys
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import new_session
from app.core.security import hash_password, new_voting_code, voting_code_hmac
from app.modules.audit.models import AuditActorType
from app.modules.audit.service import SYSTEM_ACTOR, AuditActor
from app.modules.auth.deps import Principal
from app.modules.candidates.models import Candidate
from app.modules.departments.models import Department
from app.modules.departments.schemas import DepartmentCreate
from app.modules.departments.service import create_department
from app.modules.elections import lifecycle
from app.modules.elections.lifecycle import Action
from app.modules.elections.models import VotingMode
from app.modules.elections.schemas import ElectionCreate
from app.modules.elections.service import create_election, db_now
from app.modules.positions.models import Position
from app.modules.users.models import User, UserRole
from app.modules.voter_registry.forms import get_form
from app.modules.voter_registry.models import (
    EntitlementStatus,
    SubmissionSource,
    SubmissionStatus,
    VoterSubmission,
    VotingEntitlement,
)

BALLOT = [
    ("President", 1, ["Amina Bello", "Chinedu Okafor", "Yusuf Adamu"]),
    ("General Secretary", 1, ["Fatima Musa", "Ibrahim Sani"]),
    ("Financial Secretary", 1, ["Grace Eze", "Musa Danjuma"]),
    ("PRO", 1, ["Halima Usman"]),  # unopposed: Yes/No vote
]
FIRST_NAMES = [
    "Aisha",
    "Bala",
    "Chioma",
    "David",
    "Esther",
    "Femi",
    "Gambo",
    "Hauwa",
    "Ifeanyi",
    "Jamila",
]
LAST_NAMES = [
    "Abubakar",
    "Bello",
    "Chukwu",
    "Danladi",
    "Eze",
    "Garba",
    "Ibrahim",
    "Lawal",
    "Musa",
    "Okoro",
]


def seed(voters: int, open_voting: bool, out: Path, elcom_password: str | None = None) -> None:
    if get_settings().is_production:
        sys.exit("seed-demo refuses to run in production.")
    with new_session() as db:
        department = db.scalar(select(Department).where(Department.code == "IFT"))
        password = None
        if department is None:
            department, _, _ = create_department(
                db,
                SYSTEM_ACTOR,
                DepartmentCreate(
                    name="Information Technology",
                    code="IFT",
                    management_name="NAITS",
                    username="NAITS",
                ),
            )
            created = db.scalar(select(User).where(User.department_id == department.id))
            if created is None:  # pragma: no cover
                sys.exit("Department account was not created.")
            password = "demo-" + secrets.token_urlsafe(9)
            created.password_hash = hash_password(password)
            db.commit()
        account = db.scalar(select(User).where(User.department_id == department.id))
        if account is None:
            sys.exit("The IFT department has no management account.")
        if elcom_password:
            # Known password for automated end-to-end tests (development only).
            account.password_hash = hash_password(elcom_password)
            account.is_active = True
            department.is_active = True
            db.commit()
        principal = Principal(
            user_id=account.id,
            username=account.username,
            role=UserRole.DEPARTMENT_ELCOM,
            department_id=department.id,
            session_id=account.id,
        )
        actor = AuditActor(AuditActorType.DEPARTMENT_ELCOM, user_id=account.id)

        now = db_now(db)
        election = create_election(
            db,
            actor,
            principal,
            ElectionCreate(title=f"NAITS Demo Election {now.year}", year=now.year),
        )
        for order, (title, seats, names) in enumerate(BALLOT):
            position = Position(
                election_id=election.id, title=title, max_selections=seats, display_order=order
            )
            db.add(position)
            db.flush()
            for i, name in enumerate(names):
                db.add(
                    Candidate(
                        election_id=election.id,
                        position_id=position.id,
                        full_name=name,
                        level="300",
                        display_order=i,
                        manifesto=f"{name} will push for better welfare, transparent dues"
                        " and more workshops.",
                    )
                )
        election.voting_mode = VotingMode.REGISTRY
        election.opens_at = now + timedelta(minutes=10)
        election.closes_at = now + timedelta(hours=8)
        form = get_form(db, election)
        form.schema_locked_at = now

        rows = []
        for n in range(voters):
            matric = f"IFT/24U/{1000 + n}"
            name = f"{FIRST_NAMES[n % 10]} {LAST_NAMES[(n // 10) % 10]}"
            code = new_voting_code()
            submission = VoterSubmission(
                election_id=election.id,
                source=SubmissionSource.REGISTRY_FORM,
                matric_raw=matric,
                matric_normalized=matric,
                full_name=name,
                level="200",
                answers={},
                status=SubmissionStatus.ELIGIBLE,
                voting_code_hmac=voting_code_hmac(election.id, code),
            )
            db.add(submission)
            db.flush()
            db.add(
                VotingEntitlement(
                    election_id=election.id,
                    submission_id=submission.id,
                    matric_normalized=matric,
                    status=EntitlementStatus.AVAILABLE,
                )
            )
            rows.append((matric, name, code))
        db.commit()

        lifecycle.transition(db, election.id, Action.SCHEDULE, actor, role=None, department_id=None)
        if open_voting:
            lifecycle.transition(db, election.id, Action.OPEN, actor, role=None, department_id=None)

        with out.open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["matric", "full_name", "voting_code", "slug", "election_id"])
            writer.writerows((m, n, c, election.slug, election.id) for m, n, c in rows)

        print(f"Election: {election.title} ({'OPEN' if open_voting else 'SCHEDULED'})")
        print(f"Public page:  http://localhost:3000/e/{election.slug}")
        print(f"Vote:         http://localhost:3000/e/{election.slug}/vote")
        print(f"{voters} voters and their codes: {out}")
        if password:
            print(f"ELCOM sign-in: username NAITS, password {password}  (local demo only)")
        else:
            print("ELCOM sign-in: the existing NAITS account (password unchanged)")
