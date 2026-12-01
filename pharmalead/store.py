import os
from contextlib import contextmanager
from datetime import datetime, timezone

from dotenv import load_dotenv
from sqlalchemy import JSON, Boolean, Column, Float, ForeignKey, Integer, String, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Session

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL") or "sqlite:///./pharmalead.db"
if DATABASE_URL.startswith(("postgres://", "postgresql://")):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL.split("://", 1)[1]
engine = create_engine(DATABASE_URL, pool_pre_ping=True)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Base(DeclarativeBase):
    pass


class RoutingLock(Base):
    __tablename__ = "routing_lock"
    id = Column(Integer, primary_key=True)


class Policy(Base):
    __tablename__ = "routing_policy"
    id = Column(Integer, primary_key=True)
    weights = Column(JSON, nullable=False)
    threshold = Column(Integer, nullable=False)
    version = Column(Integer, nullable=False)


class Rep(Base):
    __tablename__ = "reps"
    id = Column(Integer, primary_key=True)
    name = Column(String(80), nullable=False)
    city = Column(String(80), nullable=False)
    specialty = Column(String(80), nullable=False)
    segment = Column(String(80), nullable=False)
    capacity = Column(Integer, nullable=False)
    available = Column(Boolean, nullable=False)
    performance = Column(Float, nullable=False)


class RepTerritory(Base):
    __tablename__ = "rep_territory"
    rep_id = Column(Integer, ForeignKey("reps.id"), primary_key=True)
    cities = Column(JSON, nullable=False)


class Lead(Base):
    __tablename__ = "leads"
    id = Column(Integer, primary_key=True)
    data = Column(JSON, nullable=False)
    identity = Column(String(360), nullable=False, index=True)
    score = Column(Integer, nullable=False)
    factors = Column(JSON, nullable=False)
    priority = Column(String(12), nullable=False)
    status = Column(String(24), nullable=False, index=True)
    stage = Column(String(20), nullable=False, default="New")
    rep_id = Column(Integer, ForeignKey("reps.id"), index=True)
    duplicate_id = Column(Integer, ForeignKey("leads.id"))
    created_at = Column(String(30), nullable=False, default=now)
    updated_at = Column(String(30), nullable=False, default=now)
    assigned_at = Column(String(30))
    opportunity_at = Column(String(30))


class Event(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)
    kind = Column(String(32), nullable=False)
    actor = Column(String(64), nullable=False)
    detail = Column(String(512), nullable=False)
    created_at = Column(String(30), nullable=False, default=now)


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (UniqueConstraint("lead_id", "key"),)
    id = Column(Integer, primary_key=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)
    key = Column(String(80), nullable=False)
    message = Column(String(250), nullable=False)
    created_at = Column(String(30), nullable=False, default=now)
    read_at = Column(String(30))


class Task(Base):
    __tablename__ = "tasks"
    id = Column(Integer, primary_key=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)
    title = Column(String(120), nullable=False)
    due = Column(String(10), nullable=False)
    completed_at = Column(String(30))


class ImportReceipt(Base):
    __tablename__ = "import_receipts"
    key = Column(String(160), primary_key=True)
    digest = Column(String(64), nullable=False)
    lead_ids = Column(JSON, nullable=False)


@contextmanager
def transaction(write=False):
    with Session(engine) as db:
        with db.begin():
            if write:
                if engine.dialect.name == "sqlite":
                    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
                else:
                    db.get(RoutingLock, 1, with_for_update=True)
            yield db
