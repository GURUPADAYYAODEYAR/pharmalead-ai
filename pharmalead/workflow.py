from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path
import json

from sqlalchemy import func, select

from .intelligence import DEFAULT_WEIGHTS, STAGES, conversion, normalize, score
from .store import Alert, Base, Event, Lead, Policy, Rep, RoutingLock, Task, engine, now, transaction

ROOT = Path(__file__).resolve().parent.parent
DIRECTORY = json.loads((ROOT / "demo/organizations.json").read_text(encoding="utf-8-sig"))
PRIORITY = {"High": 0, "Medium": 1, "Low": 2}
TERMINAL = ("Won", "Lost")


def timestamp(days=0):
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat(timespec="seconds")


def today():
    return datetime.now(timezone.utc).date().isoformat()


def key(data):
    return "|".join(normalize(data[field]) for field in ("organization", "city", "product"))


def event(db, lead, kind, detail, actor="Lead agent"):
    db.add(Event(lead_id=lead.id, kind=kind, actor=actor, detail=detail))


def alert(db, lead, alert_key, message):
    previous = db.scalar(select(Alert.id).where(Alert.lead_id == lead.id, Alert.key == alert_key))
    if previous is None:
        db.add(Alert(lead_id=lead.id, key=alert_key, message=message))


def lead_order(lead):
    return PRIORITY[lead.priority], -lead.score, lead.created_at, lead.id


def candidate_reps(db, lead):
    result = []
    city = normalize(lead.data["city"])
    for rep in db.scalars(select(Rep)):
        load = db.scalar(select(func.count(Lead.id)).where(
            Lead.rep_id == rep.id, Lead.stage.notin_(TERMINAL), Lead.status != "Merged"
        ))
        reason = None
        if normalize(rep.city) != city:
            reason = "Different territory"
        elif not rep.available:
            reason = "Unavailable"
        elif load >= rep.capacity and lead.rep_id != rep.id:
            reason = "At capacity"
        product = normalize(lead.data["product"])
        specialty = normalize(rep.specialty)
        expertise = 25 if product == specialty else 16 if product and specialty in product else 3
        segment = 15 if rep.segment == lead.data["segment"] else 5
        availability = round(15 * (1 - min(load / max(rep.capacity, 1), 1)))
        relationship = 10 if lead.data["prior_relationship"] and lead.rep_id == rep.id else 0
        points = 25 + expertise + segment + availability + relationship + round(rep.performance * 5) + 5
        result.append({"id": rep.id, "name": rep.name, "city": rep.city, "specialty": rep.specialty,
                       "load": load, "capacity": rep.capacity, "available": rep.available,
                       "eligible": reason is None, "reason": reason,
                       "match": points if reason is None else None})
    return sorted(result, key=lambda rep: (not rep["eligible"], -(rep["match"] or 0), rep["load"], rep["id"]))


def assign(db, lead, rep, actor="Lead agent", reason=""):
    lead.rep_id = rep["id"]
    lead.status = "Assigned"
    lead.assigned_at = lead.assigned_at or now()
    lead.updated_at = now()
    event(db, lead, "Assigned", f'{rep["name"]} · {rep["match"]}/100 match. {reason or rep["specialty"] + ", " + rep["city"] + ", capacity available."}', actor)
    alert(db, lead, f'assigned:{rep["id"]}', f'{lead.data["organization"]} assigned to {rep["name"]}')


def route(db):
    queue = db.scalars(select(Lead).where(Lead.status.in_(("Ready", "Unassigned")))).all()
    for lead in sorted(queue, key=lead_order):
        candidate = next((rep for rep in candidate_reps(db, lead) if rep["eligible"]), None)
        if candidate:
            assign(db, lead, candidate)
        elif lead.status == "Ready":
            lead.status = "Unassigned"
            event(db, lead, "Waiting", "No available representative with matching territory and capacity.")


