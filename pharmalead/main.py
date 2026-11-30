import asyncio
import csv
import hashlib
import io
import os
import secrets
from contextlib import asynccontextmanager, suppress
from datetime import date, datetime, timedelta, timezone

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from pypdf import PdfReader
from sqlalchemy import select
from starlette.middleware.sessions import SessionMiddleware

from .chat import ChatRequest, chat_config, generate_reply
from .intelligence import ACTIONS, CONSENTS, DEFAULT_WEIGHTS, STAGES, Intake, advise, conversion_model, interpret
from .store import Alert, Event, ImportReceipt, Lead, Policy, Rep, Task, now, transaction
from .workflow import (DIRECTORY, ROOT, TERMINAL, assign, candidate_reps, capture_batch, event, followups,
                       initialize, lead_order, qualify, route, serialize, stalled, today)

PROD = os.getenv("APP_ENV") == "production"
SECRET = os.getenv("SESSION_SECRET") or secrets.token_hex(32)
PASSWORDS = {
    "manager": os.getenv("DEMO_MANAGER_PASSWORD") or ("" if PROD else "manager-demo"),
    "rep": os.getenv("DEMO_REP_PASSWORD") or ("" if PROD else "rep-demo"),
}
if PROD and (not os.getenv("SESSION_SECRET") or len(SECRET) < 32 or
             any(len(password) < 12 for password in PASSWORDS.values()) or
             PASSWORDS["manager"] == PASSWORDS["rep"]):
    raise RuntimeError("Set SESSION_SECRET and distinct strong passwords for hosted demo accounts.")


def scan_tasks():
    with transaction(write=True) as db:
        followups(db)


async def reminder_loop():
    while True:
        await asyncio.sleep(60)
        try:
            await asyncio.to_thread(scan_tasks)
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Reminder scan failed")


@asynccontextmanager
async def lifespan(app):
    initialize()
    runner = asyncio.create_task(reminder_loop())
    try:
        yield
    finally:
        runner.cancel()
        with suppress(asyncio.CancelledError):
            await runner


app = FastAPI(title="PharmaLead AI", version="1.0", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=SECRET, https_only=PROD, same_site="strict", max_age=28800)


class Login(BaseModel):
    role: str
    password: str = Field(max_length=200)


class Review(BaseModel):
    decision: str


class StageChange(BaseModel):
    stage: str


class ConsentChange(BaseModel):
    consent: str


class CopilotRequest(BaseModel):
    action: str
    question: str = Field(default="", max_length=300)


class Reassign(BaseModel):
    rep_id: int
    reason: str = Field(min_length=5, max_length=200)


class RepSettings(BaseModel):
    available: bool
    capacity: int = Field(ge=1, le=50)


