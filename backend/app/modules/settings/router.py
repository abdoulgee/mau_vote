from fastapi import APIRouter, Depends

from app.modules.auth.deps import Actor, AdminPrincipal, DbSession, require_admin
from app.modules.settings import service
from app.modules.settings.schemas import SettingsOut, SettingsUpdate

router = APIRouter(
    prefix="/admin/settings", tags=["admin: settings"], dependencies=[Depends(require_admin)]
)


@router.get("", response_model=SettingsOut)
def get_settings(_: AdminPrincipal, db: DbSession) -> SettingsOut:
    return service.read(db)


@router.patch("", response_model=SettingsOut)
def update_settings(body: SettingsUpdate, actor: Actor, db: DbSession) -> SettingsOut:
    return service.update(db, actor, body)
