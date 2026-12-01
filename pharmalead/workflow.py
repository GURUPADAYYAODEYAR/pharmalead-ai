from collections import Counter
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from difflib import SequenceMatcher
from pathlib import Path
import json

from sqlalchemy import func, select

from .intelligence import DEFAULT_WEIGHTS, STAGES, conversion, normalize, score
from .store import Alert, Base, Event, Lead, Policy, Rep, RepTerritory, RoutingLock, Task, engine, now, transaction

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


def rep_workloads(db):
    counts = db.execute(select(Lead.rep_id, func.count(Lead.id)).where(
        Lead.rep_id.is_not(None), Lead.stage.notin_(TERMINAL), Lead.status != "Merged"
    ).group_by(Lead.rep_id))
    return dict(counts.all())


def territory_map(db):
    return {entry.rep_id: entry.cities for entry in db.scalars(select(RepTerritory))}


def routing_reps(db):
    territories = territory_map(db)
    return [SimpleNamespace(
        id=rep.id, name=rep.name, city=rep.city, specialty=rep.specialty, segment=rep.segment,
        available=rep.available, capacity=rep.capacity, performance=rep.performance,
        coverage_cities=territories.get(rep.id, []),
    ) for rep in db.scalars(select(Rep))]


def covered_cities(rep):
    return {normalize(city) for city in (rep.city, *rep.coverage_cities)}


def candidate_reps(db, lead):
    return rank_reps(lead, routing_reps(db), rep_workloads(db))


def rank_reps(lead, reps, loads):
    result = []
    city = normalize(lead.data["city"])
    for rep in reps:
        load = loads.get(rep.id, 0)
        reason = None
        local = normalize(rep.city) == city
        if city not in covered_cities(rep):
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
        established_rep = lead.data.get("relationship_rep_id") or (lead.rep_id if lead.data["prior_relationship"] else None)
        relationship = 10 if established_rep == rep.id else 0
        points = (25 if local else 17) + expertise + segment + availability + relationship + round(rep.performance * 5) + 5
        result.append({"id": rep.id, "name": rep.name, "city": rep.city, "specialty": rep.specialty,
                       "load": load, "capacity": rep.capacity, "available": rep.available,
                       "eligible": reason is None, "reason": reason,
                       "territory_fit": "Home city" if local else "Additional coverage",
                       "match": points if reason is None else None})
    return sorted(result, key=lambda rep: (not rep["eligible"], -(rep["match"] or 0), rep["load"], rep["id"]))


def assign(db, lead, rep, actor="Lead agent", reason=""):
    lead.rep_id = rep["id"]
    lead.status = "Assigned"
    lead.assigned_at = lead.assigned_at or now()
    lead.updated_at = now()
    event(db, lead, "Assigned", f'{rep["name"]} · {rep["match"]}/100 match. {reason or rep["specialty"] + ", " + rep["city"] + ", capacity available."}', actor)
    alert(db, lead, f'assigned:{rep["id"]}', f'{lead.data["organization"]} assigned to {rep["name"]}')


def plan_assignments(queue, reps, loads, *, require_product_fit=False):
    remaining_loads = loads.copy()
    for lead in sorted(queue, key=lead_order):
        candidates = rank_reps(lead, reps, remaining_loads)
        product = normalize(lead.data["product"])
        candidate = next((rep for rep in candidates if rep["eligible"] and (
            not (require_product_fit or lead.data.get("leave_product_fit")) or normalize(rep["specialty"]) in product
        )), None)
        if candidate and candidate["id"] != lead.rep_id:
            if lead.rep_id is not None:
                remaining_loads[lead.rep_id] = max(0, remaining_loads.get(lead.rep_id, 0) - 1)
            remaining_loads[candidate["id"]] = remaining_loads.get(candidate["id"], 0) + 1
        yield lead, candidate, candidates


def route(db):
    queue = db.scalars(select(Lead).where(Lead.status.in_(("Ready", "Unassigned")))).all()
    reps = routing_reps(db)
    for lead, candidate, _ in plan_assignments(queue, reps, rep_workloads(db)):
        if candidate:
            assign(db, lead, candidate)
        elif lead.status == "Ready":
            lead.status = "Unassigned"
            event(db, lead, "Waiting", "No available representative with matching territory and capacity.")


def preview_coverage(db, rep, *, available, capacity, include_assigned):
    reps = routing_reps(db)
    names = {item.id: item.name for item in reps}
    workspace = list(db.scalars(select(Lead).where(
        Lead.stage.notin_(TERMINAL), Lead.status != "Merged"
    )))
    active = sorted((lead for lead in workspace if lead.rep_id == rep.id), key=lead_order)
    excess = (len(active) if not available else max(0, len(active) - capacity)) if include_assigned else 0
    released = {lead.id for lead in active[len(active) - excess:]}
    loads = Counter(lead.rep_id for lead in workspace if lead.rep_id is not None)
    if released:
        loads[rep.id] -= len(released)

    details = next(item for item in reps if item.id == rep.id)
    scenario = SimpleNamespace(**{**vars(details), "available": available, "capacity": capacity})
    reps = [scenario if item.id == rep.id else item for item in reps]
    queue = []
    originals = {}
    for lead in workspace:
        if lead.id in released:
            queue.append(SimpleNamespace(id=lead.id, data=lead.data, rep_id=None, priority=lead.priority,
                                         score=lead.score, created_at=lead.created_at))
        elif lead.status in ("Ready", "Unassigned"):
            queue.append(lead)
        originals[lead.id] = lead

    rows = []
    for lead, candidate, candidates in plan_assignments(queue, reps, loads):
        original = originals[lead.id]
        if candidate:
            reason = f'{candidate["match"]}/100 match · {candidate["territory_fit"]} · {candidate["specialty"]}'
        else:
            local_reasons = {item["reason"] for item in candidates if item["reason"] != "Different territory"}
            reason = " / ".join(sorted(local_reasons)) if local_reasons else "No rep covers this territory"
        rows.append({
            "id": lead.id, "organization": lead.data["organization"], "city": lead.data["city"],
            "priority": lead.priority, "score": lead.score, "value": lead.data["value"],
            "before": names.get(original.rep_id), "after": candidate["name"] if candidate else None, "reason": reason,
        })
    return {"representative": rep.name, "released": len(released), "rows": rows}


