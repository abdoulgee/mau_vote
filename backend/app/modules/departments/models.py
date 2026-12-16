import uuid

from sqlalchemy import CheckConstraint, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin


class Department(TimestampMixin, Base):
    __tablename__ = "departments"
    __table_args__ = (
        CheckConstraint("code ~ '^[A-Z]{2,10}$'", name="code_format"),
        Index("uq_departments_lower_name", func.lower(text("name")), unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(Text)
    # Canonical department code, e.g. "IFT". Elections snapshot it at creation,
    # so changing it later does not alter how past elections validated matrics.
    code: Mapped[str] = mapped_column(String(10), unique=True)
    # Other codes the department's matric numbers may carry (e.g. the code it
    # had before a rename). Set by the ELCOM; new elections start with them.
    extra_codes: Mapped[list[str]] = mapped_column(
        ARRAY(String(10)), default=list, server_default=text("'{}'")
    )
    # The department's management body, e.g. "NAITS". It *is* the ELCOM.
    management_name: Mapped[str] = mapped_column(Text)
    # NULL means "use the platform default" (System Admin settings, else
    # app.core.matric.DEFAULT_MATRIC_PATTERN).
    matric_pattern: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
