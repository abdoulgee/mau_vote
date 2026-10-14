"""Phase 5: sealing, election results, result entries.

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

result_status = postgresql.ENUM(
    "DRAFT", "VERIFIED", "PUBLISHED", "FAILED", name="result_status", create_type=False
)
choice_kind = postgresql.ENUM("CANDIDATE", "ABSTAIN", "NO", name="ballot_choice_kind", create_type=False)


def upgrade() -> None:
    result_status.create(op.get_bind(), checkfirst=True)
    op.add_column("elections", sa.Column("sealed_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "election_results",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.Column("status", result_status, nullable=False),
        sa.Column("total_ballots", sa.Integer(), nullable=False),
        sa.Column("eligible_count", sa.Integer(), nullable=True),
        sa.Column("consumed_count", sa.Integer(), nullable=False),
        sa.Column("ballot_digest", sa.CHAR(64), nullable=True),
        sa.Column("result_hash", sa.CHAR(64), nullable=True),
        sa.Column("snapshot", postgresql.JSONB(), nullable=True),
        sa.Column("problems", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_by", sa.Uuid(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_note", sa.Text(), nullable=True),
        sa.Column("published_by", sa.Uuid(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["election_id"],
            ["elections.id"],
            name="fk_election_results_election_id_elections",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by"], ["users.id"], name="fk_election_results_verified_by_users", ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["published_by"], ["users.id"], name="fk_election_results_published_by_users", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_election_results"),
        sa.UniqueConstraint("election_id", name="uq_election_results_election_id"),
    )

    op.create_table(
        "result_entries",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("result_id", sa.Uuid(), nullable=False),
        sa.Column("position_id", sa.Uuid(), nullable=False),
        sa.Column("candidate_id", sa.Uuid(), nullable=True),
        sa.Column("kind", choice_kind, nullable=False),
        sa.Column("votes", sa.Integer(), nullable=False),
        sa.Column("rank", sa.SmallInteger(), nullable=True),
        sa.Column("is_winner", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_tie", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(
            ["result_id"], ["election_results.id"], name="fk_result_entries_result_id_election_results"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_result_entries"),
        sa.UniqueConstraint(
            "result_id",
            "position_id",
            "candidate_id",
            "kind",
            name="uq_result_entries_result_position_candidate_kind",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index("ix_result_entries_result_id", "result_entries", ["result_id"])

    # Verified results cannot change their numbers; published results cannot
    # change at all. Entries are written once.
    op.execute(
        """
        CREATE FUNCTION mv_results_guard() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' OR OLD.status = 'PUBLISHED' THEN
                RAISE EXCEPTION 'published or recorded results cannot be changed'
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF OLD.status = 'VERIFIED' AND (
                NEW.ballot_digest IS DISTINCT FROM OLD.ballot_digest
                OR NEW.result_hash IS DISTINCT FROM OLD.result_hash
                OR NEW.snapshot IS DISTINCT FROM OLD.snapshot
                OR NEW.total_ballots IS DISTINCT FROM OLD.total_ballots
            ) THEN
                RAISE EXCEPTION 'verified results cannot be changed'
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            RETURN NEW;
        END
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER election_results_guard BEFORE UPDATE OR DELETE ON election_results
        FOR EACH ROW EXECUTE FUNCTION mv_results_guard()
        """
    )
    op.execute(
        """
        CREATE TRIGGER result_entries_append_only BEFORE UPDATE OR DELETE ON result_entries
        FOR EACH ROW EXECUTE FUNCTION mv_forbid_modification()
        """
    )

    # Post-close seal (docs/ARCHITECTURE.md §10.4). Runs as the table owner
    # (SECURITY DEFINER) because the app role may not delete ballots:
    #   1. rewrite the election's ballots and choices in random order, so
    #      physical row order no longer reflects the order votes were cast;
    #   2. touch every entitlement (and open-mode identity record) in one
    #      statement, so they share one transaction id instead of each
    #      carrying the id of the transaction that also stored a ballot.
    # Dead row versions are then removed by VACUUM (outside a transaction).
    op.execute(
        """
        CREATE FUNCTION mv_seal_election(target uuid) RETURNS integer
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM elections WHERE id = target AND status = 'CLOSED' AND sealed_at IS NULL
            ) THEN
                RAISE EXCEPTION 'election % is not closed, or is already sealed', target;
            END IF;
            PERFORM set_config('mauvote.seal_election', target::text, true);

            CREATE TEMP TABLE seal_ballots ON COMMIT DROP AS
                SELECT id, election_id FROM ballots WHERE election_id = target ORDER BY random();
            CREATE TEMP TABLE seal_choices ON COMMIT DROP AS
                SELECT ballot_id, election_id, position_id, candidate_id, kind
                FROM ballot_choices WHERE election_id = target ORDER BY random();

            DELETE FROM ballot_choices WHERE election_id = target;
            DELETE FROM ballots WHERE election_id = target;
            INSERT INTO ballots (id, election_id) SELECT id, election_id FROM seal_ballots;
            INSERT INTO ballot_choices (ballot_id, election_id, position_id, candidate_id, kind)
                SELECT ballot_id, election_id, position_id, candidate_id, kind FROM seal_choices;

            UPDATE voting_entitlements SET status = status WHERE election_id = target;
            UPDATE voter_submissions SET updated_at = updated_at
                WHERE election_id = target AND source = 'OPEN_CHECKIN';
            UPDATE elections SET sealed_at = clock_timestamp() WHERE id = target;

            PERFORM set_config('mauvote.seal_election', '', true);
            RETURN (SELECT count(*) FROM ballots WHERE election_id = target);
        END
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION mv_seal_election(uuid) FROM PUBLIC")

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mv_app') THEN
                GRANT SELECT, INSERT, UPDATE ON election_results TO mv_app;
                GRANT SELECT, INSERT ON result_entries TO mv_app;
                GRANT EXECUTE ON FUNCTION mv_seal_election(uuid) TO mv_app;
            END IF;
        END
        $$
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS mv_seal_election(uuid)")
    op.drop_table("result_entries")
    op.drop_table("election_results")
    op.execute("DROP FUNCTION IF EXISTS mv_results_guard()")
    op.drop_column("elections", "sealed_at")
    result_status.drop(op.get_bind(), checkfirst=True)
