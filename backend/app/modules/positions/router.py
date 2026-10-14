import uuid

from fastapi import APIRouter, Depends, Response, status

from app.modules.auth.deps import Actor, DbSession, ElcomPrincipal, require_elcom
from app.modules.elections import views
from app.modules.elections.schemas import PositionOut
from app.modules.elections.service import get_election, get_owned_election
from app.modules.positions import service
from app.modules.positions.schemas import PositionCreate, PositionUpdate, ReorderRequest

router = APIRouter(
    prefix="/elcom/elections/{election_id}/positions",
    tags=["elcom: positions"],
    dependencies=[Depends(require_elcom)],
)


def _out(db: DbSession, position_id: uuid.UUID, election_id: uuid.UUID) -> PositionOut:
    for position, candidates in views.load_ballot(db, election_id):
        if position.id == position_id:
            return views.position_out(position, candidates)
    raise AssertionError("position vanished")  # pragma: no cover


@router.get("", response_model=list[PositionOut])
def list_positions(
    election_id: uuid.UUID, principal: ElcomPrincipal, db: DbSession
) -> list[PositionOut]:
    election = get_owned_election(db, principal, election_id)
    return [views.position_out(p, cs) for p, cs in views.load_ballot(db, election.id)]


@router.post("", response_model=PositionOut, status_code=status.HTTP_201_CREATED)
def create_position(
    election_id: uuid.UUID,
    body: PositionCreate,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> PositionOut:
    # Writes lock the election row so they serialize with lifecycle transitions.
    election = get_owned_election(db, principal, election_id, for_update=True)
    position = service.create_position(db, actor, election, body)
    return _out(db, position.id, election.id)


@router.patch("/{position_id}", response_model=PositionOut)
def update_position(
    election_id: uuid.UUID,
    position_id: uuid.UUID,
    body: PositionUpdate,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> PositionOut:
    election = get_owned_election(db, principal, election_id, for_update=True)
    service.update_position(db, actor, election, position_id, body)
    return _out(db, position_id, election.id)


@router.delete("/{position_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_position(
    election_id: uuid.UUID,
    position_id: uuid.UUID,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> Response:
    election = get_owned_election(db, principal, election_id, for_update=True)
    service.delete_position(db, actor, election, position_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/reorder", response_model=list[PositionOut])
def reorder_positions(
    election_id: uuid.UUID,
    body: ReorderRequest,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> list[PositionOut]:
    election = get_owned_election(db, principal, election_id, for_update=True)
    service.reorder_positions(db, actor, election, body.ordered_ids)
    return [views.position_out(p, cs) for p, cs in views.load_ballot(db, election.id)]


@router.post("/copy-from/{source_election_id}", response_model=list[PositionOut])
def copy_positions(
    election_id: uuid.UUID,
    source_election_id: uuid.UUID,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> list[PositionOut]:
    election = get_owned_election(db, principal, election_id, for_update=True)
    # The source must also belong to the caller's department.
    source = get_election(db, source_election_id, department_id=principal.own_department_id)
    service.copy_positions(db, actor, election, source)
    return [views.position_out(p, cs) for p, cs in views.load_ballot(db, election.id)]
