"""Promotion authority. Lock order: governance -> version -> request -> agent -> runs.

Evaluation repair only takes run/case locks; it never acquires governance/version
locks. Assessments and approvals lock all candidate/baseline/certificate runs in
sorted order, and retain those locks through decision commit. No external calls.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import func, select, update
from . import authorization as auth, domain
from .errors import DomainError
from .evaluation_domain import canonical_hash
from .models import (Agent, AgentManifestRecord, AgentVersion, CaseExecution, DatasetVersion, EvaluationDataset,
                     EvaluationExecutionGrant, EvaluationResult, EvaluationRun, EvaluationSuiteVersion,
                     EvaluatorVersion, PromotionRequest, PromotionReview, RunMetric, SuiteEvaluator)
from .promotion_models import (GovernanceLock, PromotionPolicy, PromotionPolicyVersion, PolicyActivation,
    GovernedRisk, PromotionBinding, PolicyEvaluation, CertificationRecord, CertificationEvent,
    PromotionException, CertificationAttempt, CertificationLimit)
from .promotion_models import PromotionReceipt, PolicyEvaluationEvent
from .promotion_policy import PolicyDocument, evaluate

GOVERNED = {"UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION"}


def utcnow(): return datetime.now(timezone.utc)
def aware(value): return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


def lock_governance(db):
    # UPDATE also serializes SQLite writers, whose FOR UPDATE is a no-op.
    db.execute(update(GovernanceLock).where(GovernanceLock.id == 1).values(revision=GovernanceLock.revision + 1))


def target_digest(db, version):
    manifest = db.get(AgentManifestRecord, version.id)
    return canonical_hash({"id": version.id, "number": version.number,
                           "format": version.content_format, "content": manifest.document if manifest else version.configuration})


def _audit(db, actor, action, obj, agent_id=None):
    # Never place scores, selectors, names, gate IDs, reasons or fingerprints here.
    domain.audit(db, actor, action, obj, agent_id=agent_id, classification="HIDDEN")


def _fail(code, status=409): raise DomainError(code, status)


def create_once(db, actor, operation, key, payload, model, permission, create, agent_id=None):
    lock_governance(db); auth.require(db, actor, permission, agent_id)
    fingerprint = canonical_hash(payload)
    receipt = db.scalar(select(PromotionReceipt).where(PromotionReceipt.actor == actor.name,
        PromotionReceipt.operation == operation, PromotionReceipt.key == key))
    if receipt:
        if receipt.fingerprint != fingerprint: _fail("IDEMPOTENCY_CONFLICT")
        return db.get(model, receipt.result_id)
    result = create(); db.flush()
    db.add(PromotionReceipt(actor=actor.name, operation=operation, key=key, fingerprint=fingerprint, result_id=result.id))
    return result


def approve_risk(db, actor, version_id, risk):
    lock_governance(db)
    version = domain.get(db, AgentVersion, version_id)
    auth.require(db, actor, "promotion.policy.manage", version.agent_id)
    if not version.frozen: _fail("IMMUTABLE_VERSION_REQUIRED")
    manifest = db.get(AgentManifestRecord, version_id)
    levels = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
    document = manifest.document if manifest else {}
    declared = str(document.get("risk", {}).get("level", "HIGH")).upper()
    minimum = max(levels.get(declared, 2), 2 if document.get("tool_dependencies") else 1 if document.get("data_source_dependencies") else 0)
    if risk not in levels or levels[risk] < minimum: _fail("RISK_CLASSIFICATION_TOO_LOW", 422)
    digest = target_digest(db, version)
    row = db.get(GovernedRisk, version_id)
    if not row: row = GovernedRisk(version_id=version_id); db.add(row)
    row.risk, row.target_digest, row.approved_by = risk, digest, actor.name
    domain.audit(db, actor, "promotion.risk.approved", version)
    return row


def publish_policy(db, actor, name, document):
    lock_governance(db); auth.require(db, actor, "promotion.policy.manage")
    policy = PolicyDocument.model_validate(document)
    if policy.context == "BOUND_V1":
        from .binding_models import EnvironmentSelectionRevision
        revision = db.get(EnvironmentSelectionRevision, policy.context_revision_id)
        expected = {"UAT_READY": "UAT", "CERTIFIED": "UAT", "STAGING": "STAGING", "PRODUCTION": "PROD"}[policy.target]
        if not revision or revision.environment != expected: _fail("POLICY_CONTEXT_ENVIRONMENT_INVALID", 422)
    for group in policy.evidence:
        dataset = db.get(DatasetVersion, group.dataset_version_id)
        suite = db.get(EvaluationSuiteVersion, group.suite_version_id)
        if not dataset or dataset.status != "PUBLISHED" or not suite: _fail("POLICY_ASSET_INVALID", 422)
        ids = set(db.scalars(select(SuiteEvaluator.evaluator_version_id).where(SuiteEvaluator.suite_version_id == suite.id)))
        if ids != set(group.evaluator_version_ids): _fail("POLICY_EVALUATORS_INVALID", 422)
        evaluators = [db.get(EvaluatorVersion, id) for id in ids]
        keys = [ev.metric_key for ev in evaluators]
        if len(set(keys)) != len(keys): _fail("AMBIGUOUS_METRIC", 422)
        builtins = {"latency.avg_ms": ("ms", "MEAN"), "latency.p95_ms": ("ms", "P95"),
                    "tokens.input": ("tokens", "SUM"), "tokens.output": ("tokens", "SUM"),
                    "calls.model": ("calls", "SUM"), "calls.tool": ("calls", "SUM"),
                    "attempts.retry": ("attempts", "SUM")}
        for gate in group.gates:
            expected = (None, "MEAN") if gate.metric in keys else builtins.get(gate.metric)
            if gate.metric == "cost.estimated": expected = ("USD", "SUM")
            if not expected or (gate.unit, gate.aggregation) != expected: _fail("POLICY_METRIC_INVALID", 422)
            if any(ev.metric_key == gate.metric and (ev.severity == "CRITICAL" or ev.family == "SAFETY") for ev in evaluators) and gate.overridable:
                _fail("SAFETY_EXCEPTION_FORBIDDEN", 422)
    obj = db.scalar(select(PromotionPolicy).where(PromotionPolicy.name == name))
    if not obj: obj = PromotionPolicy(name=name); db.add(obj); db.flush()
    number = db.scalar(select(func.coalesce(func.max(PromotionPolicyVersion.number), 0)).where(PromotionPolicyVersion.policy_id == obj.id)) + 1
    doc = policy.model_dump(mode="json")
    row = PromotionPolicyVersion(policy_id=obj.id, number=number, document=doc,
                                 content_hash=canonical_hash(doc), published_by=actor.name)
    db.add(row); _audit(db, actor, "promotion.policy.published", row)
    return row


def activate_policy(db, actor, id, invalidate_previous=False):
    lock_governance(db); auth.require(db, actor, "promotion.policy.manage")
    policy = domain.get(db, PromotionPolicyVersion, id)
    if policy.revoked_at: _fail("POLICY_REVOKED")
    key = f"{policy.document['target']}:{policy.document['risk']}"
    if policy.document["context"] == "BOUND_V1":
        from .binding_models import EnvironmentSelectionRevision
        revision = db.get(EnvironmentSelectionRevision, policy.document["context_revision_id"])
        key += ":" + revision.agent_id
    row = db.get(PolicyActivation, key)
    if row:
        if invalidate_previous and row.policy_version_id != id:
            previous = db.get(PromotionPolicyVersion, row.policy_version_id)
            previous.revoked_at = utcnow(); _audit(db, actor, "promotion.policy.revoked", previous)
        row.policy_version_id = id
    else: db.add(PolicyActivation(selector=key, policy_version_id=id))
    _audit(db, actor, "promotion.policy.activated", policy)
    return policy


def revoke_policy(db, actor, id):
    lock_governance(db); auth.require(db, actor, "promotion.policy.manage")
    row = domain.get(db, PromotionPolicyVersion, id)
    if not row.revoked_at:
        row.revoked_at = utcnow(); _audit(db, actor, "promotion.policy.revoked", row)
    return row


def bind_request(db, request, version):
    if request.target not in GOVERNED: return
    risk = db.get(GovernedRisk, version.id)
    activation = None
    if risk and risk.target_digest == target_digest(db, version):
        activation = db.get(PolicyActivation, f"{request.target}:{risk.risk}:{version.agent_id}")
        if activation is None:
            activation = db.get(PolicyActivation, f"{request.target}:{risk.risk}")
    db.add(PromotionBinding(request_id=request.id, risk=risk.risk if risk else None,
                            policy_version_id=activation.policy_version_id if activation else None))


def _request(db, id, actor, permission):
    lock_governance(db)
    initial = db.get(PromotionRequest, id)
    if not initial: _fail("Resource not found", 404)
    version = domain.get(db, AgentVersion, initial.version_id)
    request = db.scalar(select(PromotionRequest).where(PromotionRequest.id == id).with_for_update().execution_options(populate_existing=True))
    auth.require(db, actor, permission, version.agent_id)
    if request.status != "PENDING": _fail("PROMOTION_RESOLVED")
    return request, version


def _policy(db, request, version):
    binding = db.get(PromotionBinding, request.id)
    risk = db.get(GovernedRisk, version.id)
    policy = db.get(PromotionPolicyVersion, binding.policy_version_id) if binding and binding.policy_version_id else None
    if (not policy or policy.revoked_at or not risk or risk.target_digest != target_digest(db, version)
            or binding.risk != risk.risk or policy.document["target"] != request.target or policy.document["risk"] != risk.risk):
        return None
    return policy


def _lock_runs(db, ids):
    if ids:
        db.scalars(select(EvaluationRun).where(EvaluationRun.id.in_(sorted(set(ids)))).order_by(EvaluationRun.id)
                   .with_for_update().execution_options(populate_existing=True)).all()


def _snapshot(db, id, version, group, baseline=False):
    run = db.get(EvaluationRun, id)
    if not run: return None
    target = db.get(AgentVersion, run.target_version_id)
    metrics = list(db.scalars(select(RunMetric).where(RunMetric.run_id == id).order_by(RunMetric.metric_key)))
    ids = sorted(db.scalars(select(SuiteEvaluator.evaluator_version_id).where(SuiteEvaluator.suite_version_id == run.suite_version_id)))
    grant = db.scalar(select(EvaluationExecutionGrant).where(EvaluationExecutionGrant.run_id == id))
    accounted = db.scalar(select(func.count()).select_from(CaseExecution).where(
        CaseExecution.run_id == id, CaseExecution.state == "COMPLETED", CaseExecution.accounting_applied.is_(True)))
    result_counts = dict(db.execute(select(EvaluationResult.evaluator_version_id, func.count()).join(CaseExecution).where(
        CaseExecution.run_id == id).group_by(EvaluationResult.evaluator_version_id)).all())
    severe = bool(db.scalar(select(EvaluationResult.id).join(CaseExecution).join(EvaluatorVersion).where(
        CaseExecution.run_id == id, EvaluationResult.passed.is_(False),
        (EvaluatorVersion.severity == "CRITICAL") | (EvaluatorVersion.family == "SAFETY")).limit(1)))
    digest = target_digest(db, target) if target else None
    eligible = (run.state == "COMPLETED" and not run.cancellation_requested and run.total_cases > 0
                and run.completed_cases == run.total_cases == accounted and not run.failed_cases and not run.cancelled_cases
                and run.materialized_cases == run.total_cases and run.target_digest == digest
                and grant is not None and grant.revoked_at is None and run.finished_at is not None
                and run.agent_id == version.agent_id and (baseline or run.target_version_id == version.id)
                and all(result_counts.get(ev) == run.total_cases for ev in group.evaluator_version_ids)
                and all(m.provenance.get("snapshot_hash") == run.snapshot_hash and
                        m.provenance.get("target_version_id") == run.target_version_id for m in metrics))
    return {"id": id, "eligible": bool(eligible), "target_digest": digest, "state": run.state,
            "dataset_version_id": run.dataset_version_id, "suite_version_id": run.suite_version_id,
            "evaluators": ids, "total": run.total_cases, "completed": run.completed_cases,
            "finished_at": aware(run.finished_at).isoformat() if run.finished_at else None,
            "revision": run.evidence_revision, "snapshot_hash": run.snapshot_hash, "severe": severe,
            "execution_context": {"policy": run.execution_policy, "adapter": run.invocation_adapter_key,
                                  "configuration": run.invocation_configuration,
                                  **({"binding_context_fingerprint": run.binding_context["fingerprint"]} if run.binding_context else {})},
            "metrics": {m.metric_key: {"id": m.id, "value": str(m.decimal_value if m.decimal_value is not None else m.value),
                "samples": m.sample_count, "unit": m.unit, "aggregation": m.aggregation, "provenance": m.provenance} for m in metrics}}


def _evidence(db, version, policy, selection):
    result = {}
    context = None
    if policy.context == "BOUND_V1":
        from .binding_domain import context_metadata
        context = context_metadata(db, version, policy.context_revision_id)
        result["__binding_context"] = context
    for group in policy.evidence:
        id = selection.get(group.id)
        item = _snapshot(db, id, version, group) if id else None
        if item and group.baseline_run_id: item["baseline"] = _snapshot(db, group.baseline_run_id, version, group, True)
        if item and context:
            run = db.get(EvaluationRun, id)
            item["eligible"] = bool(item["eligible"] and context["eligible"] and run.context_revision_id == policy.context_revision_id
                and run.binding_context and run.binding_context.get("fingerprint") == context["fingerprint"])
        result[group.id] = item
    return result


def _selection(evidence): return {key: item["id"] for key, item in evidence.items() if item and item.get("id")}


def _run_ids(policy, selection):
    return list(selection.values()) + [g.baseline_run_id for g in policy.evidence if g.baseline_run_id]


def _fingerprint(policy, version_digest, evidence):
    return canonical_hash({"policy": policy.content_hash, "target": version_digest, "evidence": evidence, "context": "OFFLINE_V1"})


def assess(db, actor, request_id, now=None):
    supplied_now = now
    now = now or utcnow()
    request, version = _request(db, request_id, actor, "promotion.assess")
    previous = db.scalar(select(PolicyEvaluation).where(PolicyEvaluation.request_id == request.id)
                         .order_by(PolicyEvaluation.created_at.desc(), PolicyEvaluation.id.desc()).limit(1))
    policy = _policy(db, request, version)
    digest = target_digest(db, version)
    evidence, gates, outcome, hidden = {}, [], "INCOMPLETE", False
    valid_until = now
    if policy:
        document = PolicyDocument.model_validate(policy.document)
        selection = {}
        for group in document.evidence:
            id = db.scalar(select(EvaluationRun.id).where(EvaluationRun.target_version_id == version.id,
                EvaluationRun.dataset_version_id == group.dataset_version_id, EvaluationRun.suite_version_id == group.suite_version_id)
                .order_by(EvaluationRun.created_at.desc(), EvaluationRun.id.desc()).limit(1))
            if id: selection[group.id] = id
            dataset = db.get(EvaluationDataset, db.get(DatasetVersion, group.dataset_version_id).dataset_id)
            hidden |= dataset.visibility == "HIDDEN" or db.get(EvaluationSuiteVersion, group.suite_version_id).visibility == "HIDDEN"
        _lock_runs(db, _run_ids(document, selection))
        now = supplied_now or utcnow()
        evidence = _evidence(db, version, document, selection)
        outcome, gates = evaluate(document, evidence, now)
        valid_until = now + timedelta(seconds=document.validity_seconds)
        for group in document.evidence:
            item = evidence.get(group.id)
            if item and item.get("finished_at"):
                valid_until = min(valid_until, datetime.fromisoformat(item["finished_at"]) + timedelta(seconds=group.max_age_seconds))
        fingerprint = _fingerprint(policy, digest, evidence)
    else:
        gates = [{"id": "policy", "status": "INCOMPLETE", "reason": "GOVERNED_POLICY_REQUIRED", "hard": True}]
        fingerprint = canonical_hash({"target": digest, "missing_policy": True})
    assessment = PolicyEvaluation(request_id=request.id, policy_version_id=policy.id if policy else None, actor=actor.name,
        outcome=outcome, target_digest=digest, fingerprint=fingerprint, evidence=evidence, gates=gates,
        hidden=bool(hidden), valid_until=valid_until, created_at=now)
    db.add(assessment); _audit(db, actor, "promotion.assessed", assessment, version.agent_id)
    if previous:
        _assessment_event(db, previous, "SUPERSEDED", actor.name, assessment.id)
    return assessment


def _independent(db, actor_name, agent, request):
    return actor_name not in auth.owner_names(db, agent) | set(request.owner_identities) | {request.requested_by}


def _fresh_assessment(db, assessment, version, policy, now):
    if not policy or assessment.policy_version_id != policy.id or now >= aware(assessment.valid_until): return False
    if db.scalar(select(PolicyEvaluationEvent.id).where(PolicyEvaluationEvent.assessment_id == assessment.id,
                 PolicyEvaluationEvent.kind.in_(["SUPERSEDED", "INVALIDATED", "EXPIRED"]))): return False
    document = PolicyDocument.model_validate(policy.document)
    snapshot = _evidence(db, version, document, _selection(assessment.evidence))
    outcome, gates = evaluate(document, snapshot, now)
    return (assessment.fingerprint == _fingerprint(policy, target_digest(db, version), snapshot)
            and outcome == assessment.outcome and gates == assessment.gates)


def _effective_certificate(db, certificate, version, now):
    if certificate.revoked_at or now >= aware(certificate.expires_at): return False
    if db.scalar(select(CertificationEvent.id).where(CertificationEvent.certificate_id == certificate.id,
                 CertificationEvent.kind == "INVALIDATED")): return False
    assessment = db.get(PolicyEvaluation, certificate.assessment_id)
    request = db.get(PromotionRequest, assessment.request_id)
    policy = _policy(db, request, version)
    agent = db.get(Agent, version.agent_id)
    return bool(certificate.target_digest == target_digest(db, version) and
                _fresh_assessment(db, assessment, version, policy, now) and
                _exceptions_cover(db, assessment, request, agent, now))


def _exceptions_cover(db, assessment, request, agent, now):
    failing = {g["id"] for g in assessment.gates if g["status"] != "PASS"}
    if not failing: return True
    if any(g["hard"] and g["status"] != "PASS" for g in assessment.gates): return False
    policy = db.get(PromotionPolicyVersion, assessment.policy_version_id)
    if not policy.document["allow_exceptions"]: return False
    covered = set()
    for exc in db.scalars(select(PromotionException).where(PromotionException.assessment_id == assessment.id)):
        if exc.revoked_at or now >= aware(exc.expires_at) or exc.fingerprint != assessment.fingerprint: continue
        if "promotion.exception.manage" not in auth.permissions(db, auth.Principal(exc.issued_by), agent.id): continue
        if not _independent(db, exc.issued_by, agent, request): continue
        if request.target == "PRODUCTION" and (not exc.approved_by or exc.approved_by == exc.issued_by or
            not _independent(db, exc.approved_by, agent, request) or "promotion.exception.manage" not in auth.permissions(db, auth.Principal(exc.approved_by), agent.id)): continue
        covered.update(exc.gate_ids)
    return failing <= covered


def authorize_approval(db, actor, request, version, agent, now=None, *, issue=True):
    """Called only while domain.decide retains governance/version/request/agent locks."""
    if request.target == "DEPRECATED": return
    reviews = list(db.scalars(select(PromotionReview).where(PromotionReview.request_id == request.id)))
    if request.target == "DEV_READY":
        # Legacy JSON remains a supported bootstrap format; typed manifests were validated on creation.
        if not any(r.outcome == "APPROVED" and "promotion.review" in auth.permissions(db, auth.Principal(r.actor), agent.id) for r in reviews):
            _fail("BOOTSTRAP_REVIEW_REQUIRED")
        return
    policy = _policy(db, request, version)
    if not policy: _fail("GOVERNED_POLICY_REQUIRED")
    if request.target in {"CERTIFIED", "STAGING", "PRODUCTION"} and not _independent(db, actor.name, agent, request):
        _fail("INDEPENDENT_APPROVER_REQUIRED", 403)
    assessment = db.scalar(select(PolicyEvaluation).where(PolicyEvaluation.request_id == request.id)
                           .order_by(PolicyEvaluation.created_at.desc(), PolicyEvaluation.id.desc()).limit(1))
    if not assessment: _fail("POLICY_ASSESSMENT_REQUIRED")
    document = PolicyDocument.model_validate(policy.document)
    certificates = list(db.scalars(select(CertificationRecord).where(CertificationRecord.version_id == version.id))) if request.target in {"STAGING", "PRODUCTION"} else []
    ids = _run_ids(document, _selection(assessment.evidence))
    for cert in certificates:
        a = db.get(PolicyEvaluation, cert.assessment_id)
        p = db.get(PromotionPolicyVersion, a.policy_version_id)
        ids += _run_ids(PolicyDocument.model_validate(p.document), _selection(a.evidence))
    if document.context == "BOUND_V1" and request.target in {"STAGING", "PRODUCTION"}:
        from .binding_domain import assertion_for, assertion_run_ids
        context_assertion = assertion_for(db, version.id, document.context_revision_id)
        if context_assertion: ids += assertion_run_ids(db, context_assertion)
    _lock_runs(db, ids)
    now = now or utcnow()
    if not _fresh_assessment(db, assessment, version, policy, now): _fail("ASSESSMENT_STALE")
    if certificates or request.target in {"STAGING", "PRODUCTION"}:
        if not any(_effective_certificate(db, cert, version, now) for cert in certificates): _fail("VALID_CERTIFICATE_REQUIRED")
    if document.context == "BOUND_V1" and request.target in {"STAGING", "PRODUCTION"}:
        from .binding_domain import assertion_valid
        if not context_assertion or not assertion_valid(db, context_assertion, version, now): _fail("VALID_CONTEXT_ASSERTION_REQUIRED")
    candidates_by_stage = []
    for stage in document.required_reviews:
        candidates = sorted({r.actor for r in reviews if r.stage == stage and r.outcome == "APPROVED"
            and _independent(db, r.actor, agent, request)
            and "promotion.review" in auth.permissions(db, auth.Principal(r.actor), agent.id)
            and (stage == "EVALUATION" or "promotion.approve" in auth.permissions(db, auth.Principal(r.actor), agent.id))})
        candidates_by_stage.append(candidates)
    def match(index, used):
        return index == len(candidates_by_stage) or any(match(index + 1, used | {name}) for name in candidates_by_stage[index] if name not in used)
    if not match(0, set()): _fail("INDEPENDENT_REVIEWS_REQUIRED")
    if not _exceptions_cover(db, assessment, request, agent, now): _fail("POLICY_BLOCKED")
    if request.target == "CERTIFIED" and issue:
        certificate = CertificationRecord(request_id=request.id, version_id=version.id, assessment_id=assessment.id,
            issued_by=actor.name, target_digest=assessment.target_digest, fingerprint=assessment.fingerprint,
            scope={"context": document.context, "binding_assertion": None, "release_assertion": None},
            expires_at=min(aware(assessment.valid_until), now + timedelta(seconds=document.validity_seconds)))
        db.add(certificate); db.flush()
        db.add(CertificationEvent(certificate_id=certificate.id, kind="ISSUED", actor=actor.name, reason="Policy-authorized independent approval"))
        _audit(db, actor, "certification.issued", certificate, agent.id)


def create_exception(db, actor, assessment_id, gate_ids, reason, expires_at):
    lock_governance(db)
    assessment = db.get(PolicyEvaluation, assessment_id)
    if not assessment: _fail("Resource not found", 404)
    request, version = _request(db, assessment.request_id, actor, "promotion.exception.manage")
    agent = domain.get(db, Agent, version.agent_id)
    if not _independent(db, actor.name, agent, request): _fail("INDEPENDENT_APPROVER_REQUIRED", 403)
    policy = _policy(db, request, version)
    if not policy or not policy.document["allow_exceptions"]: _fail("EXCEPTION_FORBIDDEN")
    _lock_runs(db, _run_ids(PolicyDocument.model_validate(policy.document), _selection(assessment.evidence)))
    if not _fresh_assessment(db, assessment, version, policy, utcnow()): _fail("ASSESSMENT_STALE")
    allowed = {g["id"] for g in assessment.gates if g["status"] == "FAIL" and not g["hard"]}
    if not gate_ids or not set(gate_ids) <= allowed or any(g["hard"] and g["status"] != "PASS" for g in assessment.gates): _fail("EXCEPTION_FORBIDDEN")
    now = utcnow()
    if not now < aware(expires_at) <= aware(assessment.valid_until): _fail("EXCEPTION_EXPIRY_INVALID", 422)
    row = PromotionException(assessment_id=assessment.id, request_id=request.id, fingerprint=assessment.fingerprint,
        gate_ids=sorted(set(gate_ids)), reason=reason, issued_by=actor.name, expires_at=expires_at)
    db.add(row); _audit(db, actor, "promotion.exception.created", row, agent.id)
    return row


def approve_exception(db, actor, id):
    lock_governance(db)
    row = db.get(PromotionException, id)
    if not row: _fail("Resource not found", 404)
    request, version = _request(db, row.request_id, actor, "promotion.exception.manage")
    agent = domain.get(db, Agent, version.agent_id)
    if actor.name == row.issued_by or not _independent(db, actor.name, agent, request): _fail("SECOND_INDEPENDENT_APPROVER_REQUIRED", 403)
    if row.revoked_at or utcnow() >= aware(row.expires_at): _fail("EXCEPTION_EXPIRED")
    assessment = db.get(PolicyEvaluation, row.assessment_id)
    policy = _policy(db, request, version)
    if not policy: _fail("GOVERNED_POLICY_REQUIRED")
    _lock_runs(db, _run_ids(PolicyDocument.model_validate(policy.document), _selection(assessment.evidence)))
    if not _fresh_assessment(db, assessment, version, policy, utcnow()): _fail("ASSESSMENT_STALE")
    if row.approved_by and row.approved_by != actor.name: _fail("EXCEPTION_ALREADY_APPROVED")
    row.approved_by = actor.name; _audit(db, actor, "promotion.exception.approved", row, agent.id)
    return row


def revoke_certificate(db, actor, id, reason):
    lock_governance(db)
    row = db.get(CertificationRecord, id)
    if not row: _fail("Resource not found", 404)
    version = domain.get(db, AgentVersion, row.version_id)
    auth.require(db, actor, "certification.revoke", version.agent_id)
    if not row.revoked_at:
        row.revoked_at = utcnow()
        db.add(CertificationEvent(certificate_id=row.id, kind="REVOKED", actor=actor.name, reason=reason))
        _audit(db, actor, "certification.revoked", row, version.agent_id)
    return row


def certificate_status(db, row, version, now=None):
    assessment = db.get(PolicyEvaluation, row.assessment_id)
    policy = db.get(PromotionPolicyVersion, assessment.policy_version_id)
    _lock_runs(db, _run_ids(PolicyDocument.model_validate(policy.document), _selection(assessment.evidence)))
    now = now or utcnow()
    if row.revoked_at: return "REVOKED"
    if now >= aware(row.expires_at): return "EXPIRED"
    if _effective_certificate(db, row, version, now): return "VALID"
    observe_assessment(db, assessment, db.get(PromotionRequest, assessment.request_id), version, now)
    if not db.scalar(select(CertificationEvent.id).where(CertificationEvent.certificate_id == row.id,
                     CertificationEvent.kind == "INVALIDATED")):
        db.add(CertificationEvent(certificate_id=row.id, kind="INVALIDATED", actor="system:promotion",
                                 reason="Assertion no longer satisfies current authority or evidence"))
    return "INVALIDATED"


def _assessment_event(db, row, kind, actor="system:promotion", replacement_id=None):
    # Caller retains the governance lock. Observation time is not the mutation time.
    if not db.scalar(select(PolicyEvaluationEvent.id).where(PolicyEvaluationEvent.assessment_id == row.id,
                     PolicyEvaluationEvent.kind == kind)):
        db.add(PolicyEvaluationEvent(assessment_id=row.id, kind=kind, actor=actor, replacement_id=replacement_id))


def observe_assessment(db, row, request, version, now=None):
    """Append a durable observation without changing the historical gate outcomes.

    Caller locks governance and the union of relevant runs first. Workers never
    write policy/certificate history. Failed transactions do not publish events.
    """
    now = now or utcnow()
    if not row.policy_version_id: return "INCOMPLETE"
    if now >= aware(row.valid_until):
        _assessment_event(db, row, "EXPIRED")
        return "EXPIRED"
    if db.scalar(select(PolicyEvaluationEvent.id).where(PolicyEvaluationEvent.assessment_id == row.id,
                 PolicyEvaluationEvent.kind == "SUPERSEDED")): return "INCOMPLETE"
    if not _fresh_assessment(db, row, version, _policy(db, request, version), now):
        _assessment_event(db, row, "INVALIDATED")
        return "INCOMPLETE"
    return row.outcome


def reserve_hidden_attempt(db, actor, version, key, fingerprint, now=None):
    """Called for *all* hidden submissions, including the original evaluation API."""
    now = now or utcnow()
    existing = db.scalar(select(CertificationAttempt).where(CertificationAttempt.actor == actor.name, CertificationAttempt.idempotency_key == key))
    if existing:
        if existing.fingerprint != fingerprint: _fail("IDEMPOTENCY_CONFLICT")
        return db.get(EvaluationRun, existing.run_id)
    limit = db.get(CertificationLimit, version.agent_id)
    attempts, seconds = (limit.attempts, limit.window_seconds) if limit else (3, 86400)
    count = db.scalar(select(func.count()).select_from(CertificationAttempt).where(CertificationAttempt.agent_id == version.agent_id,
        CertificationAttempt.created_at > now - timedelta(seconds=seconds)))
    if count >= attempts: _fail("CERTIFICATION_UNAVAILABLE", 429)
    return None