def existing_duplicate(db, data, identity, exclude=0):
    active = (Lead.id != exclude, Lead.status.notin_(("Merged", "Review")))
    exact = db.scalar(select(Lead).where(*active, Lead.identity == identity).order_by(Lead.id))
    if exact:
        return exact
    org = normalize(data["organization"])
    city = normalize(data["city"])
    product = normalize(data["product"])
    if not city or not product:
        return None
    for lead in db.scalars(select(Lead).where(*active).order_by(Lead.id)):
        if (normalize(lead.data["city"]) == city and normalize(lead.data["product"]) == product
                and SequenceMatcher(None, org, normalize(lead.data["organization"])).ratio() >= .89):
            return lead
    return None


def qualify(db, lead, explicit_keep=False):
    data = lead.data
    policy = db.get(Policy, 1)
    territory = bool(db.scalar(select(Rep.id).where(func.lower(Rep.city) == data["city"].lower()).limit(1)))
    lead.score, lead.factors, lead.priority = score(data, territory, policy.weights)
    missing = not data["city"] or not data["product"] or data["intent"] == "Unknown"
    other = None if explicit_keep else existing_duplicate(db, data, lead.identity, lead.id)
    lead.duplicate_id = other.id if other else None
    if other:
        lead.status = "Review"
        event(db, lead, "Duplicate flagged", f'Possible match with lead #{other.id} based on organization, city and product.')
    elif missing:
        lead.status = "Review"
        event(db, lead, "Review required", "City, product and purchase intent are required to qualify.")
    else:
        lead.status = "Ready" if lead.score >= policy.threshold else "Nurture"
    event(db, lead, "Qualified" if lead.status == "Ready" else "Scored",
          f'{lead.score}/100 · {lead.priority} priority · qualification rules v{policy.version}.')


def create_lead(db, data, mode="Form / CSV"):
    lead = Lead(data=data, identity=key(data), score=0, factors=[], priority="Low", status="New")
    db.add(lead)
    db.flush()
    event(db, lead, "Captured", f'Captured via {data["source"]} · {mode}.')
    qualify(db, lead)
    return lead


def capture_batch(db, rows, mode):
    weights = db.get(Policy, 1).weights
    rep_cities = {normalize(rep.city) for rep in db.scalars(select(Rep))}
    ordered = sorted(enumerate(rows), key=lambda row: -score(row[1], normalize(row[1]["city"]) in rep_cities, weights)[0])
    result = {}
    for index, intake in ordered:
        if intake.get("external_id"):
            from .store import ImportReceipt
            import hashlib
            receipt_key = "crm:" + normalize(intake["source"]) + ":" + intake["external_id"]
            digest = hashlib.sha256(json.dumps(intake, sort_keys=True).encode()).hexdigest()
            receipt = db.get(ImportReceipt, receipt_key)
            if receipt:
                if receipt.digest != digest:
                    raise ValueError("External ID already exists with different values.")
                result[index] = db.get(Lead, receipt.lead_ids[0])
                continue
        lead = create_lead(db, intake, mode)
        if intake.get("external_id"):
            db.add(ImportReceipt(key=receipt_key, digest=digest, lead_ids=[lead.id]))
            db.flush()
        result[index] = lead
    route(db)
    return [result[index] for index in range(len(rows))]


def stalled(lead):
    return bool(lead.opportunity_at and lead.stage not in TERMINAL and lead.updated_at[:10] < timestamp(-7)[:10])


def followups(db):
    for task in db.scalars(select(Task).where(Task.completed_at.is_(None), Task.due <= today())):
        lead = db.get(Lead, task.lead_id)
        if lead.status == "Merged" or lead.stage in TERMINAL:
            continue
        prefix = "overdue" if task.due < today() else "due"
        alert(db, lead, f"{prefix}:{task.id}", f'{prefix.title()}: {task.title} · {lead.data["organization"]}')


def serialize(lead, reps):
    rep = reps.get(lead.rep_id)
    return {"id": lead.id, **lead.data, "score": lead.score, "factors": lead.factors,
            "priority": lead.priority, "status": lead.status, "stage": lead.stage,
            "owner": rep.name if rep else None, "rep_id": lead.rep_id, "duplicate_id": lead.duplicate_id,
            "created_at": lead.created_at, "updated_at": lead.updated_at,
            "assigned_at": lead.assigned_at, "opportunity_at": lead.opportunity_at,
            "conversion": conversion(lead), "stalled": stalled(lead)}


