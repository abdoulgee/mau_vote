"""Phase 3: voter forms, form fields, submissions, voting entitlements.

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def enum(name: str, *values: str) -> postgresql.ENUM:
    return postgresql.ENUM(*values, name=name, create_type=False)


form_status = enum("voter_form_status", "DRAFT", "OPEN", "CLOSED")
field_type = enum(
    "form_field_type", "TEXT", "NUMBER", "PHONE", "EMAIL", "DROPDOWN", "RADIO", "CHECKBOX", "TEXTAREA"
)
system_role = enum("form_system_role", "MATRIC", "FULL_NAME")
submission_source = enum("submission_source", "REGISTRY_FORM", "OPEN_CHECKIN")
submission_status = enum("submission_status", "PENDING", "ELIGIBLE", "REJECTED")
entitlement_status = enum("entitlement_status", "AVAILABLE", "CONSUMED", "REVOKED")
ENUMS = (form_status, field_type, system_role, submission_source, submission_status, entitlement_status)


def timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def uuid_pk() -> sa.Column:
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    bind = op.get_bind()
    for e in ENUMS:
        e.create(bind, checkfirst=True)

    op.create_table(
        "voter_forms",
        uuid_pk(),
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", form_status, server_default=sa.text("'DRAFT'"), nullable=False),
        sa.Column("opens_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("auto_approve", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("schema_locked_at", sa.DateTime(timezone=True), nullable=True),
        *timestamps(),
        sa.ForeignKeyConstraint(
            ["election_id"], ["elections.id"], name="fk_voter_forms_election_id_elections", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_voter_forms"),
        sa.UniqueConstraint("election_id", name="uq_voter_forms_election_id"),
    )

    op.create_table(
        "voter_form_fields",
        uuid_pk(),
        sa.Column("form_id", sa.Uuid(), nullable=False),
        sa.Column("field_key", sa.String(40), nullable=False),
        sa.Column("system_role", system_role, nullable=True),
        sa.Column("field_type", field_type, nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("placeholder", sa.Text(), nullable=True),
        sa.Column("help_text", sa.Text(), nullable=True),
        sa.Column("required", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("options", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("validation", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("is_sensitive", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("display_order", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(
            ["form_id"], ["voter_forms.id"], name="fk_voter_form_fields_form_id_voter_forms", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_voter_form_fields"),
        sa.UniqueConstraint("form_id", "field_key", name="uq_voter_form_fields_form_id_field_key"),
    )
    op.create_index("ix_voter_form_fields_form_id", "voter_form_fields", ["form_id"])

    op.create_table(
        "voter_submissions",
        uuid_pk(),
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.Column("source", submission_source, nullable=False),
        sa.Column("matric_raw", sa.String(80), nullable=False),
        sa.Column("matric_normalized", sa.String(40), nullable=False),
        sa.Column("full_name", sa.Text(), nullable=False),
        sa.Column("level", sa.String(20), nullable=True),
        sa.Column("answers", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("status", submission_status, nullable=False),
        sa.Column("disputed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("dispute_reason", sa.Text(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voting_code_hmac", sa.LargeBinary(), nullable=True),
        sa.Column("code_reissue_count", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        *timestamps(),
        sa.ForeignKeyConstraint(
            ["election_id"],
            ["elections.id"],
            name="fk_voter_submissions_election_id_elections",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"], ["users.id"], name="fk_voter_submissions_reviewed_by_users", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_voter_submissions"),
    )
    op.create_index(
        "uq_voter_submissions_live_matric",
        "voter_submissions",
        ["election_id", "matric_normalized"],
        unique=True,
        postgresql_where=sa.text("status <> 'REJECTED'"),
    )
    op.create_index(
        "ix_voter_submissions_election_status", "voter_submissions", ["election_id", "status"]
    )
    op.execute(
        "CREATE INDEX ix_voter_submissions_full_name_trgm ON voter_submissions"
        " USING gin (lower(full_name) gin_trgm_ops)"
    )

    op.create_table(
        "voting_entitlements",
        uuid_pk(),
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column("matric_normalized", sa.String(40), nullable=False),
        sa.Column("status", entitlement_status, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["election_id"],
            ["elections.id"],
            name="fk_voting_entitlements_election_id_elections",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["voter_submissions.id"],
            name="fk_voting_entitlements_submission_id_voter_submissions",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_voting_entitlements"),
        sa.UniqueConstraint("submission_id", name="uq_voting_entitlements_submission_id"),
    )
    op.create_index(
        "uq_voting_entitlements_live_matric",
        "voting_entitlements",
        ["election_id", "matric_normalized"],
        unique=True,
        postgresql_where=sa.text("status <> 'REVOKED'"),
    )
    op.create_index(
        "ix_voting_entitlements_election_status", "voting_entitlements", ["election_id", "status"]
    )

    # Every election has a voter form; create one for elections made in Phase 2.
    op.execute(
        """
        WITH new_forms AS (
            INSERT INTO voter_forms (election_id, title)
            SELECT e.id, e.title || ' — voter registration'
            FROM elections e
            WHERE NOT EXISTS (SELECT 1 FROM voter_forms f WHERE f.election_id = e.id)
            RETURNING id
        )
        INSERT INTO voter_form_fields
            (form_id, field_key, system_role, field_type, label, placeholder, help_text,
             required, display_order)
        SELECT id, 'matric', 'MATRIC'::form_system_role, 'TEXT'::form_field_type, 'Matric number',
               'e.g. IFT/23U/1234', NULL, true, 0
        FROM new_forms
        UNION ALL
        SELECT id, 'full_name', 'FULL_NAME'::form_system_role, 'TEXT'::form_field_type, 'Full name', NULL,
               'As it appears on your student ID.', true, 1
        FROM new_forms
        """
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mv_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE
                    ON voter_forms, voter_form_fields, voter_submissions TO mv_app;
                -- Entitlements are never deleted: they are the record of who voted.
                GRANT SELECT, INSERT, UPDATE ON voting_entitlements TO mv_app;
            END IF;
        END
        $$
        """
    )


def downgrade() -> None:
    op.drop_table("voting_entitlements")
    op.drop_table("voter_submissions")
    op.drop_table("voter_form_fields")
    op.drop_table("voter_forms")
    bind = op.get_bind()
    for e in reversed(ENUMS):
        e.drop(bind, checkfirst=True)
