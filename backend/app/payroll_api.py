import hashlib

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from .config import BROKER, MAX_FILE_BYTES
from .demo_data import COLUMNS, csv_bytes
from .models import Import, MappingProfile, Organization, Run
from .payroll import FIELDS, REQUIRED, clean_filename, normalize, preview, read_workbook
from .runs import create_run, records_for, run_data, run_job
from .security import ADMIN, DB, PROCESS, Actor, audit, limit, owned, permit

router = APIRouter(prefix="/payroll", tags=["Payroll"])


class Mapping(BaseModel):
    sheet: str = Field(max_length=100)
    period: str = Field(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")
    mapping: dict[str, str]


class Start(Mapping):
    name: str = Field(default="", max_length=170)
    sensitivity: float = Field(default=1.0, ge=0.55, le=1.55)


class Profile(BaseModel):
    name: str = Field(min_length=2, max_length=96)
    mapping: dict[str, str]


def queue(background, db, run):
    if BROKER:
        from .worker import analyze

        try:
            analyze.apply_async(args=[run.id], retry=False)
        except Exception:
            run.status = "failed"
            run.issue = "The job queue is unavailable. Retry when Redis and the worker are ready."
            db.commit()
    else:
        background.add_task(run_job, run.id)


def sheet_from(source, name):
    sheet = source.sheets.get(name)
    if sheet is None:
        raise HTTPException(422, "Choose a valid worksheet")
    return sheet


def import_data(source, aliases, name=None):
    name = name or next(iter(source.sheets))
    return {
        "id": source.id,
        "filename": source.filename,
        "sheet": name,
        "sheets": list(source.sheets),
        "fields": list(FIELDS),
        "required": list(REQUIRED),
        **preview(sheet_from(source, name), aliases),
    }


@router.get("/template")
def template(_user: Actor):
    return Response(
        csv_bytes([], COLUMNS),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="payguard-template.csv"'},
    )


@router.post("/imports", status_code=201)
def upload(request: Request, user: Actor, db: DB, file: UploadFile = File(...)):
    permit(user, PROCESS)
    limit(f"upload:{user.id}", 20, 60)
    raw = file.file.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise HTTPException(413, "Payroll file exceeds the configured upload limit")
    name = clean_filename(file.filename or "")
    sheets = read_workbook(name, raw)
    source = Import(
        filename=name,
        content_hash=hashlib.sha256(raw).hexdigest(),
        sheets=sheets,
        original=raw,
        org_id=user.org_id,
        uploaded_by=user.id,
    )
    db.add(source)
    db.flush()
    audit(db, user, request, "payroll.imported", "import", source.id, sheets=len(sheets))
    db.commit()
    return import_data(source, db.get(Organization, user.org_id).settings.get("aliases"))


@router.get("/imports/{import_id}")
def source_preview(import_id: str, user: Actor, db: DB, sheet: str | None = None):
    permit(user, PROCESS)
    return import_data(
        owned(db, Import, user, import_id), db.get(Organization, user.org_id).settings.get("aliases"), sheet
    )


@router.post("/imports/{import_id}/validate")
def validate_import(import_id: str, body: Mapping, user: Actor, db: DB):
    permit(user, PROCESS)
    source = owned(db, Import, user, import_id)
    rows = normalize(sheet_from(source, body.sheet), body.mapping, body.period)
    issues = [{"row": row["source_row"], **error} for row in rows for error in row["errors"]]
    invalid = sum(bool(row["errors"]) for row in rows)
    return {"total": len(rows), "valid": len(rows) - invalid, "invalid": invalid, "issues": issues}


class ArchiveDeletion(BaseModel):
    reason: str = Field(min_length=6, max_length=500)
    confirm: bool


@router.post("/imports/{import_id}/delete-unused")
def delete_unused_import(import_id: str, body: ArchiveDeletion, request: Request, user: Actor, db: DB):
    permit(user, ADMIN)
    source = owned(db, Import, user, import_id, lock=True)
    if not body.confirm:
        raise HTTPException(422, "Confirm permanent deletion")
    if db.scalar(select(Run.id).where(Run.org_id == user.org_id, Run.import_id == source.id).limit(1)):
        raise HTTPException(409, "An analysis run references this payroll source")
    audit(db, user, request, "payroll.unused_import_deleted", "import", source.id, reason_recorded=True)
    db.delete(source)
    db.commit()
    return {"ok": True}


@router.post("/imports/{import_id}/runs", status_code=202)
def start_run(import_id: str, body: Start, request: Request, background: BackgroundTasks, user: Actor, db: DB):
    permit(user, PROCESS)
    limit(f"run:{user.id}", 12, 60)
    source = owned(db, Import, user, import_id, lock=True)
    records = normalize(sheet_from(source, body.sheet), body.mapping, body.period)
    run = create_run(
        db,
        user,
        body.period,
        body.name.strip() or f"Payroll · {body.period}",
        records,
        source.id,
        options={"sensitivity": body.sensitivity},
    )
    audit(db, user, request, "payroll.analysis_queued", "run", run.id, records=len(records))
    db.commit()
    queue(background, db, run)
    return run_data(run)


@router.get("/runs")
def runs(user: Actor, db: DB, count: int = Query(80, ge=1, le=300)):
    return [
        run_data(run)
        for run in db.scalars(
            select(Run)
            .where(Run.org_id == user.org_id)
            .order_by(Run.period.desc(), Run.created_at.desc(), Run.id.desc())
            .limit(count)
        )
    ]


@router.get("/runs/{run_id}")
def run_detail(run_id: str, user: Actor, db: DB):
    return run_data(owned(db, Run, user, run_id))


@router.post("/runs/{run_id}/rerun", status_code=202)
def rerun(run_id: str, request: Request, background: BackgroundTasks, user: Actor, db: DB):
    permit(user, PROCESS)
    limit(f"run:{user.id}", 12, 60)
    original = owned(db, Run, user, run_id)
    run = create_run(
        db,
        user,
        original.period,
        f"Rerun · {original.period}",
        records_for(db, original.id),
        original.import_id,
        original.id,
        {**original.options, "silent": False},
    )
    audit(db, user, request, "payroll.rerun_queued", "run", run.id, source_run=original.id)
    db.commit()
    queue(background, db, run)
    return run_data(run)


@router.get("/mapping-profiles")
def profiles(user: Actor, db: DB):
    permit(user, PROCESS)
    return [
        {"name": p.name, "mapping": p.mapping}
        for p in db.scalars(
            select(MappingProfile).where(MappingProfile.org_id == user.org_id).order_by(MappingProfile.name)
        )
    ]


@router.post("/mapping-profiles")
def save_profile(body: Profile, user: Actor, db: DB):
    permit(user, PROCESS)
    if set(body.mapping) - set(FIELDS) or len(set(body.mapping.values())) != len(body.mapping):
        raise HTTPException(422, "Invalid payroll mapping")
    previous = db.scalar(
        select(MappingProfile).where(MappingProfile.org_id == user.org_id, MappingProfile.name == body.name)
    )
    if previous:
        previous.mapping = body.mapping
    else:
        db.add(MappingProfile(org_id=user.org_id, name=body.name, mapping=body.mapping))
    db.commit()
    return {"ok": True}