class TaskInput(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    due: date


def current_role(request: Request):
    role = request.session.get("role")
    if role not in PASSWORDS:
        raise HTTPException(401, "Please sign in to continue.")
    return role


def manager(role=Depends(current_role)):
    if role != "manager":
        raise HTTPException(403, "This action requires the manager role.")
    return role


def accessible(db, lead_id, role):
    lead = db.get(Lead, lead_id)
    if not lead or lead.status == "Merged" or (role == "rep" and lead.rep_id != 1):
        raise HTTPException(404, "Lead unavailable.")
    return lead


def reps_map(db):
    return {rep.id: rep for rep in db.scalars(select(Rep))}


def visible_statement(role):
    statement = select(Lead).where(Lead.status != "Merged")
    if role == "rep":
        statement = statement.where(Lead.rep_id == 1)
    return statement


@app.get("/health")
def health():
    with transaction() as db:
        db.execute(select(1))
    return {"status": "ok"}


@app.get("/api/v1/config")
def config():
    return {"local_demo": not PROD, "model_configured": bool(os.getenv("OPENAI_API_KEY")), "chat": chat_config()}


@app.get("/api/v1/auth/me")
def me(role=Depends(current_role)):
    return {"role": role, "name": "Ananya Rao" if role == "rep" else "Demo Manager"}


@app.post("/api/v1/auth/login")
def login(data: Login, request: Request):
    expected = PASSWORDS.get(data.role)
    if not expected or not secrets.compare_digest(expected.encode(), data.password.encode()):
        raise HTTPException(401, "That role and password combination was not recognized.")
    request.session.clear()
    request.session["role"] = data.role
    return {"role": data.role}


@app.post("/api/v1/auth/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@app.get("/api/v1/leads")
def leads(role=Depends(current_role)):
    with transaction() as db:
        people = reps_map(db)
        return [serialize(lead, people) for lead in sorted(db.scalars(visible_statement(role)), key=lead_order)]


@app.get("/api/v1/leads/{lead_id}")
def detail(lead_id: int, role=Depends(current_role)):
    with transaction() as db:
        lead = accessible(db, lead_id, role)
        timeline = db.scalars(select(Event).where(Event.lead_id == lead_id).order_by(Event.id.desc()))
        tasks = db.scalars(select(Task).where(Task.lead_id == lead_id).order_by(Task.due))
        return {
            **serialize(lead, reps_map(db)),
            "timeline": [{"kind": item.kind, "actor": item.actor, "detail": item.detail, "time": item.created_at}
                         for item in timeline],
            "tasks": [{"id": task.id, "title": task.title, "due": task.due, "done": bool(task.completed_at)}
                      for task in tasks],
            "candidates": candidate_reps(db, lead) if role == "manager" else [],
        }


@app.post("/api/v1/leads", status_code=201)
def intake(data: Intake, role=Depends(manager)):
    row = data.model_dump()
    if row["consent"] not in CONSENTS:
        raise HTTPException(422, "Select a valid consent state.")
    enriched = interpret(row["notes"], DIRECTORY) if row["notes"] and (
        not row["city"] or not row["product"] or row["intent"] == "Unknown" or row["segment"] == "Other"
    ) else {"mode": "Structured intake"}
    for field, empty in (("city", ""), ("product", ""), ("segment", "Other"), ("intent", "Unknown")):
        if row[field] == empty and enriched.get(field):
            row[field] = enriched[field]
    try:
        with transaction(write=True) as db:
            lead = capture_batch(db, [row], enriched["mode"])[0]
            return serialize(lead, reps_map(db))
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


async def bounded(file, limit):
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, "The file is too large for this intake.")
    return content


@app.post("/api/v1/import/csv")
async def import_csv(file: UploadFile = File(...), preview: bool = False, role=Depends(manager)):
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(422, "Upload a CSV file.")
    content = await bounded(file, 200_000)
    digest = hashlib.sha256(content).hexdigest()
    rows, errors = [], []
    try:
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
        if not reader.fieldnames or "organization" not in reader.fieldnames:
            raise HTTPException(422, "CSV header must include organization.")
        for number, row in enumerate(reader, 2):
            if number > 102:
                raise HTTPException(422, "Import up to 100 rows at once.")
            row = {key: value for key, value in row.items() if key is not None and value not in (None, "")}
            row.setdefault("source", "CSV import")
            try:
                data = Intake.model_validate(row).model_dump()
                if data["consent"] not in CONSENTS:
                    raise ValueError("Invalid consent. Use Unknown, Allowed or Withdrawn.")
                rows.append(data)
            except (ValidationError, ValueError) as error:
                message = error.errors()[0]["msg"] if isinstance(error, ValidationError) else str(error)
                errors.append({"row": number, "message": message})
    except (UnicodeDecodeError, csv.Error) as error:
        raise HTTPException(422, "The file must be valid UTF-8 CSV.") from error
    if preview:
        return {
            "count": len(rows), "errors": errors,
            "sample": [{field: row[field] for field in ("organization", "city", "product", "intent")}
                       for row in rows[:5]],
        }

    def commit():
        with transaction(write=True) as db:
            receipt = db.get(ImportReceipt, f"csv:{digest}")
            if receipt:
                return {"count": len(receipt.lead_ids), "ids": receipt.lead_ids, "errors": errors, "replay": True}
            output = capture_batch(db, rows, "CSV import")
            ids = [lead.id for lead in output]
            if ids:
                db.add(ImportReceipt(key=f"csv:{digest}", digest=digest, lead_ids=ids))
            return {"count": len(ids), "ids": ids, "errors": errors, "replay": False}
    try:
        return await asyncio.to_thread(commit)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@app.post("/api/v1/import/document")
async def import_document(file: UploadFile = File(...), role=Depends(manager)):
    name = (file.filename or "").lower()
    if not name.endswith((".pdf", ".txt", ".vcf")):
        raise HTTPException(422, "Use a text PDF, TXT or vCard file.")
    content = await bounded(file, 1_000_000)
    try:
        if name.endswith(".pdf"):
            def pdf_text():
                return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(content)).pages[:3])
            text = await asyncio.to_thread(pdf_text)
        else:
            text = content.decode("utf-8-sig")
    except Exception as error:
        raise HTTPException(422, "The document could not be read.") from error
    if not text.strip():
        raise HTTPException(422, "No readable text was found. Use a text PDF or enter the details manually.")
    extraction = await asyncio.to_thread(interpret, text, DIRECTORY)
    return {"fields": {key: value for key, value in extraction.items() if key != "reference_url"},
            "reference_url": extraction["reference_url"], "excerpt": text.strip()[:750]}


