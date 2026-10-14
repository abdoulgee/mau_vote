"""Phase 2: elections, positions, candidates.

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

election_status = postgresql.ENUM(
    "DRAFT",
    "SCHEDULED",
    "OPEN",
    "CLOSED",
    "RESULTS_PENDING",
    "RESULTS_VERIFIED",
    "PUBLISHED",
    "ARCHIVED",
    "CANCELLED",
    name="election_status",
    create_type=False,
)
voting_mode = postgresql.ENUM("REGISTRY", "OPEN", name="voting_mode", create_type=False)
unopposed_rule = postgresql.ENUM("YES_NO", "AUTO_ELECT", name="unopposed_rule", create_type=False)


def ts(name: str, nullable: bool = True) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    bind = op.get_bind()
    election_status.create(bind, checkfirst=True)
    voting_mode.create(bind, checkfirst=True)
    unopposed_rule.create(bind, checkfirst=True)

    op.create_table(
        "elections",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("department_code", sa.String(10), nullable=False),
        sa.Column("accepted_codes", postgresql.ARRAY(sa.String(10)), nullable=False),
        sa.Column("matric_pattern", sa.Text(), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("year", sa.SmallInteger(), nullable=False),
        sa.Column("slug", sa.String(40), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("voting_mode", voting_mode, nullable=True),
        ts("open_mode_ack_at"),
        sa.Column("status", election_status, server_default=sa.text("'DRAFT'"), nullable=False),
        ts("opens_at"),
        ts("closes_at"),
        ts("scheduled_at"),
        ts("opened_at"),
        ts("closed_at"),
        ts("published_at"),
        ts("archived_at"),
        ts("cancelled_at"),
        sa.Column("close_reason", sa.Text(), nullable=True),
        sa.Column("cancel_reason", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        *timestamps(),
        sa.CheckConstraint("closes_at > opens_at", name="ck_elections_window_order"),
        sa.CheckConstraint("year BETWEEN 2000 AND 2100", name="ck_elections_year_range"),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name="fk_elections_department_id_departments",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name="fk_elections_created_by_users", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_elections"),
        sa.UniqueConstraint("slug", name="uq_elections_slug"),
    )
    op.create_index("ix_elections_department_id_year", "elections", ["department_id", "year"])
    op.create_index("ix_elections_status_opens_at", "elections", ["status", "opens_at"])
    op.create_index("ix_elections_status_closes_at", "elections", ["status", "closes_at"])

    op.create_table(
        "positions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("display_order", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("max_selections", sa.SmallInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column("allow_abstain", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "unopposed_rule", unopposed_rule, server_default=sa.text("'YES_NO'"), nullable=False
        ),
        *timestamps(),
        sa.CheckConstraint(
            "max_selections BETWEEN 1 AND 20", name="ck_positions_max_selections_range"
        ),
        sa.ForeignKeyConstraint(
            ["election_id"],
            ["elections.id"],
            name="fk_positions_election_id_elections",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_positions"),
        sa.UniqueConstraint("id", "election_id", name="uq_positions_id_election_id"),
    )
    op.create_index("ix_positions_election_id", "positions", ["election_id"])
    op.create_index(
        "uq_positions_election_lower_title",
        "positions",
        ["election_id", sa.text("lower(title)")],
        unique=True,
    )

    op.create_table(
        "candidates",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.Column("position_id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.Text(), nullable=False),
        sa.Column("ballot_name", sa.Text(), nullable=True),
        sa.Column("matric_normalized", sa.String(40), nullable=True),
        sa.Column("level", sa.String(10), nullable=True),
        sa.Column("photo_path", sa.Text(), nullable=True),
        sa.Column("manifesto", sa.Text(), nullable=True),
        sa.Column("display_order", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        *timestamps(),
        sa.ForeignKeyConstraint(
            ["election_id"],
            ["elections.id"],
            name="fk_candidates_election_id_elections",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["position_id", "election_id"],
            ["positions.id", "positions.election_id"],
            name="fk_candidates_position_election",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_candidates"),
        sa.UniqueConstraint("id", "position_id", name="uq_candidates_id_position_id"),
    )
    op.create_index("ix_candidates_position_id", "candidates", ["position_id"])
    op.create_index(
        "uq_candidates_election_matric",
        "candidates",
        ["election_id", "matric_normalized"],
        unique=True,
        postgresql_where=sa.text("matric_normalized IS NOT NULL"),
    )

    # Defense in depth for "the ballot is frozen once the election leaves
    # DRAFT": even a bug in the service layer cannot add, edit or remove a
    # position or candidate of a scheduled/open/closed election.
    op.execute(
        """
        CREATE FUNCTION mv_require_draft_election() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE
            target uuid;
            current_status election_status;
        BEGIN
            IF TG_OP = 'DELETE' THEN
                target := OLD.election_id;
            ELSE
                target := NEW.election_id;
            END IF;
            SELECT status INTO current_status FROM elections WHERE id = target;
            IF current_status IS DISTINCT FROM 'DRAFT' THEN
                RAISE EXCEPTION 'election % is not in DRAFT; its ballot is frozen', target
                    USING ERRCODE = 'check_violation';
            END IF;
            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END
        $$
        """
    )
    for table in ("positions", "candidates"):
        op.execute(
            f"""
            CREATE TRIGGER {table}_require_draft
            BEFORE INSERT OR UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION mv_require_draft_election()
            """
        )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mv_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON elections, positions, candidates TO mv_app;
            END IF;
        END
        $$
        """
    )


def downgrade() -> None:
    op.drop_table("candidates")
    op.drop_table("positions")
    op.execute("DROP FUNCTION IF EXISTS mv_require_draft_election()")
    op.drop_table("elections")
    bind = op.get_bind()
    unopposed_rule.drop(bind, checkfirst=True)
    voting_mode.drop(bind, checkfirst=True)
    election_status.drop(bind, checkfirst=True)
