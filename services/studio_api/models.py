from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint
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
    release_id: Mapped[str | None] = mapped_column(ForeignKey("environment_releases.id"), nullable=True)
    verification: Mapped[str] = mapped_column(String(30), default="LEGACY_UNVERIFIED", server_default="LEGACY_UNVERIFIED")


class EvaluationDataset(Record, Base):
    __tablename__ = "evaluation_datasets"
    __table_args__ = (
        CheckConstraint("purpose IN ('DEVELOPMENT','REGRESSION','HOLDOUT','CERTIFICATION')", name="ck_eval_dataset_purpose"),
        CheckConstraint("visibility IN ('VISIBLE','HIDDEN')", name="ck_eval_dataset_visibility"),
    )
    name: Mapped[str] = mapped_column(String(200), unique=True)
    description: Mapped[str] = mapped_column(String, default="")
    purpose: Mapped[str] = mapped_column(String(30))
    visibility: Mapped[str] = mapped_column(String(20))
    created_by: Mapped[str] = mapped_column(String(200))


class DatasetVersion(Record, Base):
    __tablename__ = "dataset_versions"
    __table_args__ = (UniqueConstraint("dataset_id", "number"), CheckConstraint("status IN ('DRAFT','PUBLISHED')", name="ck_dataset_version_status"))
    dataset_id: Mapped[str] = mapped_column(ForeignKey("evaluation_datasets.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT")
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    case_count: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str] = mapped_column(String(200))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvaluationCase(Record, Base):
    __tablename__ = "evaluation_cases"
    __table_args__ = (UniqueConstraint("dataset_version_id", "ordinal"), UniqueConstraint("dataset_version_id", "case_key"))
    dataset_version_id: Mapped[str] = mapped_column(ForeignKey("dataset_versions.id"), index=True)
    case_key: Mapped[str] = mapped_column(String(200))
    ordinal: Mapped[int] = mapped_column(Integer)
    input: Mapped[dict] = mapped_column(JSON)
    reference: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    case_metadata: Mapped[dict] = mapped_column(JSON, default=dict)


class EvaluatorDefinition(Record, Base):
    __tablename__ = "evaluator_definitions"
    name: Mapped[str] = mapped_column(String(200), unique=True)
    description: Mapped[str] = mapped_column(String, default="")
    created_by: Mapped[str] = mapped_column(String(200))


