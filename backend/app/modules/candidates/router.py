import uuid

from fastapi import APIRouter, Depends, File, Response, UploadFile, status

from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.auth.deps import Actor, DbSession, ElcomPrincipal, require_elcom
from app.modules.candidates import service
from app.modules.candidates.schemas import CandidateCreate, CandidateUpdate
from app.modules.elections import views
from app.modules.elections.schemas import CandidateOut
from app.modules.elections.service import get_owned_election

router = APIRouter(
    prefix="/elcom/elections/{election_id}/candidates",
    tags=["elcom: candidates"],
    dependencies=[Depends(require_elcom)],
)


@router.get("", response_model=list[CandidateOut])
def list_candidates(
    election_id: uuid.UUID, principal: ElcomPrincipal, db: DbSession
) -> list[CandidateOut]:
    election = get_owned_election(db, principal, election_id)
    return [views.candidate_out(c) for _, cs in views.load_ballot(db, election.id) for c in cs]


@router.post("", response_model=CandidateOut, status_code=status.HTTP_201_CREATED)
def create_candidate(
    election_id: uuid.UUID,
    body: CandidateCreate,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> CandidateOut:
    election = get_owned_election(db, principal, election_id, for_update=True)
    return views.candidate_out(service.create_candidate(db, actor, election, body))


@router.patch("/{candidate_id}", response_model=CandidateOut)
def update_candidate(
    election_id: uuid.UUID,
    candidate_id: uuid.UUID,
    body: CandidateUpdate,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> CandidateOut:
    election = get_owned_election(db, principal, election_id, for_update=True)
    return views.candidate_out(service.update_candidate(db, actor, election, candidate_id, body))


@router.delete("/{candidate_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_candidate(
    election_id: uuid.UUID,
    candidate_id: uuid.UUID,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> Response:
    election = get_owned_election(db, principal, election_id, for_update=True)
    service.delete_candidate(db, actor, election, candidate_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{candidate_id}/photo", response_model=CandidateOut)
def upload_photo(
    election_id: uuid.UUID,
    candidate_id: uuid.UUID,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
    photo: UploadFile = File(...),
) -> CandidateOut:
    limit = get_settings().max_photo_bytes
    # Sync handler (runs in the threadpool): read at most limit + 1 bytes.
    data = photo.file.read(limit + 1)
    if len(data) > limit:
        raise AppError(413, "PHOTO_TOO_LARGE", "Photos must be 2 MB or smaller.")
    election = get_owned_election(db, principal, election_id, for_update=True)
    return views.candidate_out(service.set_photo(db, actor, election, candidate_id, data))


@router.delete("/{candidate_id}/photo", response_model=CandidateOut)
def remove_photo(
    election_id: uuid.UUID,
    candidate_id: uuid.UUID,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> CandidateOut:
    election = get_owned_election(db, principal, election_id, for_update=True)
    return views.candidate_out(service.set_photo(db, actor, election, candidate_id, None))