def run_leave_challenge(db, leaving):
    leave_names = {rep.id: rep.name for rep in leaving}
    for rep in leaving:
        rep.available = False

    affected = list(db.scalars(select(Lead).where(
        Lead.rep_id.in_(list(leave_names)), Lead.stage.notin_(TERMINAL), Lead.status != "Merged"
    )))
    previous = {lead.id: leave_names[lead.rep_id] for lead in affected}
    for lead in affected:
        lead.rep_id, lead.status = None, "Unassigned"
        lead.updated_at = now()
        event(db, lead, "Coverage released", f'{previous[lead.id]} went on leave.', "Manager")
    queue = list(db.scalars(select(Lead).where(
        Lead.priority == "High", Lead.status.in_(("Ready", "Unassigned")), Lead.stage.notin_(TERMINAL)
    )))
    rows = []
    reps = routing_reps(db)
    for lead, candidate, candidates in plan_assignments(queue, reps, rep_workloads(db), require_product_fit=True):
        if candidate:
            reason = f'{candidate["territory_fit"]} · {candidate["specialty"]} · {candidate["match"]}/100 match'
            assign(db, lead, candidate, reason=f"Leave coverage. {reason}.")
        else:
            lead.status = "Unassigned"
            lead.data = {**lead.data, "leave_product_fit": True}
            territory = [rep for rep in candidates if rep["reason"] != "Different territory"]
            product = normalize(lead.data["product"])
            suitable = [rep for rep in territory if normalize(rep["specialty"]) in product]
            blockers = sorted({rep["reason"] for rep in suitable if rep["reason"]})
            reason = (" / ".join(blockers) if suitable else
                      "No product-matched rep in this territory" if territory else "No rep covers this territory")
            event(db, lead, "Coverage pending", reason)
        rows.append({
            "id": lead.id, "organization": lead.data["organization"], "score": lead.score, "city": lead.data["city"],
            "before": previous.get(lead.id), "after": candidate["name"] if candidate else None,
            "rep_id": candidate["id"] if candidate else None, "reason": reason,
        })
    return {
        "on_leave": [rep.name for rep in leaving], "rows": rows,
        "other_released": sum(lead.priority != "High" for lead in affected),
    }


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


def missing_qualification_fields(data):
    return [
        field for field, missing in (
            ("city", not data["city"]),
            ("product", not data["product"]),
            ("intent", not data["intent"] or data["intent"] == "Unknown"),
        ) if missing
    ]


def refresh_score(db, lead):
    policy = db.get(Policy, 1)
    territory = any(normalize(lead.data["city"]) in covered_cities(rep) for rep in routing_reps(db))
    lead.score, lead.factors, lead.priority = score(lead.data, territory, policy.weights)
    return policy


def qualify(db, lead, explicit_keep=False):
    data = lead.data
    policy = refresh_score(db, lead)
    missing = missing_qualification_fields(data)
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
    rep_cities = {city for rep in routing_reps(db) for city in covered_cities(rep)}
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


def serialize(lead, reps, overdue_ids=()):
    rep = reps.get(lead.rep_id)
    estimate = conversion(lead)
    inactive = stalled(lead)
    reasons = []
    if lead.stage not in TERMINAL:
        if inactive:
            reasons.append("No recent opportunity activity")
        if lead.id in overdue_ids:
            reasons.append("Overdue follow-up")
        if lead.opportunity_at and estimate < .45:
            reasons.append("Low estimated conversion")
        if lead.status in ("Ready", "Unassigned") and lead.priority == "High":
            reasons.append("High-priority lead awaiting assignment")
    return {"id": lead.id, **lead.data, "score": lead.score, "factors": lead.factors,
            "priority": lead.priority, "status": lead.status, "stage": lead.stage,
            "owner": rep.name if rep else None, "rep_id": lead.rep_id, "duplicate_id": lead.duplicate_id,
            "created_at": lead.created_at, "updated_at": lead.updated_at,
            "assigned_at": lead.assigned_at, "opportunity_at": lead.opportunity_at,
            "conversion": estimate, "stalled": inactive, "risk_reasons": reasons}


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
        if not db.get(Rep, 5):
            db.add(Rep(id=5, name="Nina D'Souza", city="Mumbai", specialty="Cardiology", segment="Hospital",
                       capacity=3, available=True, performance=.84))