class EvaluatorVersion(Record, Base):
    __tablename__ = "evaluator_versions"
    __table_args__ = (UniqueConstraint("evaluator_id", "number"),
        CheckConstraint("family IN ('DETERMINISTIC','LLM_JUDGE','TRAJECTORY','SAFETY','RUN_AGGREGATE')", name="ck_evaluator_family"),
        CheckConstraint("visibility IN ('VISIBLE','HIDDEN')", name="ck_evaluator_visibility"))
    evaluator_id: Mapped[str] = mapped_column(ForeignKey("evaluator_definitions.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    metric_key: Mapped[str] = mapped_column(String(100))
    family: Mapped[str] = mapped_column(String(40))
    configuration: Mapped[dict] = mapped_column(JSON)
    requires_reference: Mapped[bool] = mapped_column(Boolean, default=False)
    visibility: Mapped[str] = mapped_column(String(20))
    severity: Mapped[str] = mapped_column(String(20))
    adapter_key: Mapped[str] = mapped_column(String(100))
    content_hash: Mapped[str] = mapped_column(String(64))
    created_by: Mapped[str] = mapped_column(String(200))


class EvaluationSuite(Record, Base):
    __tablename__ = "evaluation_suites"
    name: Mapped[str] = mapped_column(String(200), unique=True)
    description: Mapped[str] = mapped_column(String, default="")
    created_by: Mapped[str] = mapped_column(String(200))


class EvaluationSuiteVersion(Record, Base):
    __tablename__ = "evaluation_suite_versions"
    __table_args__ = (UniqueConstraint("suite_id", "number"), CheckConstraint("visibility IN ('VISIBLE','HIDDEN')", name="ck_suite_visibility"))
    suite_id: Mapped[str] = mapped_column(ForeignKey("evaluation_suites.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    aggregation: Mapped[dict] = mapped_column(JSON)
    visibility: Mapped[str] = mapped_column(String(20))
    content_hash: Mapped[str] = mapped_column(String(64))
    created_by: Mapped[str] = mapped_column(String(200))


class SuiteEvaluator(Record, Base):
    __tablename__ = "suite_evaluators"
    __table_args__ = (UniqueConstraint("suite_version_id", "ordinal"), UniqueConstraint("suite_version_id", "evaluator_version_id"))
    suite_version_id: Mapped[str] = mapped_column(ForeignKey("evaluation_suite_versions.id"), index=True)
    evaluator_version_id: Mapped[str] = mapped_column(ForeignKey("evaluator_versions.id"))
    ordinal: Mapped[int] = mapped_column(Integer)


class EvaluationRun(Record, Base):
    __tablename__ = "evaluation_runs"
    __table_args__ = (UniqueConstraint("submitted_by", "idempotency_key", name="uq_evaluation_submission"),
        CheckConstraint("state IN ('MATERIALIZING','QUEUED','RUNNING','CANCELLING','COMPLETED','PARTIAL','FAILED','CANCELLED')", name="ck_evaluation_run_state"),
        CheckConstraint("classification IN ('VISIBLE','HIDDEN')", name="ck_evaluation_run_classification"),
        Index("ix_evaluation_runs_scheduler", "state", "last_dispatched_at", "created_at"))
    target_type: Mapped[str] = mapped_column(String(30))
    target_version_id: Mapped[str] = mapped_column(ForeignKey("agent_versions.id"), index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    dataset_version_id: Mapped[str] = mapped_column(ForeignKey("dataset_versions.id"))
    suite_version_id: Mapped[str] = mapped_column(ForeignKey("evaluation_suite_versions.id"))
    baseline_run_id: Mapped[str | None] = mapped_column(ForeignKey("evaluation_runs.id"), nullable=True)
    state: Mapped[str] = mapped_column(String(20), default="QUEUED", index=True)
    execution_policy: Mapped[dict] = mapped_column(JSON)
    max_concurrency: Mapped[int] = mapped_column(Integer, default=4)
    invocation_adapter_key: Mapped[str] = mapped_column(String(100))
    invocation_configuration: Mapped[dict] = mapped_column(JSON)
    context_revision_id: Mapped[str | None] = mapped_column(ForeignKey("environment_selection_revisions.id"), nullable=True)
    binding_context: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    snapshot_hash: Mapped[str] = mapped_column(String(64))
    target_digest: Mapped[str] = mapped_column(String(64), default="")
    evidence_revision: Mapped[int] = mapped_column(Integer, default=0)
    submitted_by: Mapped[str] = mapped_column(String(200))
    idempotency_key: Mapped[str] = mapped_column(String(200))
    request_fingerprint: Mapped[str] = mapped_column(String(64), default="")
    classification: Mapped[str] = mapped_column(String(20))
    total_cases: Mapped[int] = mapped_column(Integer)
    materialized_cases: Mapped[int] = mapped_column(Integer, default=0)
    materialization_cursor: Mapped[int] = mapped_column(Integer, default=0)
    materialization_token: Mapped[str | None] = mapped_column(String(200), nullable=True)
    materialization_owner: Mapped[str | None] = mapped_column(String(200), nullable=True)
    materialization_fence: Mapped[int] = mapped_column(Integer, default=0)
    materialization_lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    materialization_error: Mapped[str | None] = mapped_column(String, nullable=True)
    completed_cases: Mapped[int] = mapped_column(Integer, default=0)
    failed_cases: Mapped[int] = mapped_column(Integer, default=0)
    cancelled_cases: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    model_calls: Mapped[int] = mapped_column(Integer, default=0)
    tool_calls: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost: Mapped[Decimal] = mapped_column(Numeric(20, 8), default=Decimal("0"))
    last_dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    next_reconcile_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CaseExecution(Record, Base):
    __tablename__ = "case_executions"
    __table_args__ = (UniqueConstraint("run_id", "case_id"),
        CheckConstraint("state IN ('PENDING','CLAIMED','RUNNING','RETRYABLE_FAILURE','TERMINAL_FAILURE','COMPLETED','CANCELLED')", name="ck_case_execution_state"),
        CheckConstraint("error_category IS NULL OR error_category IN ('TARGET_FAILURE','EVALUATOR_FAILURE','INFRASTRUCTURE_FAILURE','TIMEOUT','RATE_LIMIT','AUTHENTICATION_FAILURE','INVALID_OUTPUT','POLICY_FAILURE','DEADLINE_EXCEEDED','BUDGET_EXCEEDED','CANCELLED')", name="ck_case_failure_category"),
        Index("ix_case_executions_claim", "run_id", "state", "not_before", "ordinal"),
        Index("ix_case_executions_repair", "run_id", "state", "lease_expires_at"))
    run_id: Mapped[str] = mapped_column(ForeignKey("evaluation_runs.id"), index=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("evaluation_cases.id"))
    ordinal: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    lease_owner: Mapped[str | None] = mapped_column(String(200), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    not_before: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    fencing_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    logical_invocation_id: Mapped[str] = mapped_column(String(64), default="")
    execution_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    accounting_applied: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    model_calls: Mapped[int] = mapped_column(Integer, default=0)
    tool_calls: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost: Mapped[Decimal] = mapped_column(Numeric(20, 8), default=Decimal("0"))
    currency: Mapped[str | None] = mapped_column(String(30), nullable=True)
    error_category: Mapped[str | None] = mapped_column(String(40), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExecutionAttempt(Record, Base):
    __tablename__ = "execution_attempts"
    __table_args__ = (UniqueConstraint("case_execution_id", "number"),)
    case_execution_id: Mapped[str] = mapped_column(ForeignKey("case_executions.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    phase: Mapped[str] = mapped_column(String(20))
    state: Mapped[str] = mapped_column(String(20))
    worker_id: Mapped[str] = mapped_column(String(200))
    fencing_token: Mapped[str] = mapped_column(String(36))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_category: Mapped[str | None] = mapped_column(String(40), nullable=True)
    retryable: Mapped[bool] = mapped_column(Boolean, default=False)
    error_message: Mapped[str | None] = mapped_column(String, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvaluationResult(Record, Base):
    __tablename__ = "evaluation_results"
    __table_args__ = (UniqueConstraint("case_execution_id", "evaluator_version_id"),)
    case_execution_id: Mapped[str] = mapped_column(ForeignKey("case_executions.id"), index=True)
    evaluator_version_id: Mapped[str] = mapped_column(ForeignKey("evaluator_versions.id"))
    metric_key: Mapped[str] = mapped_column(String(100))
    score: Mapped[float] = mapped_column(Float)
    passed: Mapped[bool] = mapped_column(Boolean)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    visibility: Mapped[str] = mapped_column(String(20))
    provenance: Mapped[dict] = mapped_column(JSON)


class RunMetric(Record, Base):
    __tablename__ = "run_metrics"
    __table_args__ = (UniqueConstraint("run_id", "metric_key"),)
    run_id: Mapped[str] = mapped_column(ForeignKey("evaluation_runs.id"), index=True)
    metric_key: Mapped[str] = mapped_column(String(100))
    value: Mapped[float] = mapped_column(Float)
    decimal_value: Mapped[Decimal | None] = mapped_column(Numeric(20, 8), nullable=True)
    sample_count: Mapped[int] = mapped_column(Integer)
    aggregation: Mapped[str] = mapped_column(String(30))
    unit: Mapped[str | None] = mapped_column(String(30), nullable=True)
    provenance: Mapped[dict] = mapped_column(JSON)


class EvaluationArtifact(Record, Base):
    __tablename__ = "evaluation_artifacts"
    run_id: Mapped[str] = mapped_column(ForeignKey("evaluation_runs.id"), index=True)
    case_execution_id: Mapped[str | None] = mapped_column(ForeignKey("case_executions.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(40))
    store_key: Mapped[str] = mapped_column(String(300), unique=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    media_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    visibility: Mapped[str] = mapped_column(String(20))


class QualityObservation(Record, Base):
    __tablename__ = "quality_observations"
    __table_args__ = (UniqueConstraint("run_id", "metric_key"),)
    run_id: Mapped[str] = mapped_column(ForeignKey("evaluation_runs.id"), index=True)
    target_version_id: Mapped[str] = mapped_column(ForeignKey("agent_versions.id"), index=True)
    dataset_version_id: Mapped[str] = mapped_column(ForeignKey("dataset_versions.id"))
    suite_version_id: Mapped[str] = mapped_column(ForeignKey("evaluation_suite_versions.id"))
    metric_key: Mapped[str] = mapped_column(String(100))
    value: Mapped[float] = mapped_column(Float)
    decimal_value: Mapped[Decimal | None] = mapped_column(Numeric(20, 8), nullable=True)
    sample_count: Mapped[int] = mapped_column(Integer)
    context: Mapped[str] = mapped_column(String(30), default="OFFLINE")
    provenance: Mapped[dict] = mapped_column(JSON)


class EvaluationExecutionGrant(Record, Base):
    __tablename__ = "evaluation_execution_grants"
    __table_args__ = (UniqueConstraint("run_id"), CheckConstraint("operation = 'EVALUATE'", name="ck_execution_grant_operation"))
    run_id: Mapped[str] = mapped_column(ForeignKey("evaluation_runs.id"), index=True)
    target_version_id: Mapped[str] = mapped_column(ForeignKey("agent_versions.id"))
    environment: Mapped[str] = mapped_column(String(30), default="EVALUATION")
    operation: Mapped[str] = mapped_column(String(30), default="EVALUATE")
    issuer: Mapped[str] = mapped_column(String(200))
    service_principal: Mapped[str] = mapped_column(String(200), default="evaluation-worker")
    policy_version: Mapped[str] = mapped_column(String(30), default="evaluation-grant-v1")
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    revocation_reason: Mapped[str | None] = mapped_column(String, nullable=True)

# Register promotion metadata after the shared base models.
from . import promotion_models  # noqa: E402,F401

from . import binding_models  # noqa: E402,F401

from . import release_models  # noqa: E402,F401

from .runtime_models import RuntimeRun, RuntimeTrace, RuntimeControl  # noqa: E402,F401