@app.get("/api/v1/directory")
def directory(role=Depends(current_role)):
    return DIRECTORY


@app.get("/api/v1/sample")
def sample(role=Depends(manager)):
    return FileResponse(ROOT / "demo/lead-batch.csv", media_type="text/csv", filename="lead-batch.csv")


@app.post("/api/v1/leads/{lead_id}/review")
def review(lead_id: int, data: Review, role=Depends(manager)):
    with transaction(write=True) as db:
        lead = accessible(db, lead_id, role)
        if lead.status != "Review" or not lead.duplicate_id:
            raise HTTPException(409, "This lead has no duplicate decision pending.")
        if data.decision == "merge":
            canonical = db.get(Lead, lead.duplicate_id)
            if not canonical or canonical.status == "Merged":
                raise HTTPException(409, "The canonical record is unavailable.")
            states = {"Allowed": 0, "Unknown": 1, "Withdrawn": 2}
            consent = max((canonical.data["consent"], lead.data["consent"]), key=states.get)
            canonical.data = {**canonical.data, "consent": consent}
            event(db, canonical, "Merged", f'Merged lead #{lead.id} from {lead.data["source"]}. Consent set to {consent}.', "Manager")
            lead.status = "Merged"
            return {"id": canonical.id}
        if data.decision != "keep":
            raise HTTPException(422, "Choose merge or keep.")
        qualify(db, lead, explicit_keep=True)
        event(db, lead, "Duplicate reviewed", "Manager kept this as a separate inquiry.", "Manager")
        route(db)
        return {"id": lead.id}


@app.post("/api/v1/leads/{lead_id}/assign")
def reschedule(lead_id: int, data: Reassign, role=Depends(manager)):
    with transaction(write=True) as db:
        lead = accessible(db, lead_id, role)
        if lead.status not in ("Assigned", "Unassigned", "Ready") or lead.stage in TERMINAL:
            raise HTTPException(409, "This lead cannot be reassigned.")
        rep = next((rep for rep in candidate_reps(db, lead) if rep["id"] == data.rep_id and rep["eligible"]), None)
        if not rep:
            raise HTTPException(409, "This representative is not currently eligible.")
        if lead.rep_id != data.rep_id:
            assign(db, lead, rep, "Manager", data.reason)
            route(db)
        return {"ok": True}


@app.post("/api/v1/leads/{lead_id}/stage")
def change_stage(lead_id: int, data: StageChange, role=Depends(current_role)):
    with transaction(write=True) as db:
        lead = accessible(db, lead_id, role)
        if data.stage not in STAGES or lead.status != "Assigned" or lead.stage in TERMINAL:
            raise HTTPException(409, "This stage transition is unavailable.")
        if data.stage != "Lost" and STAGES.index(data.stage) != STAGES.index(lead.stage) + 1:
            raise HTTPException(409, "Move to the next stage or close the opportunity as lost.")
        event(db, lead, "Stage changed", f"{lead.stage} → {data.stage}", role.title())
        lead.stage, lead.updated_at = data.stage, now()
        lead.opportunity_at = lead.opportunity_at or lead.updated_at
        route(db)
        return {"ok": True}


@app.post("/api/v1/leads/{lead_id}/consent")
def change_consent(lead_id: int, data: ConsentChange, role=Depends(manager)):
    if data.consent not in CONSENTS:
        raise HTTPException(422, "Select a valid consent state.")
    with transaction(write=True) as db:
        lead = accessible(db, lead_id, role)
        event(db, lead, "Consent updated", f'Promotional email: {lead.data["consent"]} → {data.consent}', "Manager")
        lead.data = {**lead.data, "consent": data.consent}
        return {"ok": True}


@app.post("/api/v1/leads/{lead_id}/copilot")
def copilot(lead_id: int, data: CopilotRequest, role=Depends(current_role)):
    if data.action not in ACTIONS:
        raise HTTPException(422, "Choose a supported copilot action.")
    with transaction() as db:
        lead = accessible(db, lead_id, role)
        result = advise(lead, data.action, data.question)
    result["suggested_due_date"] = (date.fromisoformat(today()) + timedelta(days=2)).isoformat()
    return result


@app.post("/api/v1/leads/{lead_id}/tasks")
def add_task(lead_id: int, data: TaskInput, role=Depends(current_role)):
    with transaction(write=True) as db:
        lead = accessible(db, lead_id, role)
        if lead.status != "Assigned" or lead.stage in TERMINAL:
            raise HTTPException(409, "Follow-ups require an active assigned lead.")
        task = Task(lead_id=lead.id, title=data.title, due=data.due.isoformat())
        db.add(task)
        db.flush()
        event(db, lead, "Task created", f"{task.title} · due {task.due}", role.title())
        followups(db)
        return {"id": task.id}


