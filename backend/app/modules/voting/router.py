import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response
from sqlalchemy import select

from app.core.config import get_settings
from app.core.errors import not_found
from app.core.turnstile import require_human
from app.modules.auth.deps import (
    AdminPrincipal,
    DbSession,
    ElcomPrincipal,
    client_ip,
    require_admin,
    require_elcom,
)
from app.modules.ballots.service import Selection
from app.modules.elections.models import Election
from app.modules.elections.service import get_owned_election
from app.modules.voting import service
from app.modules.voting.schemas import (
    BallotOut,
    CastOut,
    CastRequest,
    CheckInRequest,
    TurnoutOut,
    VotingInfoOut,
)

VOTER_COOKIE = "mv_voter"
Slug = Annotated[str, Path(max_length=40)]

public_router = APIRouter(prefix="/public/elections/{slug}", tags=["public: voting"])


def _election(db: DbSession, slug: str) -> Election:
    election = db.scalar(select(Election).where(Election.slug == slug))
    if election is None:
        raise not_found("Election")
    return election


def _cookie_path(slug: str) -> str:
    # The voter cookie is only ever sent to this election's voting endpoints.
    return f"/api/v1/public/elections/{slug}"


@public_router.get("/voting", response_model=VotingInfoOut)
def voting_info(slug: Slug, db: DbSession) -> VotingInfoOut:
    election = _election(db, slug)
    if election.voting_mode is None:
        raise not_found("Election")
    return service.voting_info(db, election)


@public_router.post("/check-in", response_model=BallotOut)
def check_in(
    slug: Slug, body: CheckInRequest, request: Request, response: Response, db: DbSession
) -> BallotOut:
    election = _election(db, slug)
    require_human(body.turnstile_token, client_ip(request))
    token, ballot = service.check_in(
        db,
        election,
        matric=body.matric,
        voting_code=body.voting_code,
        answers=body.answers,
        ip=client_ip(request),
    )
    response.set_cookie(
        VOTER_COOKIE,
        token,
        max_age=service.SESSION_TTL_SECONDS,
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="strict",
        path=_cookie_path(slug),
    )
    response.headers["Cache-Control"] = "no-store"
    return ballot


@public_router.get("/ballot", response_model=BallotOut)
def current_ballot(slug: Slug, request: Request, db: DbSession) -> BallotOut:
    election = _election(db, slug)
    return service.current_ballot(db, election, request.cookies.get(VOTER_COOKIE))


@public_router.post("/ballots", response_model=CastOut, status_code=201)
def cast_ballot(
    slug: Slug, body: CastRequest, request: Request, response: Response, db: DbSession
) -> CastOut:
    election = _election(db, slug)
    service.cast(
        db,
        election,
        request.cookies.get(VOTER_COOKIE),
        [
            Selection(
                position_id=s.position_id,
                candidate_ids=list(s.candidate_ids),
                abstain=s.abstain,
                decision=s.decision,
            )
            for s in body.selections
        ],
    )
    response.delete_cookie(VOTER_COOKIE, path=_cookie_path(slug))
    return CastOut()


elcom_router = APIRouter(
    prefix="/elcom/elections/{election_id}",
    tags=["elcom: voting"],
    dependencies=[Depends(require_elcom)],
)


@elcom_router.get("/turnout", response_model=TurnoutOut)
def elcom_turnout(election_id: uuid.UUID, principal: ElcomPrincipal, db: DbSession) -> TurnoutOut:
    return service.turnout(db, get_owned_election(db, principal, election_id))


admin_router = APIRouter(
    prefix="/admin/elections/{election_id}",
    tags=["admin: voting"],
    dependencies=[Depends(require_admin)],
)


@admin_router.get("/turnout", response_model=TurnoutOut)
def admin_turnout(election_id: uuid.UUID, principal: AdminPrincipal, db: DbSession) -> TurnoutOut:
    return service.turnout(db, get_owned_election(db, principal, election_id))
