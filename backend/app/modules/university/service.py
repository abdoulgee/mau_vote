"""The university profile shown on the public home page.

Stored as one JSON row in system_settings, so the System Admin can update the
Vice-Chancellor, principal officers and the other facts when they change,
without a deploy. Until the first save the built-in DEFAULT_PROFILE is shown
(taken from https://mau.edu.ng on 16 December 2026). Its portraits ship with
the frontend under /university/; uploaded portraits go through the same
re-encoding pipeline as candidate photos and are served from /media.
"""

import copy
import secrets
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import media
from app.core.errors import AppError
from app.modules.audit import service as audit
from app.modules.audit.service import AuditActor
from app.modules.settings.models import SystemSetting
from app.modules.university.schemas import UniversityOut, UniversityUpdate

KEY = "university_profile"
_LOCK_ID = 0x4D56_554E  # serialises concurrent edits by two admins
_PHOTO_FOLDER = "university"

DEFAULT_PROFILE: dict[str, Any] = {
    "name": "Modibbo Adama University, Yola",
    "former_name": "Federal University of Technology, Yola",
    "established": 1981,
    "motto": "Knowledge and Humanism",
    "location": "Sangere, Girei Local Government Area, Adamawa State, about 10 km from Jimeta",
    "address": "PMB 2076 Yola, Adamawa State",
    "email": "info@mau.edu.ng",
    "website": "https://mau.edu.ng",
    "vision": "To be a centre of academic excellence, innovation and community development",
    "mission": "To lead in knowledge through teaching and enterprise that support lasting growth"
    " and development",
    "about": (
        "The university opened in 1981 as the Federal University of Technology, Yola, one of"
        " seven federal universities of technology the Federal Government created to train"
        " skilled, technology-minded graduates. It now carries the name Modibbo Adama"
        " University.\n\n"
        "The campus is at Sangere, Girei Local Government Area, Adamawa State, about 10 km"
        " from Jimeta. It teaches and researches pure and applied sciences, agriculture,"
        " engineering, education, management and information technology, at undergraduate,"
        " postgraduate, diploma and distance-learning level."
    ),
    "core_values": [
        {
            "name": "Integrity",
            "text": "The highest ethical standards in teaching, research and service.",
        },
        {"name": "Innovation", "text": "Room for new ideas, individual ingenuity and creativity."},
        {
            "name": "Excellence",
            "text": "Outstanding work in research, teaching and service, and merit-based"
            " recruitment.",
        },
        {
            "name": "Collaboration",
            "text": "Shared goals with other institutions and communities, and teamwork.",
        },
    ],
    "faculties": [
        "Agriculture",
        "Education",
        "Engineering",
        "Environmental Sciences",
        "Life Sciences",
        "Physical Sciences",
        "Social and Management Sciences",
        "College of Medical Sciences",
        "School of General Studies",
    ],
    "people": [
        {
            "id": "vc",
            "name": "Prof. Ibrahim Umar",
            "role": "Vice-Chancellor",
            "group": "vice_chancellor",
            "photo_url": "/university/vc.jpg",
        },
        {
            "id": "dvc-admin",
            "name": "Prof. Aliyu Bawuro Mustapha",
            "role": "Deputy Vice-Chancellor, Administration",
            "group": "principal_officer",
            "photo_url": "/university/dvc-admin.jpg",
        },
        {
            "id": "dvc-academics",
            "name": "Prof. Iliyasu Audu",
            "role": "Deputy Vice-Chancellor, Academics",
            "group": "principal_officer",
            "photo_url": "/university/dvc-academics.jpg",
        },
        {
            "id": "registrar",
            "name": "Mustafa Usman Migawa",
            "role": "Registrar",
            "group": "principal_officer",
            "photo_url": "/university/registrar.jpg",
        },
        {
            "id": "bursar",
            "name": "Haniel Ndambarnji Ayuka",
            "role": "Bursar",
            "group": "principal_officer",
            "photo_url": "/university/bursar.jpg",
        },
        {
            "id": "librarian",
            "name": "Prof. Zainab Mohammed Abdullahi",
            "role": "University Librarian",
            "group": "principal_officer",
            "photo_url": "/university/librarian.jpg",
        },
        {
            "id": "chancellor",
            "name": "HRM Okuku (Dr.) Uwa Umoh Adiaka III",
            "role": "Chancellor",
            "group": "governance",
            "photo_url": None,
        },
        {
            "id": "pro-chancellor",
            "name": "Alhaji Mahmud Aliyu Shinkafi",
            "role": "Pro-Chancellor and Chairman of Council",
            "group": "governance",
            "photo_url": None,
        },
    ],
}