@app.post("/api/v1/tasks/{task_id}/complete")
def complete_task(task_id: int, role=Depends(current_role)):
    with transaction(write=True) as db:
        task = db.get(Task, task_id)
        if not task:
            raise HTTPException(404, "Task unavailable.")
        lead = accessible(db, task.lead_id, role)
        if not task.completed_at:
            task.completed_at = now()
            lead.updated_at = now()
            event(db, lead, "Task completed", task.title, role.title())
        return {"ok": True}


@app.get("/api/v1/reps")
def representatives(role=Depends(manager)):
    with transaction() as db:
        people = reps_map(db)
        leads = db.scalars(visible_statement(role)).all()
        return [{"id": rep.id, "name": rep.name, "city": rep.city, "specialty": rep.specialty,
                 "available": rep.available, "capacity": rep.capacity,
                 "load": sum(lead.rep_id == rep.id and lead.stage not in TERMINAL for lead in leads)}
                for rep in people.values()]


@app.post("/api/v1/reps/{rep_id}")
def rep_settings(rep_id: int, data: RepSettings, role=Depends(manager)):
    with transaction(write=True) as db:
        rep = db.get(Rep, rep_id)
        if not rep:
            raise HTTPException(404, "Representative unavailable.")
        rep.available, rep.capacity = data.available, data.capacity
        route(db)
        return {"ok": True}


@app.get("/api/v1/alerts")
def alerts(role=Depends(current_role)):
    with transaction() as db:
        visible = {lead.id for lead in db.scalars(visible_statement(role))}
        statement = select(Alert).where(Alert.lead_id.in_(visible)).order_by(Alert.id.desc()).limit(35)
        return [{"id": row.id, "lead_id": row.lead_id, "message": row.message, "time": row.created_at,
                 "read": row.read_at is not None, "type": row.key.split(":")[0]} for row in db.scalars(statement)]


@app.post("/api/v1/alerts/{alert_id}/read")
def read_alert(alert_id: int, role=Depends(current_role)):
    with transaction(write=True) as db:
        alert = db.get(Alert, alert_id)
        if not alert:
            raise HTTPException(404, "Notification unavailable.")
        accessible(db, alert.lead_id, role)
        alert.read_at = now()
        return {"ok": True}


class PolicyInput(BaseModel):
    weights: dict[str, int]
    threshold: int = Field(ge=1, le=100)


@app.get("/api/v1/policy")
def read_policy(role=Depends(manager)):
    with transaction() as db:
        policy = db.get(Policy, 1)
        return {"weights": policy.weights, "threshold": policy.threshold, "version": policy.version}


@app.post("/api/v1/policy")
def update_policy(data: PolicyInput, role=Depends(manager)):
    if (data.weights.keys() != DEFAULT_WEIGHTS.keys() or min(data.weights.values()) < 1
            or sum(data.weights.values()) != 100):
        raise HTTPException(422, "Supply each positive weight and make the weights total 100.")
    with transaction(write=True) as db:
        policy = db.get(Policy, 1)
        policy.weights, policy.threshold = data.weights, data.threshold
        policy.version += 1
        return {"version": policy.version}


@app.post("/api/v1/chat")
def chat(data: ChatRequest, role=Depends(current_role)):
    with transaction() as db:
        if data.lead_id:
            leads = [accessible(db, data.lead_id, role)]
        else:
            leads = sorted(db.scalars(visible_statement(role)), key=lead_order)
        people = reps_map(db)
        records = []
        for lead in leads[:20]:
            rep = people.get(lead.rep_id)
            records.append({
                "id": lead.id, "organization": lead.data["organization"], "city": lead.data["city"],
                "product": lead.data["product"], "purchase_intent": lead.data["intent"],
                "score": lead.score, "score_factors": lead.factors, "priority": lead.priority,
                "status": lead.status, "stage": lead.stage, "owner": rep.name if rep else None,
                "promotional_email_consent": lead.data["consent"],
                "stalled": stalled(lead),
            })
        context = {
            "scope": "selected lead" if data.lead_id else "priority-ranked accessible leads",
            "visible_count": len(leads), "included_count": len(records), "leads": records,
        }
    return generate_reply(data, context)


@app.get("/api/v1/model")
def model_info(role=Depends(current_role)):
    return {"name": "Logistic regression", "data": "Synthetic business outcomes", **conversion_model()[1]}


dist = ROOT / "frontend/dist"
if dist.exists():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/")
    def dashboard():
        return FileResponse(dist / "index.html")
