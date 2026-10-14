import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy import select

from app.core.errors import not_found
from app.core.schemas import Page
from app.core.turnstile import require_human
from app.modules.auth.deps import (
    Actor,
    AdminPrincipal,
    DbSession,
    ElcomPrincipal,
    Principal,
    client_ip,
    require_admin,
    require_elcom,
)
from app.modules.departments.models import Department
from app.modules.elections.models import Election
from app.modules.elections.service import db_now, get_owned_election
from app.modules.voter_registry import forms, service
from app.modules.voter_registry.models import FormStatus, SubmissionStatus
from app.modules.voter_registry.schemas import (
    BulkReviewOut,
    BulkReviewRequest,
    FormOut,
    FormUpdate,
    PublicFormOut,
    PublicRegisterOut,
    ReasonRequest,
    RegistrationOut,
    RegistrationRequest,
    RegistrySummary,
    ReissueOut,
    RevealOut,
    StatusLookupOut,
    StatusLookupRequest,
    VoterOut,
)

PageNumber = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=200)]


def _csv_response(election: Election, body: str) -> Response:
    filename = f"{election.slug}-voters.csv"
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _list(
    db: DbSession,
    election: Election,
    status: SubmissionStatus | None,
    voted: bool | None,
    q: str | None,
    level: str | None,
    disputed: bool | None,
    page: int,
    page_size: int,
) -> Page[VoterOut]:
    return service.list_voters(
        db,
        election,
        status=status,
        voted=voted,
        q=q,
        level=level,
        disputed=disputed,
        page=page,
        page_size=page_size,
    )


# ---------------------------------------------------------------------------
# Department ELCOM
# ---------------------------------------------------------------------------

elcom_router = APIRouter(
    prefix="/elcom/elections/{election_id}",
    tags=["elcom: voter registry"],
    dependencies=[Depends(require_elcom)],
)


@elcom_router.get("/voter-form", response_model=FormOut)
def get_form(election_id: uuid.UUID, principal: ElcomPrincipal, db: DbSession) -> FormOut:
    election = get_owned_election(db, principal, election_id)
    return forms.form_out(db, election, forms.get_form(db, election))