def _stored(db: Session) -> dict[str, Any]:
    value = db.scalar(select(SystemSetting.value).where(SystemSetting.key == KEY))
    return value if isinstance(value, dict) else copy.deepcopy(DEFAULT_PROFILE)


def read(db: Session) -> UniversityOut:
    return UniversityOut.model_validate(_stored(db))


def _media_path(photo_url: str | None) -> str | None:
    """The media-relative path of an uploaded photo; None for built-in ones."""
    prefix = f"{media.MEDIA_URL_PREFIX}/"
    if photo_url and photo_url.startswith(prefix):
        return photo_url[len(prefix) :]
    return None


def _save(db: Session, actor: AuditActor, profile: dict[str, Any]) -> None:
    row = db.get(SystemSetting, KEY)
    if row is None:
        db.add(SystemSetting(key=KEY, value=profile, updated_by=actor.user_id))
    else:
        row.value = profile
        row.updated_by = actor.user_id
    db.flush()


def update(db: Session, actor: AuditActor, data: UniversityUpdate) -> UniversityOut:
    db.execute(select(func.pg_advisory_xact_lock(_LOCK_ID)))
    before = _stored(db)
    photos = {p["id"]: p.get("photo_url") for p in before["people"]}

    if sum(1 for p in data.people if p.group == "vice_chancellor") > 1:
        raise AppError(
            422, "TOO_MANY_VICE_CHANCELLORS", "Only one person can be the Vice-Chancellor."
        )

    people = []
    seen: set[str] = set()
    for person in data.people:
        known = person.id is not None and person.id in photos and person.id not in seen
        person_id = person.id if known and person.id else secrets.token_hex(6)
        seen.add(person_id)
        people.append(
            {
                "id": person_id,
                "name": person.name,
                "role": person.role,
                "group": person.group,
                "photo_url": photos.get(person_id),
            }
        )

    profile = data.model_dump(exclude={"people"}) | {"people": people}
    _save(db, actor, profile)

    removed = [p for p in before["people"] if p["id"] not in seen]
    audit.record(
        db,
        actor,
        "university.updated",
        target_type="university",
        meta={
            "people": [f"{p['role']}: {p['name']}" for p in people],
            "removed": [f"{p['role']}: {p['name']}" for p in removed],
        },
    )
    db.commit()
    for person in removed:
        media.delete_media(_media_path(person.get("photo_url")))
    return read(db)


def set_photo(db: Session, actor: AuditActor, person_id: str, data: bytes | None) -> UniversityOut:
    """Replace (data) or remove (None) one person's portrait."""
    db.execute(select(func.pg_advisory_xact_lock(_LOCK_ID)))
    profile = _stored(db)
    person = next((p for p in profile["people"] if p["id"] == person_id), None)
    if person is None:
        raise AppError(
            404, "PERSON_NOT_FOUND", "This person is no longer on the list. Reload the page."
        )

    old = person.get("photo_url")
    new_path = media.save_photo(data, _PHOTO_FOLDER) if data is not None else None
    try:
        person["photo_url"] = media.media_url(new_path)
        _save(db, actor, profile)
        audit.record(
            db,
            actor,
            "university.photo_updated" if new_path else "university.photo_removed",
            target_type="university",
            meta={"person": f"{person['role']}: {person['name']}"},
        )
        db.commit()
    except Exception:
        media.delete_media(new_path)
        raise
    media.delete_media(_media_path(old))
    return read(db)
