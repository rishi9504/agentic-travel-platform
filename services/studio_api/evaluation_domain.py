"""Evaluation resource lifecycle, immutable provenance, submission, and visibility policy."""
import hashlib
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from . import authorization as auth, domain
from .errors import DomainError
from .evaluation_adapters import EVALUATOR_ADAPTERS, TARGET_INVOKERS
from .models import (
    Agent, AgentManifestRecord, AgentVersion, CaseExecution, DatasetVersion, EvaluationCase,
    EvaluationDataset, EvaluationRun, EvaluationSuite, EvaluationSuiteVersion,
    EvaluationExecutionGrant, EvaluatorDefinition, EvaluatorVersion, RunMetric, SuiteEvaluator,
)

PURPOSES = {"DEVELOPMENT", "REGRESSION", "HOLDOUT", "CERTIFICATION"}
VISIBILITIES = {"VISIBLE", "HIDDEN"}
FAMILIES = {"DETERMINISTIC", "LLM_JUDGE", "TRAJECTORY", "SAFETY", "RUN_AGGREGATE"}
SEVERITIES = {"INFO", "WARNING", "CRITICAL"}
RUN_TRANSITIONS = {
    "MATERIALIZING": {"QUEUED", "FAILED", "CANCELLING", "CANCELLED"},
    "QUEUED": {"RUNNING", "PARTIAL", "FAILED", "CANCELLING", "CANCELLED"},
    "RUNNING": {"COMPLETED", "PARTIAL", "FAILED", "CANCELLING"},
    "CANCELLING": {"CANCELLED"},
    "COMPLETED": set(), "PARTIAL": set(), "FAILED": set(), "CANCELLED": set(),
}
CASE_TRANSITIONS = {
    "PENDING": {"CLAIMED", "TERMINAL_FAILURE", "CANCELLED"}, "CLAIMED": {"RUNNING", "PENDING", "CANCELLED"},
    "RUNNING": {"COMPLETED", "RETRYABLE_FAILURE", "TERMINAL_FAILURE", "CANCELLED"},
    "RETRYABLE_FAILURE": {"PENDING", "TERMINAL_FAILURE", "CANCELLED"},
    "COMPLETED": set(), "TERMINAL_FAILURE": set(), "CANCELLED": set(),
}
DEFAULT_POLICY = {"max_concurrency": 4, "case_timeout_seconds": 30, "evaluator_timeout_seconds": 30,
                  "run_timeout_seconds": 3600, "max_target_retries": 2, "max_evaluator_retries": 2,
                  "backoff_seconds": 0, "max_backoff_seconds": 60, "materialization_batch_size": 100,
                  "max_cases": 10000, "max_tokens": 1000000, "max_cost_microunits": 100000000, "seed": 0}


def canonical_hash(value) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(payload).hexdigest()


def transition_run(run, target):
    if target not in RUN_TRANSITIONS.get(run.state, set()):
        raise DomainError(f"Invalid evaluation run transition: {run.state} -> {target}")
    run.state = target


def transition_case(case, target):
    if target not in CASE_TRANSITIONS.get(case.state, set()):
        raise DomainError(f"Invalid case execution transition: {case.state} -> {target}")
    case.state = target


def _asset_permission(visibility):
    return "evaluation.assets.hidden.manage" if visibility == "HIDDEN" else "evaluation.assets.visible.manage"


def can_read_hidden(db, actor):
    return "evaluation.hidden.detail.read" in auth.permissions(db, actor)


def create_dataset(db, actor, name, description, purpose, visibility):
    if purpose not in PURPOSES or visibility not in VISIBILITIES:
        raise DomainError("Invalid dataset purpose or visibility", 422)
    if purpose in {"HOLDOUT", "CERTIFICATION"} and visibility != "HIDDEN":
        raise DomainError("Holdout and certification datasets must be hidden", 422)
    auth.require(db, actor, _asset_permission(visibility))
    obj = EvaluationDataset(name=name, description=description, purpose=purpose, visibility=visibility, created_by=actor.name)
    db.add(obj); domain.audit(db, actor, "evaluation.dataset.created", obj, classification=visibility)
    return obj


def create_dataset_version(db, actor, dataset_id):
    dataset = domain.get(db, EvaluationDataset, dataset_id)
    auth.require(db, actor, _asset_permission(dataset.visibility))
    number = db.scalar(select(func.coalesce(func.max(DatasetVersion.number), 0)).where(DatasetVersion.dataset_id == dataset.id)) + 1
    obj = DatasetVersion(dataset_id=dataset.id, number=number, created_by=actor.name)
    db.add(obj); domain.audit(db, actor, "evaluation.dataset_version.created", obj, classification=dataset.visibility)
    return obj


