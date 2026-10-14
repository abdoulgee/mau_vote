"""Imports every model so Base.metadata is complete (Alembic, tests)."""

from app.modules.audit.models import AuditLog
from app.modules.ballots.models import Ballot, BallotChoice
from app.modules.candidates.models import Candidate
from app.modules.departments.models import Department
from app.modules.elections.models import Election
from app.modules.positions.models import Position
from app.modules.results.models import ElectionResult, ResultEntry
from app.modules.users.models import PasswordResetToken, User, UserSession
from app.modules.voter_registry.models import (
    VoterForm,
    VoterFormField,
    VoterSubmission,
    VotingEntitlement,
)
from app.modules.voting.models import TurnoutSnapshot, VoteRejectionEvent

__all__ = [
    "AuditLog",
    "Ballot",
    "BallotChoice",
    "Candidate",
    "Department",
    "Election",
    "ElectionResult",
    "PasswordResetToken",
    "Position",
    "ResultEntry",
    "TurnoutSnapshot",
    "User",
    "UserSession",
    "VoteRejectionEvent",
    "VoterForm",
    "VoterFormField",
    "VoterSubmission",
    "VotingEntitlement",
]
