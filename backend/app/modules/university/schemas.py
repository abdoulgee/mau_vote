from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.core.schemas import ResponseModel, StrictModel

PersonGroup = Literal["vice_chancellor", "principal_officer", "governance"]

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
FacultyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
_EMAIL = r"^$|^[^@\s]+@[^@\s]+\.[^@\s]+$"
_URL = r"^$|^https://\S+$"
LongText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]


class PersonOut(ResponseModel):
    id: str
    name: str
    role: str
    group: PersonGroup
    photo_url: str | None


class CoreValueOut(ResponseModel):
    name: str
    text: str


class UniversityOut(ResponseModel):
    """What the home page shows about the university. Editable by the System Admin."""

    name: str
    former_name: str
    established: int
    motto: str
    location: str
    address: str
    email: str
    website: str
    vision: str
    mission: str
    about: str
    core_values: list[CoreValueOut]
    faculties: list[str]
    people: list[PersonOut]


class PersonIn(StrictModel):
    # Existing people keep their id (and so their photo); new ones have none.
    id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,40}$")] | None = None
    name: ShortText
    role: ShortText
    group: PersonGroup


class CoreValueIn(StrictModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    text: LongText


class UniversityUpdate(StrictModel):
    """The whole profile, replaced in one save."""

    name: ShortText
    former_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]
    established: Annotated[int, Field(ge=1800, le=2100)]
    motto: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]
    location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
    address: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160, pattern=_EMAIL)]
    website: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200, pattern=_URL)]
    vision: Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)]
    mission: Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)]
    about: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]
    core_values: Annotated[list[CoreValueIn], Field(max_length=8)]
    faculties: Annotated[list[FacultyName], Field(max_length=40)]
    people: Annotated[list[PersonIn], Field(max_length=30)]
