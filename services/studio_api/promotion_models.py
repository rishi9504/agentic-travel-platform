"""Immutable policy evidence/history, with small explicit mutable projections."""
from datetime import datetime
from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column
from .models import Base, Record


class GovernanceLock(Base):
    __tablename__ = "governance_lock"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)


class PromotionReceipt(Record, Base):
    __tablename__ = "promotion_receipts"
    __table_args__ = (UniqueConstraint("actor", "operation", "key"),)
    actor: Mapped[str] = mapped_column(String(200))
    operation: Mapped[str] = mapped_column(String(50))
    key: Mapped[str] = mapped_column(String(200))
    fingerprint: Mapped[str] = mapped_column(String(64))
    result_id: Mapped[str] = mapped_column(String(36))


class PromotionPolicy(Record, Base):
    __tablename__ = "promotion_policies"
    name: Mapped[str] = mapped_column(String(200), unique=True)


class PromotionPolicyVersion(Record, Base):
    __tablename__ = "promotion_policy_versions"
    __table_args__ = (UniqueConstraint("policy_id", "number"),)
    policy_id: Mapped[str] = mapped_column(ForeignKey("promotion_policies.id"))
    number: Mapped[int] = mapped_column(Integer)
    document: Mapped[dict] = mapped_column(JSON)
    content_hash: Mapped[str] = mapped_column(String(64))
    published_by: Mapped[str] = mapped_column(String(200))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PolicyActivation(Base):
    __tablename__ = "policy_activations"
    selector: Mapped[str] = mapped_column(String(100), primary_key=True)
    policy_version_id: Mapped[str] = mapped_column(ForeignKey("promotion_policy_versions.id"))


class GovernedRisk(Base):
    __tablename__ = "governed_risks"
    version_id: Mapped[str] = mapped_column(ForeignKey("agent_versions.id"), primary_key=True)
    risk: Mapped[str] = mapped_column(String(20))
    target_digest: Mapped[str] = mapped_column(String(64))
    approved_by: Mapped[str] = mapped_column(String(200))
    __table_args__ = (CheckConstraint("risk IN ('LOW','MEDIUM','HIGH')", name="ck_governed_risk"),)


class PromotionBinding(Base):
    __tablename__ = "promotion_bindings"
    request_id: Mapped[str] = mapped_column(ForeignKey("promotion_requests.id"), primary_key=True)
    policy_version_id: Mapped[str | None] = mapped_column(ForeignKey("promotion_policy_versions.id"), nullable=True)
    risk: Mapped[str | None] = mapped_column(String(20), nullable=True)


class PolicyEvaluation(Record, Base):
    __tablename__ = "policy_evaluations"
    __table_args__ = (CheckConstraint("outcome IN ('PASS','FAIL','INCOMPLETE')", name="ck_policy_outcome"),
                     Index("ix_policy_evaluation_request", "request_id", "created_at"))
    request_id: Mapped[str] = mapped_column(ForeignKey("promotion_requests.id"))
    policy_version_id: Mapped[str | None] = mapped_column(ForeignKey("promotion_policy_versions.id"), nullable=True)
    actor: Mapped[str] = mapped_column(String(200))
    outcome: Mapped[str] = mapped_column(String(20))
    target_digest: Mapped[str] = mapped_column(String(64))
    fingerprint: Mapped[str] = mapped_column(String(64))
    evidence: Mapped[dict] = mapped_column(JSON)
    gates: Mapped[list] = mapped_column(JSON)
    hidden: Mapped[bool] = mapped_column(Boolean)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PolicyEvaluationEvent(Record, Base):
    __tablename__ = "policy_evaluation_events"
    __table_args__ = (UniqueConstraint("assessment_id", "kind"),
                     CheckConstraint("kind IN ('SUPERSEDED','INVALIDATED','EXPIRED')", name="ck_assessment_event_kind"),)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("policy_evaluations.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    actor: Mapped[str] = mapped_column(String(200))
    replacement_id: Mapped[str | None] = mapped_column(ForeignKey("policy_evaluations.id"), nullable=True)


class CertificationRecord(Record, Base):
    __tablename__ = "certification_records"
    request_id: Mapped[str] = mapped_column(ForeignKey("promotion_requests.id"), unique=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("agent_versions.id"), index=True)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("policy_evaluations.id"))
    issued_by: Mapped[str] = mapped_column(String(200))
    target_digest: Mapped[str] = mapped_column(String(64))
    fingerprint: Mapped[str] = mapped_column(String(64))
    scope: Mapped[dict] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CertificationEvent(Record, Base):
    __tablename__ = "certification_events"
    certificate_id: Mapped[str] = mapped_column(ForeignKey("certification_records.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    actor: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str] = mapped_column(String(4000))


class PromotionException(Record, Base):
    __tablename__ = "promotion_exceptions"
    assessment_id: Mapped[str] = mapped_column(ForeignKey("policy_evaluations.id"), index=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("promotion_requests.id"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    gate_ids: Mapped[list] = mapped_column(JSON)
    reason: Mapped[str] = mapped_column(String(4000))
    issued_by: Mapped[str] = mapped_column(String(200))
    approved_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CertificationAttempt(Record, Base):
    __tablename__ = "certification_attempts"
    __table_args__ = (UniqueConstraint("actor", "idempotency_key"),
                     Index("ix_certification_attempt_agent_time", "agent_id", "created_at"))
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"))
    version_id: Mapped[str] = mapped_column(ForeignKey("agent_versions.id"))
    actor: Mapped[str] = mapped_column(String(200))
    idempotency_key: Mapped[str] = mapped_column(String(200))
    fingerprint: Mapped[str] = mapped_column(String(64))
    run_id: Mapped[str] = mapped_column(ForeignKey("evaluation_runs.id"), unique=True)


class CertificationLimit(Base):
    __tablename__ = "certification_limits"
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer, default=3)
    window_seconds: Mapped[int] = mapped_column(Integer, default=86400)
    __table_args__ = (CheckConstraint("attempts > 0 AND attempts <= 100 AND window_seconds >= 3600", name="ck_certification_limit"),)
