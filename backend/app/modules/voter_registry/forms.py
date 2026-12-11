from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.audit.service import AuditActor
from app.modules.elections.models import Election, ElectionStatus, VotingMode
from app.modules.elections.service import audit_election, db_now
from app.modules.voter_registry.fields import (
    CHOICE_TYPES,
    RESERVED_KEYS,
    SENSITIVE_BY_DEFAULT,
    default_fields,
)
from app.modules.voter_registry.models import FieldType, FormStatus, VoterForm, VoterFormField
from app.modules.voter_registry.schemas import FieldOut, FormOut, FormUpdate

# Registration is possible before voting starts (D3: the registry freezes at OPEN).
REGISTRATION_STATUSES = (ElectionStatus.DRAFT, ElectionStatus.SCHEDULED)


def create_default_form(db: Session, election: Election) -> VoterForm:
    # Open from the start: students can register as soon as the election
    # exists, until the ELCOM closes registration or voting starts.
    form = VoterForm(
        election_id=election.id,
        title=f"{election.title} — voter registration",
        status=FormStatus.OPEN,
    )
    db.add(form)
    db.flush()
    for order, spec in enumerate(default_fields()):
        db.add(VoterFormField(form_id=form.id, display_order=order, **spec))
    db.flush()
    return form


def get_form(db: Session, election: Election, *, for_update: bool = False) -> VoterForm:
    stmt = select(VoterForm).where(VoterForm.election_id == election.id)
    if for_update:
        stmt = stmt.with_for_update()
    form = db.scalar(stmt)
    if form is None:  # pragma: no cover - every election gets a form at creation
        form = create_default_form(db, election)
    return form


def form_fields(db: Session, form: VoterForm) -> list[VoterFormField]:
    return list(
        db.scalars(
            select(VoterFormField)
            .where(VoterFormField.form_id == form.id)
            .order_by(VoterFormField.display_order)
        )
    )


def is_accepting(form: VoterForm, election: Election, now: datetime) -> bool:
    return (
        election.voting_mode == VotingMode.REGISTRY
        and election.status in REGISTRATION_STATUSES
        and form.status == FormStatus.OPEN
        and (form.opens_at is None or form.opens_at <= now)
        and (form.closes_at is None or now < form.closes_at)
        and (election.opens_at is None or now < election.opens_at)
    )


def field_out(field: VoterFormField) -> FieldOut:
    return FieldOut.model_validate(field, from_attributes=True)


def form_out(db: Session, election: Election, form: VoterForm) -> FormOut:
    return FormOut(
        id=form.id,
        election_id=election.id,
        title=form.title,
        description=form.description,
        status=form.status,
        opens_at=form.opens_at,
        closes_at=form.closes_at,
        auto_approve=form.auto_approve,
        public_register=form.public_register,
        locked=form.schema_locked_at is not None,
        accepting=is_accepting(form, election, db_now(db)),
        registration_path=f"/e/{election.slug}/register",
        fields=[field_out(f) for f in form_fields(db, form)],
    )


def _require_editable(election: Election) -> None:
    editable = election.status == ElectionStatus.DRAFT or (
        election.status == ElectionStatus.SCHEDULED and election.voting_mode == VotingMode.REGISTRY
    )
    if not editable:
        raise AppError(
            409,
            "FORM_LOCKED",
            "The voter form can only change before voting starts"
            " (and, for open voting, only while the election is a draft).",
        )