@elcom_router.put("/voter-form", response_model=FormOut)
def update_form(
    election_id: uuid.UUID,
    body: FormUpdate,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> FormOut:
    election = get_owned_election(db, principal, election_id, for_update=True)
    form = forms.update_form(
        db, actor, election, forms.get_form(db, election, for_update=True), body
    )
    return forms.form_out(db, election, form)


@elcom_router.post("/voter-form/open", response_model=FormOut)
def open_form(
    election_id: uuid.UUID, principal: ElcomPrincipal, actor: Actor, db: DbSession
) -> FormOut:
    election = get_owned_election(db, principal, election_id, for_update=True)
    form = forms.set_form_status(db, actor, election, forms.get_form(db, election), open_=True)
    return forms.form_out(db, election, form)


@elcom_router.post("/voter-form/close", response_model=FormOut)
def close_form(
    election_id: uuid.UUID, principal: ElcomPrincipal, actor: Actor, db: DbSession
) -> FormOut:
    election = get_owned_election(db, principal, election_id, for_update=True)
    form = forms.set_form_status(db, actor, election, forms.get_form(db, election), open_=False)
    return forms.form_out(db, election, form)


@elcom_router.get("/voters", response_model=Page[VoterOut])
def list_voters(
    election_id: uuid.UUID,
    principal: ElcomPrincipal,
    db: DbSession,
    status: SubmissionStatus | None = None,
    voted: bool | None = None,
    disputed: bool | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    level: Annotated[str | None, Query(max_length=20)] = None,
    page: PageNumber = 1,
    page_size: PageSize = 50,
) -> Page[VoterOut]:
    election = get_owned_election(db, principal, election_id)
    return _list(db, election, status, voted, q, level, disputed, page, page_size)


@elcom_router.get("/voters/summary", response_model=RegistrySummary)
def voters_summary(
    election_id: uuid.UUID, principal: ElcomPrincipal, db: DbSession
) -> RegistrySummary:
    return service.summary(db, get_owned_election(db, principal, election_id))


@elcom_router.get("/voters/export")
def export_voters(
    election_id: uuid.UUID,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
    include_sensitive: bool = False,
) -> Response:
    election = get_owned_election(db, principal, election_id)
    return _csv_response(
        election, service.export_csv(db, actor, election, include_sensitive=include_sensitive)
    )


@elcom_router.post("/voters/bulk", response_model=BulkReviewOut)
def bulk_review(
    election_id: uuid.UUID,
    body: BulkReviewRequest,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> BulkReviewOut:
    election = get_owned_election(db, principal, election_id)
    return service.bulk_review(db, actor, election, body.action, body.ids, body.reason)


@elcom_router.post("/voters/{voter_id}/approve", response_model=VoterOut)
def approve_voter(
    election_id: uuid.UUID,
    voter_id: uuid.UUID,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> VoterOut:
    election = get_owned_election(db, principal, election_id)
    service.approve(db, actor, election, voter_id)
    return service.voter_detail(db, election, voter_id)


@elcom_router.post("/voters/{voter_id}/reject", response_model=VoterOut)
def reject_voter(
    election_id: uuid.UUID,
    voter_id: uuid.UUID,
    body: ReasonRequest,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> VoterOut:
    election = get_owned_election(db, principal, election_id)
    service.reject(db, actor, election, voter_id, body.reason)
    return service.voter_detail(db, election, voter_id)


@elcom_router.post("/voters/{voter_id}/dispute", response_model=VoterOut)
def dispute_voter(
    election_id: uuid.UUID,
    voter_id: uuid.UUID,
    body: ReasonRequest,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> VoterOut:
    election = get_owned_election(db, principal, election_id)
    service.dispute(db, actor, election, voter_id, body.reason)
    return service.voter_detail(db, election, voter_id)


@elcom_router.post("/voters/{voter_id}/reissue-code", response_model=ReissueOut)
def reissue_code(
    election_id: uuid.UUID,
    voter_id: uuid.UUID,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
    response: Response,
) -> ReissueOut:
    response.headers["Cache-Control"] = "no-store"
    election = get_owned_election(db, principal, election_id)
    return ReissueOut(voting_code=service.reissue_code(db, actor, election, voter_id))


@elcom_router.post("/voters/{voter_id}/reveal", response_model=RevealOut)
def reveal_voter(
    election_id: uuid.UUID,
    voter_id: uuid.UUID,
    principal: ElcomPrincipal,
    actor: Actor,
    db: DbSession,
) -> RevealOut:
    election = get_owned_election(db, principal, election_id)
    return RevealOut(answers=service.reveal(db, actor, election, voter_id))


# ---------------------------------------------------------------------------
# System Admin — read-only registry, audited reveal/export
# ---------------------------------------------------------------------------

admin_router = APIRouter(
    prefix="/admin/elections/{election_id}",
    tags=["admin: voter registry"],
    dependencies=[Depends(require_admin)],
)


def _admin_election(db: DbSession, principal: Principal, election_id: uuid.UUID) -> Election:
    return get_owned_election(db, principal, election_id)


@admin_router.get("/voter-form", response_model=FormOut)
def admin_get_form(election_id: uuid.UUID, principal: AdminPrincipal, db: DbSession) -> FormOut:
    election = _admin_election(db, principal, election_id)
    return forms.form_out(db, election, forms.get_form(db, election))


@admin_router.get("/voters", response_model=Page[VoterOut])
def admin_list_voters(
    election_id: uuid.UUID,
    principal: AdminPrincipal,
    db: DbSession,
    status: SubmissionStatus | None = None,
    voted: bool | None = None,
    disputed: bool | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    level: Annotated[str | None, Query(max_length=20)] = None,
    page: PageNumber = 1,
    page_size: PageSize = 50,
) -> Page[VoterOut]:
    election = _admin_election(db, principal, election_id)
    return _list(db, election, status, voted, q, level, disputed, page, page_size)


@admin_router.get("/voters/summary", response_model=RegistrySummary)
def admin_voters_summary(
    election_id: uuid.UUID, principal: AdminPrincipal, db: DbSession
) -> RegistrySummary:
    return service.summary(db, _admin_election(db, principal, election_id))


@admin_router.get("/voters/export")
def admin_export_voters(
    election_id: uuid.UUID,
    principal: AdminPrincipal,
    actor: Actor,
    db: DbSession,
    include_sensitive: bool = False,
) -> Response:
    election = _admin_election(db, principal, election_id)
    return _csv_response(
        election, service.export_csv(db, actor, election, include_sensitive=include_sensitive)
    )


@admin_router.post("/voters/{voter_id}/reveal", response_model=RevealOut)
def admin_reveal_voter(
    election_id: uuid.UUID,
    voter_id: uuid.UUID,
    principal: AdminPrincipal,
    actor: Actor,
    db: DbSession,
) -> RevealOut:
    election = _admin_election(db, principal, election_id)
    return RevealOut(answers=service.reveal(db, actor, election, voter_id))


# ---------------------------------------------------------------------------
# Public — students (no accounts)
# ---------------------------------------------------------------------------

public_router = APIRouter(prefix="/public/elections/{slug}", tags=["public"])
Slug = Annotated[str, Path(max_length=40)]


def _election_by_slug(db: DbSession, slug: str) -> Election:
    election = db.scalar(select(Election).where(Election.slug == slug))
    if election is None:
        raise not_found("Election")
    return election


@public_router.get("/registration-form", response_model=PublicFormOut)
def public_form(slug: Slug, db: DbSession) -> PublicFormOut:
    election = _election_by_slug(db, slug)
    form = forms.get_form(db, election)
    accepting = forms.is_accepting(form, election, db_now(db))
    # Drafts are private; the form is visible only while it is (or was) published.
    if election.voting_mode is None or form.status == FormStatus.DRAFT:
        raise not_found("Registration form")
    department = db.get_one(Department, election.department_id)
    return PublicFormOut(
        election_title=election.title,
        department_name=department.name,
        management_name=department.management_name,
        voting_mode=election.voting_mode,
        election_status=election.status,
        title=form.title,
        description=form.description,
        accepting=accepting,
        opens_at=form.opens_at,
        closes_at=form.closes_at,
        fields=[forms.field_out(f) for f in forms.form_fields(db, form)],
    )


@public_router.post("/registrations", response_model=RegistrationOut, status_code=201)
def register(
    slug: Slug, body: RegistrationRequest, request: Request, response: Response, db: DbSession
) -> RegistrationOut:
    response.headers["Cache-Control"] = "no-store"
    election = _election_by_slug(db, slug)
    require_human(body.turnstile_token, client_ip(request))
    submission, code = service.register(db, election, body.answers, ip=client_ip(request))
    return RegistrationOut(
        status=submission.status,
        matric=submission.matric_normalized,
        full_name=submission.full_name,
        voting_code=code,
    )


@public_router.post("/registrations/status", response_model=StatusLookupOut)
def registration_status(
    slug: Slug, body: StatusLookupRequest, request: Request, db: DbSession
) -> StatusLookupOut:
    election = _election_by_slug(db, slug)
    return service.lookup_status(db, election, body.matric, body.voting_code, ip=client_ip(request))


@public_router.get("/register-list", response_model=PublicRegisterOut)
def public_register_list(slug: Slug, db: DbSession) -> PublicRegisterOut:
    election = _election_by_slug(db, slug)
    form = forms.get_form(db, election)
    if not form.public_register or election.status not in forms.REGISTRATION_STATUSES:
        raise not_found("Voter register")
    return PublicRegisterOut(
        election_title=election.title, matrics=service.eligible_matrics(db, election)
    )
