import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BeforeValidator, Field, StringConstraints, model_validator

from app.core.schemas import ResponseModel, StrictModel
from app.modules.elections.schemas import ElectionSummary


def _upper_strip(value: Any) -> Any:
    return value.strip().upper() if isinstance(value, str) else value


DepartmentCode = Annotated[
    str, BeforeValidator(_upper_strip), StringConstraints(pattern=r"^[A-Z]{2,10}$")
]
DepartmentName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)
]
ManagementName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)
]
Username = Annotated[
    str,
    StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{2,31}$"),
]
MatricPattern = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)
]


class DepartmentCreate(StrictModel):
    name: DepartmentName
    code: DepartmentCode
    management_name: ManagementName
    # Login name of the department's management (ELCOM) account, e.g. "NAITS".
    username: Username
    matric_pattern: MatricPattern | None = None


class DepartmentUpdate(StrictModel):
    name: DepartmentName | None = None
    code: DepartmentCode | None = None
    management_name: ManagementName | None = None
    # Sending null explicitly resets to the system default pattern.
    matric_pattern: MatricPattern | None = None

    @model_validator(mode="after")
    def _non_nullable(self) -> "DepartmentUpdate":
        for field in ("name", "code", "management_name"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class AccountOut(ResponseModel):
    id: uuid.UUID
    username: str
    is_active: bool
    has_password: bool
    is_locked: bool
    last_login_at: datetime | None
    active_sessions: int


class DepartmentOut(ResponseModel):
    id: uuid.UUID
    name: str
    code: str
    extra_codes: list[str]
    management_name: str
    matric_pattern: str | None
    effective_matric_pattern: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    account: AccountOut | None


class SetupLinkOut(ResponseModel):
    """Shown once to the System Admin, who hands it to the department."""

    link: str
    purpose: str
    expires_at: datetime


class DepartmentCreatedOut(ResponseModel):
    department: DepartmentOut
    setup_link: SetupLinkOut


class SessionsRevokedOut(ResponseModel):
    revoked: int


class ElcomAccountSummary(ResponseModel):
    username: str
    last_login_at: datetime | None


class ElcomDepartmentOut(ResponseModel):
    id: uuid.UUID
    name: str
    code: str
    extra_codes: list[str]
    management_name: str
    effective_matric_pattern: str


class ElcomDashboardOut(ResponseModel):
    department: ElcomDepartmentOut
    account: ElcomAccountSummary
    current_election: ElectionSummary | None
    elections_total: int


# Extra matric codes besides the department's own (see Department.extra_codes).
MAX_EXTRA_CODES = 3


class DepartmentCodesUpdate(StrictModel):
    # The service enforces MAX_EXTRA_CODES after removing duplicates.
    extra_codes: Annotated[list[DepartmentCode], Field(max_length=10)]