def add_case(db, actor, version_id, case_key, case_input, reference, metadata):
    version = domain.get(db, DatasetVersion, version_id)
    dataset = db.get(EvaluationDataset, version.dataset_id)
    auth.require(db, actor, _asset_permission(dataset.visibility))
    if version.status != "DRAFT": raise DomainError("Published dataset versions are immutable")
    ordinal = db.scalar(select(func.coalesce(func.max(EvaluationCase.ordinal), 0)).where(EvaluationCase.dataset_version_id == version.id)) + 1
    obj = EvaluationCase(dataset_version_id=version.id, case_key=case_key, ordinal=ordinal, input=case_input, reference=reference, case_metadata=metadata)
    db.add(obj); version.case_count = ordinal
    return obj


def publish_dataset_version(db, actor, version_id):
    version = domain.get(db, DatasetVersion, version_id)
    dataset = db.get(EvaluationDataset, version.dataset_id)
    auth.require(db, actor, _asset_permission(dataset.visibility))
    if version.status == "PUBLISHED": return version
    cases = db.scalars(select(EvaluationCase).where(EvaluationCase.dataset_version_id == version.id).order_by(EvaluationCase.ordinal)).all()
    if not cases: raise DomainError("A dataset version requires at least one case", 422)
    version.content_hash = canonical_hash([{"key": c.case_key, "ordinal": c.ordinal, "input": c.input, "reference": c.reference, "metadata": c.case_metadata} for c in cases])
    version.case_count, version.status, version.published_at = len(cases), "PUBLISHED", datetime.now(timezone.utc)
    domain.audit(db, actor, "evaluation.dataset_version.published", version, classification=dataset.visibility, content_hash=version.content_hash)
    return version


def create_evaluator(db, actor, name, description):
    auth.require(db, actor, "evaluation.assets.visible.manage")
    obj = EvaluatorDefinition(name=name, description=description, created_by=actor.name)
    db.add(obj); domain.audit(db, actor, "evaluation.evaluator.created", obj)
    return obj


def create_evaluator_version(db, actor, evaluator_id, metric_key, family, configuration, requires_reference, visibility, severity, adapter_key):
    evaluator = domain.get(db, EvaluatorDefinition, evaluator_id)
    from .evaluator_metadata import validate
    validate(adapter_key,family,configuration)
    if family not in FAMILIES or visibility not in VISIBILITIES or severity not in SEVERITIES or adapter_key not in EVALUATOR_ADAPTERS:
        raise DomainError("Invalid or untrusted evaluator configuration", 422)
    if family == "RUN_AGGREGATE": raise DomainError("Run-level evaluators are not supported yet", 422)
    auth.require(db, actor, _asset_permission(visibility))
    number = db.scalar(select(func.coalesce(func.max(EvaluatorVersion.number), 0)).where(EvaluatorVersion.evaluator_id == evaluator.id)) + 1
    content = {"metric_key": metric_key, "family": family, "configuration": configuration, "requires_reference": requires_reference,
               "visibility": visibility, "severity": severity, "adapter_key": adapter_key}
    obj = EvaluatorVersion(evaluator_id=evaluator.id, number=number, created_by=actor.name, content_hash=canonical_hash(content), **content)
    db.add(obj); domain.audit(db, actor, "evaluation.evaluator_version.published", obj, classification=visibility, content_hash=obj.content_hash)
    return obj


def create_suite(db, actor, name, description):
    auth.require(db, actor, "evaluation.assets.visible.manage")
    obj = EvaluationSuite(name=name, description=description, created_by=actor.name)
    db.add(obj); domain.audit(db, actor, "evaluation.suite.created", obj)
    return obj


def create_suite_version(db, actor, suite_id, evaluator_version_ids, aggregation):
    suite = domain.get(db, EvaluationSuite, suite_id)
    if not evaluator_version_ids or len(set(evaluator_version_ids)) != len(evaluator_version_ids):
        raise DomainError("A suite requires unique evaluator versions", 422)
    aggregation = aggregation or {"method": "mean", "missing": "exclude_and_report"}
    if aggregation != {"method": "mean", "missing": "exclude_and_report"}:
        raise DomainError("Only mean aggregation with exclude_and_report missing values is supported", 422)
    evaluators = [domain.get(db, EvaluatorVersion, id) for id in evaluator_version_ids]
    visibility = "HIDDEN" if any(item.visibility == "HIDDEN" for item in evaluators) else "VISIBLE"
    auth.require(db, actor, _asset_permission(visibility))
    number = db.scalar(select(func.coalesce(func.max(EvaluationSuiteVersion.number), 0)).where(EvaluationSuiteVersion.suite_id == suite.id)) + 1
    content = {"evaluators": evaluator_version_ids, "aggregation": aggregation, "visibility": visibility}
    obj = EvaluationSuiteVersion(suite_id=suite.id, number=number, aggregation=aggregation, visibility=visibility,
                                 content_hash=canonical_hash(content), created_by=actor.name)
    db.add(obj); db.flush()
    for ordinal, evaluator_id in enumerate(evaluator_version_ids, 1):
        db.add(SuiteEvaluator(suite_version_id=obj.id, evaluator_version_id=evaluator_id, ordinal=ordinal))
    domain.audit(db, actor, "evaluation.suite_version.published", obj, classification=visibility, content_hash=obj.content_hash)
    return obj