def seed(db):
    if db.scalar(select(func.count(Lead.id))):
        return
    db.add_all([
        Rep(id=1, name="Ananya Rao", city="Bengaluru", specialty="Oncology diagnostics", segment="Hospital", capacity=4, available=True, performance=.92),
        Rep(id=2, name="Vikram Patel", city="Bengaluru", specialty="Diagnostics", segment="Laboratory", capacity=4, available=True, performance=.82),
        Rep(id=3, name="Dr. Meera Nair", city="Mumbai", specialty="Cardiology", segment="Hospital", capacity=3, available=True, performance=.88),
        Rep(id=4, name="Riya Sharma", city="Bengaluru", specialty="Oncology diagnostics", segment="Hospital", capacity=5, available=False, performance=.99),
    ])
    db.flush()
    fixtures = [
        ("Meridian Multispecialty", "Bengaluru", "Hospital", "Oncology diagnostics", "Demo request", "Conference", 4, 450000, "Allowed", 1, "Proposal", 10),
        ("Asterfield Diagnostics", "Bengaluru", "Laboratory", "Diagnostics", "Quote request", "Website", 4, 520000, "Allowed", 2, "Engaged", 1),
        ("Northcrest Heart Centre", "Mumbai", "Hospital", "Cardiology", "Demo request", "CRM", 5, 670000, "Allowed", 3, "Proposal", 2),
        ("Silverfern Clinical Labs", "Bengaluru", "Laboratory", "Diagnostics", "Product inquiry", "Field team", 3, 290000, "Unknown", 2, "Engaged", 3),
        ("Riverbend Hospital", "Bengaluru", "Hospital", "Oncology diagnostics", "Quote request", "Website", 4, 780000, "Allowed", 1, "Won", 6),
        ("Oakline Health Network", "Mumbai", "Hospital", "Cardiology", "Product inquiry", "Conference", 2, 240000, "Withdrawn", 3, "Lost", 12),
        ("Juniper Health Partners", "Mysuru", "Distributor", "Vaccines", "Partnership", "Partner", 4, 590000, "Unknown", None, "New", 4),
        ("Arcadia Specialist Clinic", "Bengaluru", "Clinic", "Diagnostics", "Newsletter", "Webinar", 1, 25000, "Unknown", None, "New", 5),
        ("Kestrel Care Hospital", "Bengaluru", "Hospital", "Oncology diagnostics", "Quote request", "Campaign", 5, 670000, "Allowed", 1, "Qualified", 1),
        ("Harborview Research", "Mumbai", "Research institution", "General portfolio", "Newsletter", "Digital", 2, 40000, "Unknown", None, "New", 2),
    ]
    fields = ("organization", "city", "segment", "product", "intent", "source", "engagement", "value", "consent")
    for fixture in fixtures:
        data = {**dict(zip(fields, fixture)), "notes": "Fictional demonstration record.", "prior_relationship": True, "external_id": ""}
        lead = create_lead(db, data, "Demo seed")
        rep_id, stage, days = fixture[9:]
        lead.created_at = timestamp(-days - 1)
        lead.updated_at = timestamp(-days)
        if rep_id:
            rep = next(item for item in candidate_reps(db, lead) if item["id"] == rep_id)
            assign(db, lead, rep)
            lead.assigned_at = timestamp(-days)
            lead.updated_at = timestamp(-days)
            lead.opportunity_at = timestamp(-days)
            lead.stage = stage
            db.flush()
        if stage == "Proposal" and days == 10:
            db.add(Task(lead_id=lead.id, title="Schedule product discussion", due=timestamp(-2)[:10]))
    route(db)
    followups(db)


def initialize():
    Base.metadata.create_all(engine)
    with transaction() as db:
        if not db.get(RoutingLock, 1):
            db.add(RoutingLock(id=1))
        if not db.get(Policy, 1):
            db.add(Policy(id=1, weights=DEFAULT_WEIGHTS, threshold=65, version=1))
    with transaction(write=True) as db:
        seed(db)
