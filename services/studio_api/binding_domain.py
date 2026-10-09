"""Binding authority: governance lock first; no network calls or secret resolution."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import func, select
from . import authorization as auth, domain, promotion_domain as promotion
from .errors import DomainError
from .evaluation_domain import canonical_hash
from .models import Agent, AgentManifestRecord, AgentVersion
from .promotion_models import GovernedRisk
from .binding_models import (EnvironmentBindingVersion, BindingAttestation, BindingSetVersion, PlatformRelease,
    EnvironmentSelection, EnvironmentSelectionRevision, BindingValidation, CertificationContextAssertion)
from .binding_schema import BindingDocument, PlatformDocument, SelectionInput

ENVIRONMENTS = {"DEV", "UAT", "STAGING", "PROD"}


def fail(code, status=409): raise DomainError(code, status)
def now(): return promotion.utcnow()
def audit(db, actor, action, row, agent_id=None): promotion._audit(db, actor, action, row, agent_id)


def scoped(db, model, id, actor, permission="binding.read", agent_id=None):
    row = db.get(model, id)
    if not row or (agent_id is not None and row.agent_id != agent_id): fail("Resource not found", 404)
    auth.require(db, actor, permission, row.agent_id)
    return row


def environment(value):
    if value not in ENVIRONMENTS: fail("INVALID_ENVIRONMENT", 422)


def publish_binding(db, actor, agent_id, env, body):
    promotion.lock_governance(db); environment(env)
    domain.editable_agent(db, agent_id, actor, "binding.manage")
    document = BindingDocument.model_validate(body).model_dump(mode="json")
    if document["resource_scope"] == "*" or document["quota_scope"] == "*": fail("BOUNDED_SCOPE_REQUIRED", 422)
    data = document.get("data_access")
    if data:
        if data["tenant_scope"] != agent_id or "*" in data["document_scopes"]: fail("DATA_SCOPE_MISMATCH", 422)
        observed = datetime.fromisoformat(data["observed_at"])
        if not observed.tzinfo or observed > now(): fail("INVALID_DATA_OBSERVATION", 422)
    number = db.scalar(select(func.coalesce(func.max(EnvironmentBindingVersion.number), 0)).where(
        EnvironmentBindingVersion.agent_id == agent_id, EnvironmentBindingVersion.environment == env,
        EnvironmentBindingVersion.dependency == document["dependency"])) + 1
    row = EnvironmentBindingVersion(agent_id=agent_id, environment=env, dependency=document["dependency"], number=number,
        document=document, digest=canonical_hash({"agent_id": agent_id, "environment": env, "document": document}), published_by=actor.name)
    db.add(row); audit(db, actor, "binding.published", row, agent_id)
    return row


def attest(db, actor, binding_id, kind, source_reference, evidence_digest, expires_at):
    promotion.lock_governance(db)
    row = scoped(db, EnvironmentBindingVersion, binding_id, actor, "binding.attest")
    if row.retired_at: fail("BINDING_RETIRED")
    if kind not in {"ENFORCEMENT", "EQUIVALENCE", "DATA_AUTHORIZATION", "PRODUCTION_TEST"}: fail("INVALID_ATTESTATION", 422)
    expires_at = promotion.aware(expires_at)
    if not now() < expires_at <= now() + timedelta(days=365): fail("INVALID_ATTESTATION_EXPIRY", 422)
    item = BindingAttestation(binding_id=binding_id, kind=kind, source_reference=source_reference,
        evidence_digest=evidence_digest, binding_digest=row.digest, issued_by=actor.name, expires_at=expires_at)
    db.add(item); audit(db, actor, "binding.attested", item, row.agent_id)
    return item


def publish_set(db, actor, agent_id, env, name, binding_ids, required_capabilities):
    promotion.lock_governance(db); environment(env)
    domain.editable_agent(db, agent_id, actor, "binding.manage")
    if len(set(binding_ids)) != len(binding_ids): fail("DUPLICATE_BINDING", 422)
    rows = [scoped(db, EnvironmentBindingVersion, id, actor, "binding.manage", agent_id) for id in binding_ids]
    if any(r.environment != env or r.retired_at for r in rows): fail("BINDING_SCOPE_INVALID", 422)
    if len({r.dependency for r in rows}) != len(rows): fail("AMBIGUOUS_DEPENDENCY", 422)
    ordered = sorted(rows, key=lambda r: r.dependency)
    capabilities = sorted(set(required_capabilities))
    number = db.scalar(select(func.coalesce(func.max(BindingSetVersion.number), 0)).where(
        BindingSetVersion.agent_id == agent_id, BindingSetVersion.environment == env, BindingSetVersion.name == name)) + 1
    row = BindingSetVersion(agent_id=agent_id, environment=env, name=name, number=number,
        binding_ids=[r.id for r in ordered], required_capabilities=capabilities,
        digest=canonical_hash({"agent_id": agent_id, "environment": env, "bindings": [r.digest for r in ordered], "capabilities": capabilities}), published_by=actor.name)
    db.add(row); audit(db, actor, "binding_set.published", row, agent_id)
    return row


def publish_platform(db, actor, body):
    promotion.lock_governance(db); auth.require(db, actor, "platform.manage")
    doc = PlatformDocument.model_validate(body).model_dump(mode="json")
    doc["capabilities"] = sorted(set(doc["capabilities"]))
    existing = db.scalar(select(PlatformRelease).where(PlatformRelease.component == doc["component"], PlatformRelease.artifact_digest == doc["artifact_digest"]))
    if existing: fail("PLATFORM_ARTIFACT_ALREADY_REGISTERED")
    row = PlatformRelease(component=doc["component"], artifact_digest=doc["artifact_digest"], document=doc,
        digest=canonical_hash(doc), published_by=actor.name)
    db.add(row); audit(db, actor, "platform.registered", row)
    return row


def select_environment(db, actor, agent_id, env, body):
    promotion.lock_governance(db); environment(env)
    domain.editable_agent(db, agent_id, actor, "binding.manage")
    body = SelectionInput.model_validate(body)
    bindings = scoped(db, BindingSetVersion, body.binding_set_id, actor, "binding.manage", agent_id)
    if bindings.environment != env or bindings.retired_at: fail("BINDING_SCOPE_INVALID")
    for id, component in [(body.studio_release_id, "STUDIO"), (body.runtime_release_id, "RUNTIME")]:
        release = db.get(PlatformRelease, id)
        if not release or release.component != component or release.retired_at: fail("PLATFORM_RELEASE_INVALID")
    current = db.get(EnvironmentSelection, (agent_id, env))
    if (current.generation if current else 0) != body.expected_generation: fail("SELECTION_GENERATION_CONFLICT")
    generation = body.expected_generation + 1
    payload = {"agent_id": agent_id, "environment": env, "generation": generation, "binding_set_id": bindings.id,
        "studio_release_id": body.studio_release_id, "runtime_release_id": body.runtime_release_id,
        "enabled_capabilities": sorted(set(body.enabled_capabilities))}
    revision = EnvironmentSelectionRevision(**payload, digest=canonical_hash(payload), selected_by=actor.name)
    db.add(revision); db.flush()
    if not current:
        current = EnvironmentSelection(agent_id=agent_id, environment=env, generation=generation, revision_id=revision.id)
        db.add(current)
    else: current.generation, current.revision_id = generation, revision.id
    audit(db, actor, "environment.selected", revision, agent_id)
    return revision


def resolve(db, version, revision_id, *, require_current=True, instant=None):
    """Return a non-secret snapshot and blockers. Scope is checked before expansion."""
    instant = instant or now()
    revision = db.get(EnvironmentSelectionRevision, revision_id)
    if not revision or revision.agent_id != version.agent_id: fail("Resource not found", 404)
    blockers = []
    expiry = instant + timedelta(days=1)
    current = db.get(EnvironmentSelection, (version.agent_id, revision.environment))
    if require_current and (not current or current.revision_id != revision.id): blockers.append("CONTEXT_SELECTION_CHANGED")
    manifest = db.get(AgentManifestRecord, version.id)
    if not manifest: blockers.append("TYPED_MANIFEST_REQUIRED")
    if not version.frozen: blockers.append("IMMUTABLE_VERSION_REQUIRED")
    bindings = db.get(BindingSetVersion, revision.binding_set_id)
    if bindings.retired_at: blockers.append("BINDING_SET_RETIRED")
    rows = [db.get(EnvironmentBindingVersion, id) for id in bindings.binding_ids]
    expected_tools = set(manifest.document["tool_dependencies"]) if manifest else set()
    expected_data = set(manifest.document["data_source_dependencies"]) if manifest else set()
    if {r.dependency for r in rows if r.document["kind"] == "TOOL"} != expected_tools or {r.dependency for r in rows if r.document["kind"] == "DATA"} != expected_data:
        blockers.append("DEPENDENCY_GRAPH_MISMATCH")
    releases = [db.get(PlatformRelease, revision.studio_release_id), db.get(PlatformRelease, revision.runtime_release_id)]
    enabled = set(revision.enabled_capabilities)
    if not set(bindings.required_capabilities) <= enabled: blockers.append("CAPABILITY_DISABLED")
    for release in releases:
        if release.retired_at: blockers.append("PLATFORM_RELEASE_RETIRED")
        supported = release.document["manifest_versions"]
        if manifest and not supported["minimum"] <= manifest.manifest_schema_version <= supported["maximum"]: blockers.append("MANIFEST_VERSION_UNSUPPORTED")
        if not enabled <= set(release.document["capabilities"]): blockers.append("PLATFORM_CAPABILITY_UNSUPPORTED")
        for binding in rows:
            name, number = binding.dependency.rsplit(":v", 1)
            support = release.document["contracts"].get(name)
            if not support or not support["minimum"] <= int(number) <= support["maximum"]: blockers.append("DEPENDENCY_CONTRACT_UNSUPPORTED")
    snapshots = []
    risk = 0
    for binding in rows:
        doc = binding.document
        if binding.retired_at: blockers.append("BINDING_RETIRED")
        if binding.agent_id != version.agent_id or binding.environment != revision.environment: blockers.append("BINDING_SCOPE_INVALID")
        risk = max(risk, 2 if doc["side_effect"] != "READ_ONLY" or doc["kind"] == "TOOL" else 1)
        required = {"ENFORCEMENT"}
        if doc["assurance"] == "EQUIVALENT": required.add("EQUIVALENCE")
        if doc["assurance"] == "CONTRACT_ONLY": blockers.append("INSUFFICIENT_ASSURANCE")
        if doc["kind"] == "DATA":
            required.add("DATA_AUTHORIZATION")
            data = doc["data_access"]
            fresh_until = datetime.fromisoformat(data["observed_at"]) + timedelta(seconds=data["max_age_seconds"])
            expiry = min(expiry, fresh_until)
            if instant >= fresh_until: blockers.append("DATA_OBSERVATION_EXPIRED")
        if revision.environment == "PROD" and doc["side_effect"] != "READ_ONLY":
            required.add("PRODUCTION_TEST")
            if doc["assurance"] not in {"EXACT", "EQUIVALENT"} or doc["dependency_environment"] != "PROD": blockers.append("PRODUCTION_WRITE_ASSURANCE_REQUIRED")
        if revision.environment != "PROD" and doc["side_effect"] != "READ_ONLY" and doc["dependency_environment"] == "PROD": blockers.append("NONPRODUCTION_WRITE_ISOLATION_REQUIRED")
        accepted = []
        for kind in sorted(required):
            candidates = db.scalars(select(BindingAttestation).where(BindingAttestation.binding_id == binding.id,
                BindingAttestation.kind == kind, BindingAttestation.revoked_at.is_(None)).order_by(BindingAttestation.created_at.desc(), BindingAttestation.id.desc())).all()
            attestation = next((a for a in candidates if a.binding_digest == binding.digest and promotion.aware(a.expires_at) > instant
                and "binding.attest" in auth.permissions(db, auth.Principal(a.issued_by), version.agent_id)), None)
            if not attestation: blockers.append("REQUIRED_ATTESTATION_MISSING_OR_EXPIRED")
            else:
                expiry = min(expiry, promotion.aware(attestation.expires_at))
                accepted.append({"id": attestation.id, "kind": kind, "evidence_digest": attestation.evidence_digest,
                                 "expires_at": promotion.aware(attestation.expires_at).isoformat()})
        snapshots.append({"id": binding.id, "digest": binding.digest, "dependency": binding.dependency,
            "allowed_operations": doc["allowed_operations"], "side_effect": doc["side_effect"], "assurance": doc["assurance"], "write_policy": doc["write_policy"], "attestations": accepted})
    governed = db.get(GovernedRisk, version.id)
    if not governed or governed.target_digest != promotion.target_digest(db, version) or {"LOW": 0, "MEDIUM": 1, "HIGH": 2}[governed.risk] < risk:
        blockers.append("GOVERNED_CONTEXT_RISK_REQUIRED")
    snapshot = {"schema_version": 1, "agent_id": version.agent_id, "environment": revision.environment,
        "revision_id": revision.id, "selection_digest": revision.digest, "binding_set_digest": bindings.digest,
        "target_digest": promotion.target_digest(db, version), "bindings": snapshots,
        "platforms": [{"component": r.component, "digest": r.digest, "artifact_digest": r.artifact_digest} for r in releases],
        "enabled_capabilities": revision.enabled_capabilities}
    blockers = sorted(set(blockers))
    return {"eligible": not blockers, "fingerprint": canonical_hash({"snapshot": {k: v for k, v in snapshot.items() if k != "target_digest"}, "blockers": blockers}),
            "snapshot": snapshot, "blockers": blockers, "expires_at": expiry}


def validate(db, actor, version_id, revision_id):
    promotion.lock_governance(db)
    version = domain.get(db, AgentVersion, version_id)
    auth.require(db, actor, "binding.validate", version.agent_id)
    result = resolve(db, version, revision_id)
    row = BindingValidation(version_id=version.id, revision_id=revision_id, fingerprint=result["fingerprint"],
        outcome="PASS" if result["eligible"] else "INCOMPLETE", blockers=result["blockers"], snapshot=result["snapshot"],
        expires_at=result["expires_at"], actor=actor.name)
    db.add(row); audit(db, actor, "binding.validated", row, version.agent_id)
    return row


def context_metadata(db, version, revision_id):
    try:
        result = resolve(db, version, revision_id)
        return {"eligible": result["eligible"], "fingerprint": result["fingerprint"], "revision_id": revision_id,
                "environment": result["snapshot"]["environment"], "blockers": result["blockers"]}
    except DomainError as exc:
        if exc.status != 404: raise
        return {"eligible": False, "fingerprint": canonical_hash({"scope": "invalid", "version_id": version.id}),
                "blockers": ["CONTEXT_SCOPE_INVALID"]}


def assertion_for(db, version_id, revision_id):
    return db.scalar(select(CertificationContextAssertion).where(CertificationContextAssertion.version_id == version_id,
        CertificationContextAssertion.revision_id == revision_id).order_by(CertificationContextAssertion.created_at.desc(),
        CertificationContextAssertion.id.desc()).limit(1))


def assertion_run_ids(db, assertion):
    from .promotion_models import CertificationRecord, PolicyEvaluation, PromotionPolicyVersion
    from .promotion_policy import PolicyDocument
    cert = db.get(CertificationRecord, assertion.certificate_id)
    assessment = db.get(PolicyEvaluation, cert.assessment_id)
    policy = PolicyDocument.model_validate(db.get(PromotionPolicyVersion, assessment.policy_version_id).document)
    return promotion._run_ids(policy, promotion._selection(assertion.evidence)) + promotion._run_ids(policy, promotion._selection(assessment.evidence))


def _assertion_evidence(db, version, certificate, revision_id, run_ids):
    from .models import EvaluationRun
    from .promotion_models import PolicyEvaluation, PromotionPolicyVersion
    from .promotion_policy import PolicyDocument, evaluate
    assessment = db.get(PolicyEvaluation, certificate.assessment_id)
    policy = db.get(PromotionPolicyVersion, assessment.policy_version_id)
    document = PolicyDocument.model_validate(policy.document).model_copy(update={"context": "BOUND_V1", "context_revision_id": revision_id})
    selection = {}
    for group in document.evidence:
        runs = [db.get(EvaluationRun, id) for id in run_ids]
        matches = [r for r in runs if r and r.target_version_id == version.id and r.dataset_version_id == group.dataset_version_id
            and r.suite_version_id == group.suite_version_id and r.context_revision_id == revision_id]
        if len(matches) != 1: fail("EXACT_CONTEXT_EVIDENCE_REQUIRED")
        selection[group.id] = matches[0].id
    if set(run_ids) != set(selection.values()): fail("UNEXPECTED_CONTEXT_EVIDENCE")
    evidence = promotion._evidence(db, version, document, selection)
    outcome, gates = evaluate(document, evidence, now())
    if outcome != "PASS": fail("CONTEXT_EVIDENCE_INELIGIBLE")
    fingerprint = canonical_hash({"certificate": certificate.fingerprint, "context": revision_id, "evidence": evidence})
    deadline = min(datetime.fromisoformat(evidence[g.id]["finished_at"]) + timedelta(seconds=g.max_age_seconds) for g in document.evidence)
    for group in document.evidence:
        baseline = evidence[group.id].get("baseline")
        if baseline: deadline = min(deadline, datetime.fromisoformat(baseline["finished_at"]) + timedelta(seconds=group.max_age_seconds))
    return evidence, fingerprint, deadline


def issue_assertion(db, actor, version_id, certificate_id, revision_id, run_ids):
    from .models import PromotionRequest
    from .promotion_models import CertificationRecord, PolicyEvaluation, PromotionPolicyVersion
    from .promotion_policy import PolicyDocument
    promotion.lock_governance(db)
    version = domain.get(db, AgentVersion, version_id)
    auth.require(db, actor, "binding.context.assert", version.agent_id)
    certificate = db.get(CertificationRecord, certificate_id)
    if not certificate or certificate.version_id != version_id: fail("Resource not found", 404)
    assessment = db.get(PolicyEvaluation, certificate.assessment_id)
    request = db.get(PromotionRequest, assessment.request_id)
    if not promotion._independent(db, actor.name, db.get(Agent, version.agent_id), request): fail("INDEPENDENT_APPROVER_REQUIRED", 403)
    document = PolicyDocument.model_validate(db.get(PromotionPolicyVersion, assessment.policy_version_id).document)
    promotion._lock_runs(db, promotion._run_ids(document, promotion._selection(assessment.evidence)) + list(run_ids))
    # Baselines are included by _run_ids above; the context uses the same original policy assets.
    if not promotion._effective_certificate(db, certificate, version, now()): fail("VALID_CERTIFICATE_REQUIRED")
    validation = validate(db, actor, version_id, revision_id)
    if validation.outcome != "PASS": fail("BINDING_CONTEXT_INELIGIBLE")
    evidence, fingerprint, deadline = _assertion_evidence(db, version, certificate, revision_id, run_ids)
    row = CertificationContextAssertion(certificate_id=certificate_id, version_id=version_id, revision_id=revision_id,
        validation_id=validation.id, fingerprint=fingerprint, evidence=evidence,
        expires_at=min(promotion.aware(certificate.expires_at), promotion.aware(validation.expires_at), deadline), issued_by=actor.name)
    db.add(row); audit(db, actor, "binding.context.asserted", row, version.agent_id)
    return row


def assertion_valid(db, assertion, version, instant=None):
    from .promotion_models import CertificationRecord
    instant = instant or now()
    if assertion.revoked_at or instant >= promotion.aware(assertion.expires_at): return False
    if "binding.context.assert" not in auth.permissions(db, auth.Principal(assertion.issued_by), version.agent_id): return False
    from .models import PromotionRequest
    from .promotion_models import PolicyEvaluation
    certificate = db.get(CertificationRecord, assertion.certificate_id)
    assessment = db.get(PolicyEvaluation, certificate.assessment_id)
    request = db.get(PromotionRequest, assessment.request_id)
    if not promotion._independent(db, assertion.issued_by, db.get(Agent, version.agent_id), request): return False
    cert = db.get(CertificationRecord, assertion.certificate_id)
    if not promotion._effective_certificate(db, cert, version, instant): return False
    context = resolve(db, version, assertion.revision_id, instant=instant)
    validation = db.get(BindingValidation, assertion.validation_id)
    if not context["eligible"] or context["fingerprint"] != validation.fingerprint: return False
    try:
        _, fingerprint, _ = _assertion_evidence(db, version, cert, assertion.revision_id, list(promotion._selection(assertion.evidence).values()))
        return fingerprint == assertion.fingerprint
    except DomainError:
        return False