def _validated_policy(policy):
    result = {**DEFAULT_POLICY, **(policy or {})}
    integer_limits = {"max_concurrency": (1, 32), "case_timeout_seconds": (1, 3600), "evaluator_timeout_seconds": (1, 3600),
        "run_timeout_seconds": (1, 86400), "max_target_retries": (0, 10), "max_evaluator_retries": (0, 10),
        "backoff_seconds": (0, 300), "max_backoff_seconds": (1, 3600), "materialization_batch_size": (1, 1000),
        "max_cases": (1, 1000000), "max_tokens": (1, 1000000000), "max_cost_microunits": (1, 1000000000000), "seed": (0, 2**31 - 1)}
    if set(result) != set(DEFAULT_POLICY) or any(not isinstance(result[k], int) or not lo <= result[k] <= hi for k, (lo, hi) in integer_limits.items()):
        raise DomainError("Invalid execution policy", 422)
    return result


def submit_run(db, actor, target_version_id, dataset_version_id, suite_version_id, idempotency_key,
               execution_policy=None, baseline_run_id=None, invocation_adapter_key="fake.agent_version.v1", invocation_configuration=None, context_revision_id=None):
    from . import promotion_domain as promotion
    from .promotion_models import CertificationAttempt
    promotion.lock_governance(db)
    target = domain.get(db, AgentVersion, target_version_id)
    agent = db.get(Agent, target.agent_id)
    if not target.frozen or agent.archived: raise DomainError("Evaluation requires an exact immutable, active AgentVersion")
    dataset_version = domain.get(db, DatasetVersion, dataset_version_id)
    dataset = db.get(EvaluationDataset, dataset_version.dataset_id)
    suite_version = domain.get(db, EvaluationSuiteVersion, suite_version_id)
    if dataset_version.status != "PUBLISHED": raise DomainError("Evaluation requires a published immutable DatasetVersion")
    classification = "HIDDEN" if dataset.visibility == "HIDDEN" or suite_version.visibility == "HIDDEN" else "VISIBLE"
    auth.require(db, actor, "evaluation.certification.run" if classification == "HIDDEN" else "evaluation.visible.run", target.agent_id)
    if invocation_adapter_key not in TARGET_INVOKERS: raise DomainError("Untrusted target invocation adapter", 422)
    if baseline_run_id:
        baseline = domain.get(db, EvaluationRun, baseline_run_id)
        auth.require(db, actor, "evaluation.summary.read", baseline.agent_id)
        if baseline.dataset_version_id != dataset_version.id or baseline.suite_version_id != suite_version.id or baseline.state not in {"COMPLETED", "PARTIAL"}:
            raise DomainError("Baseline run is not compatible")
    policy, invocation_configuration = _validated_policy(execution_policy), invocation_configuration or {"fixture": "deterministic-v1"}
    if dataset_version.case_count > policy["max_cases"]: raise DomainError("Dataset exceeds the run case budget", 422)
    manifest = db.get(AgentManifestRecord, target.id)
    target_hash = canonical_hash({"id": target.id, "number": target.number,
                                  "content": manifest.document if manifest else target.configuration})
    snapshot = {"target": {"type": "AGENT_VERSION", "id": target.id, "content_hash": target_hash},
                "dataset_version": {"id": dataset_version.id, "content_hash": dataset_version.content_hash},
                "suite_version": {"id": suite_version.id, "content_hash": suite_version.content_hash},
                "execution_policy": policy, "invocation": {"adapter_key": invocation_adapter_key, "configuration": invocation_configuration}}
    binding_context = None
    if context_revision_id:
        from . import binding_domain
        context = binding_domain.resolve(db, target, context_revision_id, require_current=False)
        if not context["eligible"]: raise DomainError("BINDING_CONTEXT_INELIGIBLE")
        binding_context = {**context["snapshot"], "fingerprint": context["fingerprint"], "expires_at": context["expires_at"].isoformat()}
        snapshot["binding_context_fingerprint"] = context["fingerprint"]
        snapshot["context_revision_id"] = context_revision_id
    request_fingerprint = canonical_hash({**snapshot, "baseline_run_id": baseline_run_id})
    existing = db.scalar(select(EvaluationRun).where(EvaluationRun.submitted_by == actor.name, EvaluationRun.idempotency_key == idempotency_key))
    if existing:
        auth.require(db, actor, "evaluation.summary.read", existing.agent_id)
        if existing.request_fingerprint != request_fingerprint:
            raise DomainError("Idempotency key was already used for a different evaluation request")
        return existing
    if classification == "HIDDEN":
        promotion.reserve_hidden_attempt(db, actor, target, idempotency_key, request_fingerprint)
    now = datetime.now(timezone.utc)
    run = EvaluationRun(target_type="AGENT_VERSION", target_version_id=target.id, agent_id=target.agent_id,
        dataset_version_id=dataset_version.id, suite_version_id=suite_version.id, baseline_run_id=baseline_run_id,
        execution_policy=policy, max_concurrency=policy["max_concurrency"],
        invocation_adapter_key=invocation_adapter_key, invocation_configuration=invocation_configuration,
        context_revision_id=context_revision_id, binding_context=binding_context,
        snapshot_hash=canonical_hash(snapshot), target_digest=promotion.target_digest(db, target),
        submitted_by=actor.name, idempotency_key=idempotency_key,
        request_fingerprint=request_fingerprint, classification=classification, total_cases=dataset_version.case_count,
        state="MATERIALIZING", deadline_at=now + timedelta(seconds=policy["run_timeout_seconds"]),
        next_reconcile_at=now)
    try:
        with db.begin_nested():
            db.add(run); db.flush()
    except IntegrityError:
        existing = db.scalar(select(EvaluationRun).where(EvaluationRun.submitted_by == actor.name, EvaluationRun.idempotency_key == idempotency_key))
        if not existing or existing.request_fingerprint != request_fingerprint:
            raise DomainError("Idempotency key was already used for a different evaluation request")
        auth.require(db, actor, "evaluation.summary.read", existing.agent_id)
        return existing
    db.add(EvaluationExecutionGrant(run_id=run.id, target_version_id=target.id, issuer=actor.name, deadline_at=run.deadline_at))
    if classification == "HIDDEN":
        db.add(CertificationAttempt(agent_id=target.agent_id, version_id=target.id, actor=actor.name,
            idempotency_key=idempotency_key, fingerprint=request_fingerprint, run_id=run.id))
    action = "evaluation.certification.submitted" if classification == "HIDDEN" else "evaluation.run.submitted"
    domain.audit(db, actor, action, run, agent_id=target.agent_id, classification=classification)
    return run


