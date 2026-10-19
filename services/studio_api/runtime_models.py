"""Minimal durable structured runtime observations, never raw conversation logs."""
from sqlalchemy import JSON, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from .models import Base, Record

class RuntimeRun(Record, Base):
    __tablename__ = "runtime_runs"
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
