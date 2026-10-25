"""Minimal durable structured runtime observations, never raw conversation logs."""
from datetime import datetime
from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column
from .models import Base, Record

class RuntimeRun(Record, Base):
    __tablename__ = "runtime_runs"
    __table_args__ = (Index("ix_runtime_owner_history", "requested_by", "created_at", "id"),)
    requested_by: Mapped[str] = mapped_column(String(200))
    environment: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(30), default="RUNNING")
    outcome: Mapped[dict] = mapped_column(JSON, default=dict)

class RuntimeTrace(Record, Base):
    __tablename__ = "runtime_traces"
    run_id: Mapped[str] = mapped_column(ForeignKey("runtime_runs.id"), index=True)
    node: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))
    elapsed_ms: Mapped[int] = mapped_column(Integer)
    code: Mapped[str | None] = mapped_column(String(80), nullable=True)


class RuntimeControl(Base):
    __tablename__ = "runtime_controls"
    __table_args__ = (UniqueConstraint("actor", "operation", "key"), Index("ix_runtime_parent", "parent_id"),)
    run_id: Mapped[str] = mapped_column(ForeignKey("runtime_runs.id"),primary_key=True)
    actor: Mapped[str] = mapped_column(String(200))
    operation: Mapped[str] = mapped_column(String(30))
    key: Mapped[str] = mapped_column(String(200))
    body_hash: Mapped[str] = mapped_column(String(64))
    seed: Mapped[str] = mapped_column(String(36))
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    parent_id: Mapped[str | None] = mapped_column(String(36),nullable=True)
    result: Mapped[dict] = mapped_column(JSON,default=dict)
