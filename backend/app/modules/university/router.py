from fastapi import APIRouter, Depends, File, UploadFile

from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.auth.deps import Actor, AdminPrincipal, DbSession, require_admin
from app.modules.university import service
from app.modules.university.schemas import UniversityOut, UniversityUpdate

admin_router = APIRouter(
    prefix="/admin/university", tags=["admin: university"], dependencies=[Depends(require_admin)]
)
public_router = APIRouter(prefix="/public/university", tags=["public"])


@public_router.get("", response_model=UniversityOut)
def public_profile(db: DbSession) -> UniversityOut:
    return service.read(db)


@admin_router.get("", response_model=UniversityOut)
def get_profile(_: AdminPrincipal, db: DbSession) -> UniversityOut:
    return service.read(db)


@admin_router.put("", response_model=UniversityOut)
def update_profile(body: UniversityUpdate, actor: Actor, db: DbSession) -> UniversityOut:
    return service.update(db, actor, body)


@admin_router.put("/people/{person_id}/photo", response_model=UniversityOut)
def upload_photo(
    person_id: str, actor: Actor, db: DbSession, photo: UploadFile = File(...)
) -> UniversityOut:
    limit = get_settings().max_photo_bytes
    data = photo.file.read(limit + 1)
    if len(data) > limit:
        raise AppError(413, "PHOTO_TOO_LARGE", "Photos must be 2 MB or smaller.")
    return service.set_photo(db, actor, person_id, data)


@admin_router.delete("/people/{person_id}/photo", response_model=UniversityOut)
def remove_photo(person_id: str, actor: Actor, db: DbSession) -> UniversityOut:
    return service.set_photo(db, actor, person_id, None)