def update_form(
    db: Session, actor: AuditActor, election: Election, form: VoterForm, data: FormUpdate
) -> VoterForm:
    _require_editable(election)
    if election.opens_at and data.closes_at and data.closes_at > election.opens_at:
        raise AppError(422, "INVALID_WINDOW", "Registration must close before voting opens (D3).")

    existing = {f.field_key: f for f in form_fields(db, form)}
    incoming = {f.field_key: f for f in data.fields}
    problems: list[str] = []

    if not set(incoming) >= RESERVED_KEYS:
        problems.append("The matric number and full name fields cannot be removed.")
    for f in data.fields:
        if f.field_key in RESERVED_KEYS:
            continue
        if f.field_type in CHOICE_TYPES and not f.options:
            problems.append(f"“{f.label}” needs at least one option.")
        option_values = [o.value for o in f.options]
        if len(option_values) != len(set(option_values)):
            problems.append(f"“{f.label}” has duplicate option values.")
        v = f.validation
        if v.min_length is not None and v.max_length is not None and v.min_length > v.max_length:
            problems.append(f"“{f.label}”: minimum length is above the maximum.")
        if v.min is not None and v.max is not None and v.min > v.max:
            problems.append(f"“{f.label}”: minimum is above the maximum.")

    if form.schema_locked_at is not None:
        # People have registered: every stored answer must stay valid.
        for key, old in existing.items():
            new = incoming.get(key)
            if new is None:
                problems.append(f"“{old.label}” already has answers and cannot be removed.")
                continue
            if key in RESERVED_KEYS:
                continue
            if new.field_type != old.field_type:
                problems.append(f"“{old.label}” already has answers; its type cannot change.")
            if new.required and not old.required:
                problems.append(f"“{old.label}” cannot become required after people registered.")
            missing = {o["value"] for o in old.options} - {o.value for o in new.options}
            if missing:
                problems.append(f"“{old.label}”: existing options cannot be removed.")
        for key, new in incoming.items():
            if key not in existing and new.required:
                problems.append(
                    f"New field “{new.label}” must be optional (people already registered)."
                )

    if problems:
        raise AppError(422, "INVALID_FORM", "The form cannot be saved.", {"problems": problems})

    db.execute(delete(VoterFormField).where(VoterFormField.form_id == form.id))
    system = {spec["field_key"]: spec for spec in default_fields()}
    for order, f in enumerate(
        sorted(data.fields, key=lambda f: (f.field_key not in RESERVED_KEYS,))
    ):
        if f.field_key in RESERVED_KEYS:
            spec = system[f.field_key]
            db.add(
                VoterFormField(
                    form_id=form.id,
                    field_key=f.field_key,
                    system_role=spec["system_role"],
                    field_type=FieldType.TEXT,
                    label=f.label,
                    placeholder=f.placeholder,
                    help_text=f.help_text,
                    required=True,
                    display_order=order,
                )
            )
            continue
        db.add(
            VoterFormField(
                form_id=form.id,
                field_key=f.field_key,
                field_type=f.field_type,
                label=f.label,
                placeholder=f.placeholder,
                help_text=f.help_text,
                required=f.required,
                options=[o.model_dump() for o in f.options] if f.field_type in CHOICE_TYPES else [],
                validation=f.validation.model_dump(exclude_none=True),
                is_sensitive=(
                    f.is_sensitive
                    if f.is_sensitive is not None
                    else f.field_type in SENSITIVE_BY_DEFAULT
                ),
                display_order=order,
            )
        )
    form.title = data.title
    form.description = data.description or None
    form.auto_approve = data.auto_approve
    form.public_register = data.public_register
    form.opens_at = data.opens_at
    form.closes_at = data.closes_at
    db.flush()
    audit_election(
        db,
        actor,
        "voter_form.updated",
        election,
        {
            "fields": [f.field_key for f in data.fields],
            "auto_approve": data.auto_approve,
            "public_register": data.public_register,
            "opens_at": data.opens_at,
            "closes_at": data.closes_at,
        },
    )
    db.commit()
    return form


def set_form_status(
    db: Session, actor: AuditActor, election: Election, form: VoterForm, *, open_: bool
) -> VoterForm:
    if open_:
        if election.voting_mode != VotingMode.REGISTRY:
            raise AppError(
                409, "NOT_REGISTRY_MODE", "Registration is only used in Registry voting mode."
            )
        now = db_now(db)
        if election.status not in REGISTRATION_STATUSES or (
            election.opens_at is not None and election.opens_at <= now
        ):
            raise AppError(
                409, "REGISTRY_FROZEN", "Registration cannot reopen once voting has started (D3)."
            )
        form.status = FormStatus.OPEN
    else:
        form.status = FormStatus.CLOSED
    audit_election(db, actor, "voter_form.opened" if open_ else "voter_form.closed", election)
    db.commit()
    return form


def close_for_voting(db: Session, election: Election) -> bool:
    """Called by the lifecycle when voting opens: the registry freezes (D3)."""
    form = get_form(db, election, for_update=True)
    if form.status == FormStatus.OPEN:
        form.status = FormStatus.CLOSED
        return True
    return False
