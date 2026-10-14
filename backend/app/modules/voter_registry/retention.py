"""D12 data retention, run by the worker.

After results are published (or the election is cancelled):
  * after `pii_retention_days`: custom answers (phone, email, ...) are deleted;
  * after `identity_retention_days`: names and matric numbers are anonymised.
Both periods are System Admin settings (app.modules.settings), defaulting to the env.
Counts, results and the audit log are kept, so history stays intact.
"""

from datetime import timedelta

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.orm import Session

from app.modules.audit.service import SYSTEM_ACTOR
from app.modules.elections.models import Election, ElectionStatus
from app.modules.elections.service import audit_election, db_now
from app.modules.settings import service as settings_service
from app.modules.voter_registry.models import VoterSubmission

FINISHED = (ElectionStatus.PUBLISHED, ElectionStatus.ARCHIVED)


def _finished_before(cutoff):  # type: ignore[no-untyped-def]
    return or_(
        and_(Election.status.in_(FINISHED), Election.published_at < cutoff),
        and_(Election.status == ElectionStatus.CANCELLED, Election.cancelled_at < cutoff),
    )


def purge_expired(db: Session) -> dict[str, int]:
    pii_days, identity_days = settings_service.retention_days(db)
    now = db_now(db)
    contact = identities = 0

    pii_cutoff = now - timedelta(days=pii_days)
    for election in db.scalars(
        select(Election).where(_finished_before(pii_cutoff), Election.pii_purged_at.is_(None))
    ):
        rows = db.execute(
            update(VoterSubmission)
            .where(VoterSubmission.election_id == election.id)
            .values(answers={})
        ).rowcount  # type: ignore[attr-defined]
        election.pii_purged_at = now
        audit_election(
            db, SYSTEM_ACTOR, "retention.contact_data_deleted", election, {"records": rows}
        )
        contact += 1

    identity_cutoff = now - timedelta(days=identity_days)
    for election in db.scalars(
        select(Election).where(
            _finished_before(identity_cutoff), Election.identities_purged_at.is_(None)
        )
    ):
        params = {"e": election.id}
        # 'REMOVED-' + 32 hex characters keeps the unique indexes satisfied.
        db.execute(
            text(
                "UPDATE voter_submissions SET full_name = '(removed)', matric_raw = '',"
                " matric_normalized = 'REMOVED-' || replace(id::text, '-', ''),"
                " answers = '{}'::jsonb, voting_code_hmac = NULL,"
                " dispute_reason = NULL, rejection_reason = NULL"
                " WHERE election_id = :e"
            ),
            params,
        )
        db.execute(
            text(
                "UPDATE voting_entitlements"
                " SET matric_normalized = 'REMOVED-' || replace(id::text, '-', '')"
                " WHERE election_id = :e"
            ),
            params,
        )
        count = db.scalar(select(func.count()).where(VoterSubmission.election_id == election.id))
        election.identities_purged_at = now
        election.pii_purged_at = election.pii_purged_at or now
        audit_election(
            db, SYSTEM_ACTOR, "retention.identities_anonymised", election, {"records": count}
        )
        identities += 1

    db.commit()
    return {"contact_data_deleted": contact, "identities_anonymised": identities}
