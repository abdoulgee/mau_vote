"""Phase 4: ballots, ballot choices, rejection events, turnout snapshots.

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

choice_kind = postgresql.ENUM("CANDIDATE", "ABSTAIN", "NO", name="ballot_choice_kind", create_type=False)
rejection_reason = postgresql.ENUM(
    "NOT_OPEN",
    "WRONG_DEPARTMENT",
    "BAD_MATRIC_FORMAT",
    "NOT_ELIGIBLE",
    "BAD_CODE",
    "ALREADY_VOTED",
    "INVALID_BALLOT",
    "SESSION_EXPIRED",
    name="vote_rejection_reason",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    choice_kind.create(bind, checkfirst=True)
    rejection_reason.create(bind, checkfirst=True)

    op.create_table(
        "ballots",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["election_id"], ["elections.id"], name="fk_ballots_election_id_elections", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ballots"),
        sa.UniqueConstraint("id", "election_id", name="uq_ballots_id_election_id"),
    )
    op.create_index("ix_ballots_election_id", "ballots", ["election_id"])

    op.create_table(
        "ballot_choices",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("ballot_id", sa.Uuid(), nullable=False),
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.Column("position_id", sa.Uuid(), nullable=False),
        sa.Column("candidate_id", sa.Uuid(), nullable=True),
        sa.Column("kind", choice_kind, nullable=False),
        sa.CheckConstraint(
            "(kind = 'ABSTAIN') = (candidate_id IS NULL)", name="ck_ballot_choices_kind_candidate"
        ),
        sa.ForeignKeyConstraint(
            ["ballot_id", "election_id"], ["ballots.id", "ballots.election_id"], name="fk_ballot_choices_ballot_election"
        ),
        sa.ForeignKeyConstraint(
            ["position_id", "election_id"],
            ["positions.id", "positions.election_id"],
            name="fk_ballot_choices_position_election",
        ),
        sa.ForeignKeyConstraint(
            ["candidate_id", "position_id"],
            ["candidates.id", "candidates.position_id"],
            name="fk_ballot_choices_candidate_position",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ballot_choices"),
        sa.UniqueConstraint(
            "ballot_id",
            "position_id",
            "candidate_id",
            name="uq_ballot_choices_ballot_position_candidate",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index(
        "ix_ballot_choices_election_position", "ballot_choices", ["election_id", "position_id"]
    )

    op.create_table(
        "vote_rejection_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.Column("reason", rejection_reason, nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["election_id"],
            ["elections.id"],
            name="fk_vote_rejection_events_election_id_elections",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_vote_rejection_events"),
    )
    op.create_index(
        "ix_vote_rejection_events_election_id", "vote_rejection_events", ["election_id"]
    )

    op.create_table(
        "turnout_snapshots",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.Column("taken_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("eligible_count", sa.Integer(), nullable=True),
        sa.Column("voted_count", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["election_id"],
            ["elections.id"],
            name="fk_turnout_snapshots_election_id_elections",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_turnout_snapshots"),
    )
    op.create_index(
        "ix_turnout_snapshots_election_taken", "turnout_snapshots", ["election_id", "taken_at"]
    )

    # Ballots may only be added while the election is OPEN. The only exception
    # is the post-close seal (Phase 5), which runs inside a SECURITY DEFINER
    # function that sets mauvote.seal_election for its own transaction.
    op.execute(
        """
        CREATE FUNCTION mv_ballot_insert_guard() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF current_setting('mauvote.seal_election', true) = NEW.election_id::text THEN
                RETURN NEW;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM elections WHERE id = NEW.election_id AND status = 'OPEN'
            ) THEN
                RAISE EXCEPTION 'ballots can only be cast while the election is open'
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END
        $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION mv_ballot_immutable() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE'
               AND current_setting('mauvote.seal_election', true) = OLD.election_id::text THEN
                RETURN OLD;
            END IF;
            RAISE EXCEPTION 'table % is append-only', TG_TABLE_NAME
                USING ERRCODE = 'insufficient_privilege';
        END
        $$
        """
    )
    for table in ("ballots", "ballot_choices"):
        op.execute(
            f"""
            CREATE TRIGGER {table}_insert_guard BEFORE INSERT ON {table}
            FOR EACH ROW EXECUTE FUNCTION mv_ballot_insert_guard()
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER {table}_immutable BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION mv_ballot_immutable()
            """
        )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mv_app') THEN
                GRANT SELECT, INSERT
                    ON ballots, ballot_choices, vote_rejection_events, turnout_snapshots TO mv_app;
            END IF;
        END
        $$
        """
    )


def downgrade() -> None:
    op.drop_table("turnout_snapshots")
    op.drop_table("vote_rejection_events")
    op.drop_table("ballot_choices")
    op.drop_table("ballots")
    op.execute("DROP FUNCTION IF EXISTS mv_ballot_immutable()")
    op.execute("DROP FUNCTION IF EXISTS mv_ballot_insert_guard()")
    rejection_reason.drop(op.get_bind(), checkfirst=True)
    choice_kind.drop(op.get_bind(), checkfirst=True)
