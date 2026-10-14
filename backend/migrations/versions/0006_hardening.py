"""Phase 6: two-factor sign-in, data retention markers, public register flag.

Revision ID: 0006
Revises: 0005
Create Date: 2026-10-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # TOTP seeds are stored encrypted (AES-GCM, see app.core.crypto).
    op.add_column("users", sa.Column("totp_secret_enc", sa.LargeBinary(), nullable=True))
    op.add_column("users", sa.Column("totp_pending_enc", sa.LargeBinary(), nullable=True))
    op.add_column("users", sa.Column("totp_enabled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("totp_last_counter", sa.BigInteger(), nullable=True))

    op.add_column("elections", sa.Column("pii_purged_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "elections", sa.Column("identities_purged_at", sa.DateTime(timezone=True), nullable=True)
    )

    op.add_column(
        "voter_forms",
        sa.Column("public_register", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("voter_forms", "public_register")
    op.drop_column("elections", "identities_purged_at")
    op.drop_column("elections", "pii_purged_at")
    for column in ("totp_last_counter", "totp_enabled_at", "totp_pending_enc", "totp_secret_enc"):
        op.drop_column("users", column)
