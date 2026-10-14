from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.core.db import Base


def test_models_match_migrations(db: Session) -> None:
    """The hand-written migrations and the ORM models must describe the same schema."""
    context = MigrationContext.configure(db.connection())
    diff = compare_metadata(context, Base.metadata)
    assert diff == []
