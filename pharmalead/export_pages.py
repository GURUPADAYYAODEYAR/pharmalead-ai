"""Export public fictional fixtures and a fitted prediction model for GitHub Pages."""
import json
import os
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as directory:
    os.environ["DATABASE_URL"] = f"sqlite:///{(Path(directory) / 'export.db').as_posix()}"

    from sqlalchemy import select
    from pharmalead.intelligence import conversion_model
    from pharmalead.store import Alert, Event, Lead, Policy, Rep, Task, engine, now, transaction
    from pharmalead.workflow import initialize, serialize

    initialize()
    with transaction() as db:
        people = {rep.id: rep for rep in db.scalars(select(Rep))}
        reps = [{column.name: getattr(rep, column.name) for column in Rep.__table__.columns}
                for rep in people.values()]
        leads = [serialize(lead, people) for lead in db.scalars(select(Lead).order_by(Lead.id))]
        alerts = [{"id": a.id, "lead_id": a.lead_id, "message": a.message, "time": a.created_at,
                   "read": False, "type": a.key.split(":")[0], "key": a.key}
                  for a in db.scalars(select(Alert))]
        timeline = [{"lead_id": e.lead_id, "kind": e.kind, "actor": e.actor, "detail": e.detail, "time": e.created_at}
                    for e in db.scalars(select(Event).order_by(Event.id.desc()))]
        tasks = [{"id": t.id, "lead_id": t.lead_id, "title": t.title, "due": t.due, "done": False}
                 for t in db.scalars(select(Task))]
        policy = db.get(Policy, 1)
        policy_data = {"weights": policy.weights, "threshold": policy.threshold, "version": policy.version}

    engine.dispose()
    model, metrics = conversion_model()
    snapshot = {
        "generated_at": now(), "leads": leads, "reps": reps, "alerts": alerts,
        "events": timeline, "tasks": tasks, "policy": policy_data,
        "prediction": {"coefficients": model.coef_[0].tolist(), "intercept": float(model.intercept_[0]), "metrics": metrics},
    }
    (Path(__file__).resolve().parent.parent / "frontend/pages-fixtures.json").write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