def cancel_run(db, actor, run_id):
    run = domain.get(db, EvaluationRun, run_id)
    auth.require(db, actor, "evaluation.run.cancel", run.agent_id)
    if run.state in {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}: raise DomainError("Terminal evaluation runs are immutable")
    if run.state != "CANCELLING": transition_run(run, "CANCELLING")
    run.cancellation_requested = True
    run.next_reconcile_at = datetime.now(timezone.utc)
    cancelled = db.execute(update(CaseExecution).where(
        CaseExecution.run_id == run.id, CaseExecution.state == "PENDING").values(
            state="CANCELLED", completed_at=datetime.now(timezone.utc), accounting_applied=True,
            error_category="CANCELLED", error_message="Run cancellation requested"))
    run.cancelled_cases += cancelled.rowcount
    if not db.scalar(select(CaseExecution.id).where(CaseExecution.run_id == run.id, CaseExecution.state.in_(["CLAIMED", "RUNNING"]))):
        transition_run(run, "CANCELLED"); run.finished_at = datetime.now(timezone.utc)
    domain.audit(db, actor, "evaluation.run.cancellation_requested", run, agent_id=run.agent_id, classification=run.classification)
    return run


def metric_comparison(db, run):
    current = {m.metric_key: m for m in db.scalars(select(RunMetric).where(RunMetric.run_id == run.id))}
    if not run.baseline_run_id: return None
    baseline = db.get(EvaluationRun, run.baseline_run_id)
    if not baseline or baseline.dataset_version_id != run.dataset_version_id or baseline.suite_version_id != run.suite_version_id:
        raise DomainError("Baseline run is not compatible")
    prior = {m.metric_key: m for m in db.scalars(select(RunMetric).where(RunMetric.run_id == baseline.id))}
    return [{"metric_key": key, "candidate": metric.value, "baseline": prior[key].value, "delta": metric.value - prior[key].value,
             "unit": metric.unit} for key, metric in current.items() if key in prior]
