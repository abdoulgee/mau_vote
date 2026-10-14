import uuid
from datetime import datetime

from pydantic import Field

from app.core.schemas import ResponseModel, StrictModel
from app.modules.users.models import UserRole


class LoginRequest(StrictModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)
    # Only for accounts with two-factor sign-in turned on.
    totp_code: str | None = Field(default=None, max_length=12)


class ChangePasswordRequest(StrictModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class ResetPasswordRequest(StrictModel):
    token: str = Field(min_length=20, max_length=128)
    new_password: str = Field(min_length=1, max_length=256)


class DepartmentSummary(ResponseModel):
    id: uuid.UUID
    name: str
    code: str
    management_name: str


class MeResponse(ResponseModel):
    id: uuid.UUID
    username: str
    role: UserRole
    department: DepartmentSummary | None
    totp_enabled: bool
    # True when this account must turn on two-factor sign-in before using the app.
    totp_required: bool


class SessionOut(ResponseModel):
    id: uuid.UUID
    device: str | None
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    is_current: bool


class TotpSetupRequest(StrictModel):
    current_password: str = Field(min_length=1, max_length=256)


class TotpSetupOut(ResponseModel):
    secret: str
    otpauth_uri: str


class TotpConfirmRequest(StrictModel):
    code: str = Field(min_length=6, max_length=12)


class TotpDisableRequest(StrictModel):
    current_password: str = Field(min_length=1, max_length=256)
    code: str = Field(min_length=6, max_length=12)
