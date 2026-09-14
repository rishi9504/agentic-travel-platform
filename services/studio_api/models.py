from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint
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
    __table_args__ = (
        UniqueConstraint("agent_id", "number"),
        CheckConstraint("content_format IN ('LEGACY_CONFIGURATION','AGENT_MANIFEST')", name="ck_version_content_format"),
    )
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"))
    number: Mapped[int] = mapped_column(Integer)
    configuration: Mapped[dict] = mapped_column(JSON)
    content_format: Mapped[str] = mapped_column(String(30), default="LEGACY_CONFIGURATION")
    state: Mapped[str] = mapped_column(String(30), default="DRAFT")
    frozen: Mapped[bool] = mapped_column(Boolean, default=False)


class PromotionRequest(Record, Base):
    __tablename__ = "promotion_requests"
    version_id: Mapped[str] = mapped_column(ForeignKey("agent_versions.id"))
    source: Mapped[str] = mapped_column(String(30))
    target: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(30), default="PENDING")
    requested_by: Mapped[str] = mapped_column(String(200))
    owner_identities: Mapped[list] = mapped_column(JSON, default=list)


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
    scope_type: Mapped[str] = mapped_column(String(30), default="platform")
    scope_id: Mapped[str] = mapped_column(String(36), default="*", index=True)


class RoleAssignment(Record, Base):
    __tablename__ = "role_assignments"
    __table_args__ = (
        UniqueConstraint("subject", "role", "scope_type", "scope_id", name="uq_role_assignment"),
        CheckConstraint("role IN ('SUPER_ADMIN','AGENT_OWNER','BUILDER','EVALUATOR','AUTHENTICATED_USER','AUDITOR')", name="ck_role_name"),
        CheckConstraint("length(trim(subject)) > 0", name="ck_role_subject"),
        CheckConstraint("(scope_type = 'platform' AND scope_id = '*' AND agent_id IS NULL) OR (scope_type = 'agent' AND agent_id IS NOT NULL AND scope_id = agent_id)", name="ck_role_scope"),
        CheckConstraint("role != 'SUPER_ADMIN' OR scope_type = 'platform'", name="ck_super_admin_scope"),
    )
    subject: Mapped[str] = mapped_column(String(200), index=True)
    role: Mapped[str] = mapped_column(String(30))
    scope_type: Mapped[str] = mapped_column(String(30))
    scope_id: Mapped[str] = mapped_column(String(36))
    agent_id: Mapped[str | None] = mapped_column(ForeignKey("agents.id"))


class AuthorizationBootstrap(Base):
    __tablename__ = "authorization_bootstrap"
    __table_args__ = (CheckConstraint("id = 1", name="ck_bootstrap_singleton"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PromotionReview(Record, Base):
    __tablename__ = "promotion_reviews"
    __table_args__ = (
        CheckConstraint("stage IN ('EVALUATION','SECURITY','PLATFORM','COMPLIANCE')", name="ck_review_stage"),
        CheckConstraint("outcome IN ('APPROVED','REJECTED','ABSTAINED')", name="ck_review_outcome"),
    )
    request_id: Mapped[str] = mapped_column(ForeignKey("promotion_requests.id"), index=True)
    stage: Mapped[str] = mapped_column(String(30))
    actor: Mapped[str] = mapped_column(String(200))
    outcome: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str] = mapped_column(String)


class AgentManifestRecord(Base):
    __tablename__ = "agent_manifests"
    version_id: Mapped[str] = mapped_column(ForeignKey("agent_versions.id"), primary_key=True)
    manifest_schema_version: Mapped[int] = mapped_column(Integer)
    document: Mapped[dict] = mapped_column(JSON)


class CapabilityRegistryEntry(Record, Base):
    __tablename__ = "capability_registry_entries"
    __table_args__ = (
        UniqueConstraint("environment", "capability_key", "active_slot", name="uq_active_registry_capability"),
        UniqueConstraint("environment", "capability_key", "version_id", name="uq_registry_publication"),
        CheckConstraint("environment IN ('DEV','UAT','STAGING','PROD')", name="ck_registry_environment"),
        CheckConstraint("provider_type IN ('agent','tool','workflow')", name="ck_registry_provider_type"),
        CheckConstraint("status IN ('ACTIVE','SUPERSEDED','UNPUBLISHED','DEPRECATED')", name="ck_registry_status"),
        CheckConstraint("(status = 'ACTIVE' AND active_slot = 'ACTIVE') OR (status != 'ACTIVE' AND active_slot IS NULL)", name="ck_registry_active_slot"),
    )
    environment: Mapped[str] = mapped_column(String(20), index=True)
    capability_key: Mapped[str] = mapped_column(String(100), index=True)
    provider_type: Mapped[str] = mapped_column(String(30), default="agent")
    provider_id: Mapped[str] = mapped_column(String(36), index=True)
    provider_version: Mapped[int] = mapped_column(Integer)
    version_id: Mapped[str] = mapped_column(ForeignKey("agent_versions.id"), index=True)
    input_schema_ref: Mapped[str] = mapped_column(String(250))
    output_schema_ref: Mapped[str] = mapped_column(String(250))
    routing_metadata: Mapped[dict] = mapped_column(JSON)
    quality_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    health_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE")
    active_slot: Mapped[str | None] = mapped_column(String(10), default="ACTIVE", nullable=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    superseded_by_id: Mapped[str | None] = mapped_column(ForeignKey("capability_registry_entries.id"), nullable=True)
