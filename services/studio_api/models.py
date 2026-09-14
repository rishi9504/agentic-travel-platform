from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Record:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Agent(Record, Base):
    __tablename__ = "agents"
    name: Mapped[str] = mapped_column(String(200))
    owner: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(String, default="")
    archived: Mapped[bool] = mapped_column(Boolean, default=False)


class AgentVersion(Record, Base):
    __tablename__ = "agent_versions"
    __table_args__ = (UniqueConstraint("agent_id", "number"),)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"))
    number: Mapped[int] = mapped_column(Integer)
    configuration: Mapped[dict] = mapped_column(JSON)
    state: Mapped[str] = mapped_column(String(30), default="DRAFT")
    frozen: Mapped[bool] = mapped_column(Boolean, default=False)


class PromotionRequest(Record, Base):
    __tablename__ = "promotion_requests"
    version_id: Mapped[str] = mapped_column(ForeignKey("agent_versions.id"))
    source: Mapped[str] = mapped_column(String(30))
    target: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(30), default="PENDING")
    requested_by: Mapped[str] = mapped_column(String(200))


class PromotionDecision(Record, Base):
    __tablename__ = "promotion_decisions"
    request_id: Mapped[str] = mapped_column(ForeignKey("promotion_requests.id"), unique=True)
    outcome: Mapped[str] = mapped_column(String(30))
    actor: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str] = mapped_column(String)


class AuditEvent(Record, Base):
    __tablename__ = "audit_events"
    actor: Mapped[str] = mapped_column(String(200))
    action: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[str] = mapped_column(String(36), index=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
