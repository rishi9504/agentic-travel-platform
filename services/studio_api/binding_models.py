"""Immutable binding/context records, scoped to the existing agent boundary."""
from datetime import datetime
from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column
from .models import Base, Record


class EnvironmentBindingVersion(Record, Base):
    __tablename__ = "environment_binding_versions"
    __table_args__ = (UniqueConstraint("agent_id", "environment", "dependency", "number"),)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    environment: Mapped[str] = mapped_column(String(20))
    dependency: Mapped[str] = mapped_column(String(150))
    number: Mapped[int] = mapped_column(Integer)
    document: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    published_by: Mapped[str] = mapped_column(String(200))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BindingAttestation(Record, Base):
    __tablename__ = "binding_attestations"
    binding_id: Mapped[str] = mapped_column(ForeignKey("environment_binding_versions.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    source_reference: Mapped[str] = mapped_column(String(200))
    evidence_digest: Mapped[str] = mapped_column(String(71))
    binding_digest: Mapped[str] = mapped_column(String(64))
    issued_by: Mapped[str] = mapped_column(String(200))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BindingSetVersion(Record, Base):
    __tablename__ = "binding_set_versions"
    __table_args__ = (UniqueConstraint("agent_id", "environment", "name", "number"),)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    environment: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(100))
    number: Mapped[int] = mapped_column(Integer)
    binding_ids: Mapped[list] = mapped_column(JSON)
    required_capabilities: Mapped[list] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    published_by: Mapped[str] = mapped_column(String(200))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PlatformRelease(Record, Base):
    __tablename__ = "platform_releases"
    __table_args__ = (UniqueConstraint("component", "artifact_digest"),)
    component: Mapped[str] = mapped_column(String(20))
    artifact_digest: Mapped[str] = mapped_column(String(71))
    document: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    published_by: Mapped[str] = mapped_column(String(200))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EnvironmentSelectionRevision(Record, Base):
    __tablename__ = "environment_selection_revisions"
    __table_args__ = (UniqueConstraint("agent_id", "environment", "generation"),)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    environment: Mapped[str] = mapped_column(String(20))
    generation: Mapped[int] = mapped_column(Integer)
    binding_set_id: Mapped[str] = mapped_column(ForeignKey("binding_set_versions.id"))
    studio_release_id: Mapped[str] = mapped_column(ForeignKey("platform_releases.id"))
    runtime_release_id: Mapped[str] = mapped_column(ForeignKey("platform_releases.id"))
    enabled_capabilities: Mapped[list] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    selected_by: Mapped[str] = mapped_column(String(200))


class EnvironmentSelection(Base):
    __tablename__ = "environment_selections"
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), primary_key=True)
    environment: Mapped[str] = mapped_column(String(20), primary_key=True)
    generation: Mapped[int] = mapped_column(Integer)
    revision_id: Mapped[str] = mapped_column(ForeignKey("environment_selection_revisions.id"))


class BindingValidation(Record, Base):
    __tablename__ = "binding_validations"
    version_id: Mapped[str] = mapped_column(ForeignKey("agent_versions.id"), index=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("environment_selection_revisions.id"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(20))
    blockers: Mapped[list] = mapped_column(JSON)
    snapshot: Mapped[dict] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor: Mapped[str] = mapped_column(String(200))


class CertificationContextAssertion(Record, Base):
    __tablename__ = "certification_context_assertions"
    certificate_id: Mapped[str] = mapped_column(ForeignKey("certification_records.id"), index=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("agent_versions.id"), index=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("environment_selection_revisions.id"))
    validation_id: Mapped[str] = mapped_column(ForeignKey("binding_validations.id"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    evidence: Mapped[dict] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    issued_by: Mapped[str] = mapped_column(String(200))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

# Persist environment isolation and monotonic selection invariants in SQL too.
for _model in (EnvironmentBindingVersion, BindingSetVersion, EnvironmentSelectionRevision, EnvironmentSelection):
    _model.__table__.append_constraint(CheckConstraint("environment IN ('DEV','UAT','STAGING','PROD')", name="ck_" + _model.__tablename__ + "_environment"))
for _model in (EnvironmentSelectionRevision, EnvironmentSelection):
    _model.__table__.append_constraint(CheckConstraint("generation > 0", name="ck_" + _model.__tablename__ + "_generation"))
