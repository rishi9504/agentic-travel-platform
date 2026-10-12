"""Immutable local release intent/history and a leased execution projection."""
from datetime import datetime
from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from .models import Base, Record


class EnvironmentRelease(Record, Base):
    __tablename__ = "environment_releases"
    __table_args__ = (CheckConstraint("environment IN ('DEV','UAT','STAGING','PROD')", name="ck_release_environment"),)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("agent_versions.id"))
    environment: Mapped[str] = mapped_column(String(20))
    revision_id: Mapped[str] = mapped_column(ForeignKey("environment_selection_revisions.id"))
    approval_id: Mapped[str] = mapped_column(ForeignKey("promotion_requests.id"))
    assertion_id: Mapped[str | None] = mapped_column(ForeignKey("certification_context_assertions.id"), nullable=True)
    intent: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    requested_by: Mapped[str] = mapped_column(String(200))
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ReleaseExecution(Base):
    __tablename__ = "release_executions"
    __table_args__ = (CheckConstraint("fence >= 0 AND attempts >= 0", name="ck_release_execution_counters"),)
    release_id: Mapped[str] = mapped_column(ForeignKey("environment_releases.id"), primary_key=True)
    operation_id: Mapped[str] = mapped_column(String(36), unique=True)
    phase: Mapped[str] = mapped_column(String(20), default="DEPLOY")
    state: Mapped[str] = mapped_column(String(20), default="QUEUED")
    fence: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    observed: Mapped[dict] = mapped_column(JSON, default=dict)


class ReleaseEvent(Record, Base):
    __tablename__ = "release_events"
    release_id: Mapped[str] = mapped_column(ForeignKey("environment_releases.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    actor: Mapped[str] = mapped_column(String(200))
    details: Mapped[dict] = mapped_column(JSON)


class ReleaseSmokeEvidence(Record, Base):
    __tablename__ = "release_smoke_evidence"
    __table_args__ = (UniqueConstraint("release_id", "fence"),)
    release_id: Mapped[str] = mapped_column(ForeignKey("environment_releases.id"), index=True)
    fence: Mapped[int] = mapped_column(Integer)
    intent_digest: Mapped[str] = mapped_column(String(64))
    context_fingerprint: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(20))
    evidence: Mapped[dict] = mapped_column(JSON)
