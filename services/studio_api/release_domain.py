"""Local release authority. Governance precedes version/request/agent/run locks."""
from datetime import timedelta
from uuid import uuid4
from sqlalchemy import select
from . import authorization as auth, domain, binding_domain as binding, promotion_domain as promotion
from .errors import DomainError
from .evaluation_domain import canonical_hash
from .models import Agent, AgentVersion, PromotionRequest, PromotionDecision
from .binding_models import EnvironmentSelectionRevision, CertificationContextAssertion
from .promotion_models import PolicyActivation, PolicyEvaluation, GovernedRisk
from .promotion_policy import PolicyDocument
from .release_models import EnvironmentRelease, ReleaseExecution, ReleaseEvent, ReleaseSmokeEvidence

TARGET = {"DEV": "DEV_READY", "UAT": "UAT_READY", "STAGING": "STAGING", "PROD": "PRODUCTION"}
TERMINAL = {"READY", "FAILED", "CANCELLED"}


def fail(code, status=409): raise DomainError(code, status)


def event(db, release, kind, actor, details=None):
    db.add(ReleaseEvent(release_id=release.id, kind=kind, actor=actor, details=details or {}))


def authority(db, version_id, env, revision_id, approval_id, assertion_id, requester):
    if env not in TARGET: fail("INVALID_RELEASE_ENVIRONMENT", 422)
    version = domain.get(db, AgentVersion, version_id)
    request = domain.get(db, PromotionRequest, approval_id)
    agent = domain.get(db, Agent, version.agent_id)
    if agent.archived or not version.frozen or version.state == "DEPRECATED": fail("RELEASE_TARGET_INELIGIBLE")
    if request.version_id != version.id or request.target != TARGET[env] or request.status != "APPROVED": fail("APPROVED_ENVIRONMENT_MILESTONE_REQUIRED")
    context = binding.resolve(db, version, revision_id)
    if not context["eligible"] or context['snapshot']['environment'] != env: fail("RELEASE_CONTEXT_INELIGIBLE")
    risk = db.get(GovernedRisk, version.id)
    if not risk or "promotion.policy.manage" not in auth.permissions(db, auth.Principal(risk.approved_by), agent.id): fail("RELEASE_RISK_AUTHORITY_INVALID")
    if "release.manage" not in auth.permissions(db, auth.Principal(requester), agent.id): fail("RELEASE_REQUESTER_UNAUTHORIZED", 403)
    if env != "DEV":
        if not promotion._independent(db, requester, agent, request): fail("INDEPENDENT_RELEASE_AUTHORIZER_REQUIRED", 403)
        policy = promotion._policy(db, request, version)
        if not policy: fail("RELEASE_POLICY_REQUIRED")
        document = PolicyDocument.model_validate(policy.document)
        activation = db.get(PolicyActivation, f"{request.target}:{document.risk}:{agent.id}")
        if document.context != "BOUND_V1" or document.context_revision_id != revision_id or not activation or activation.policy_version_id != policy.id: fail("CURRENT_BOUND_RELEASE_POLICY_REQUIRED")
        assessment = db.scalar(select(PolicyEvaluation).where(PolicyEvaluation.request_id == request.id)
            .order_by(PolicyEvaluation.created_at.desc(), PolicyEvaluation.id.desc()).limit(1))
        assertion = db.get(CertificationContextAssertion, assertion_id) if assertion_id else None
        if not assessment or not assertion or assertion.version_id != version.id or assertion.revision_id != revision_id: fail("RELEASE_CONTEXT_ASSERTION_REQUIRED")
        promotion._lock_runs(db, promotion._run_ids(document, promotion._selection(assessment.evidence)) + binding.assertion_run_ids(db, assertion))
        if not promotion._fresh_assessment(db, assessment, version, policy, promotion.utcnow()) or not binding.assertion_valid(db, assertion, version): fail("RELEASE_EVIDENCE_INVALID")
        decision = db.scalar(select(PromotionDecision).where(PromotionDecision.request_id == request.id))
        if not decision or "promotion.approve" not in auth.permissions(db, auth.Principal(decision.actor), agent.id) or not promotion._independent(db, decision.actor, agent, request): fail("RELEASE_APPROVAL_AUTHORITY_INVALID")
    decision = db.scalar(select(PromotionDecision).where(PromotionDecision.request_id == request.id))
    if not decision or "promotion.approve" not in auth.permissions(db, auth.Principal(decision.actor), agent.id): fail("RELEASE_APPROVAL_AUTHORITY_INVALID")
    # Reuse original review/exception/independence checks without issuing another
    # certificate or trying to replay the lifecycle state transition.
    promotion.authorize_approval(db, auth.Principal(decision.actor), request, version, agent, issue=False)
    return version, context


def eligible(db, release):
    version, context = authority(db, release.version_id, release.environment, release.revision_id, release.approval_id, release.assertion_id, release.requested_by)
    if promotion.target_digest(db, version) != release.intent['target_digest'] or context['fingerprint'] != release.intent['context_fingerprint']: fail("RELEASE_INTENT_DRIFT")
    return context


def create(db, actor, version_id, env, revision_id, approval_id, assertion_id=None):
    promotion.lock_governance(db)
    version = domain.get(db, AgentVersion, version_id)
    auth.require(db, actor, "release.manage", version.agent_id)
    version, context = authority(db, version_id, env, revision_id, approval_id, assertion_id, actor.name)
    intent = {"schema_version": 1, "version_id": version.id, "agent_id": version.agent_id, "environment": env,
        "revision_id": revision_id, "approval_id": approval_id, "assertion_id": assertion_id,
        "target_digest": promotion.target_digest(db, version), "context_fingerprint": context['fingerprint'],
        "binding_context": context['snapshot'], "adapter": "fake.release.v1", "assurance": "LOCAL_SIMULATED", "customer_allocation": 0}
    from .release_models import RolloutAssignment, RolloutRevision
    selection = db.get(EnvironmentSelectionRevision, revision_id)
    pointer = db.get(RolloutAssignment, (version.agent_id, env))
    previous = db.get(RolloutRevision, pointer.revision_id) if pointer else None
    intent.update(binding_set_id=selection.binding_set_id, studio_release_id=selection.studio_release_id,
        runtime_release_id=selection.runtime_release_id, previous_release_id=previous.primary_id if previous else None)
    if env != "DEV":
        request = db.get(PromotionRequest, approval_id)
        policy = promotion._policy(db, request, version)
        assessment = db.scalar(select(PolicyEvaluation).where(PolicyEvaluation.request_id == approval_id)
            .order_by(PolicyEvaluation.created_at.desc(), PolicyEvaluation.id.desc()).limit(1))
        assertion = db.get(CertificationContextAssertion, assertion_id)
        intent["authority"] = {"policy_version_id": policy.id, "policy_hash": policy.content_hash,
            "assessment_id": assessment.id, "evidence_fingerprint": assessment.fingerprint, "certificate_id": assertion.certificate_id}
    release = EnvironmentRelease(agent_id=version.agent_id, version_id=version.id, environment=env, revision_id=revision_id,
        approval_id=approval_id, assertion_id=assertion_id, intent=intent, digest=canonical_hash(intent), requested_by=actor.name,
        deadline_at=promotion.utcnow() + timedelta(minutes=10))
    db.add(release); db.flush()
    db.add(ReleaseExecution(release_id=release.id, operation_id=str(uuid4()), next_attempt_at=promotion.utcnow()))
    event(db, release, "REQUESTED", actor.name)
    promotion._audit(db, actor, "release.requested", release, version.agent_id)
    return release


def cancel(db, actor, id):
    promotion.lock_governance(db)
    release = domain.get(db, EnvironmentRelease, id)
    auth.require(db, actor, "release.cancel", release.agent_id)
    work = db.get(ReleaseExecution, id)
    if work.state == "CANCELLED": return release
    if work.state in TERMINAL: fail("RELEASE_ALREADY_RESOLVED")
    work.state = "CANCELLED"; work.fence += 1; work.lease_until = None
    event(db, release, "CANCELLED", actor.name)
    promotion._audit(db, actor, "release.cancelled", release, release.agent_id)
    return release


def claim(db, *, instant=None):
    promotion.lock_governance(db)
    instant = instant or promotion.utcnow()
    work = db.scalar(select(ReleaseExecution).where(ReleaseExecution.state.in_(["QUEUED", "RUNNING"]),
        ReleaseExecution.next_attempt_at <= instant,
        (ReleaseExecution.lease_until.is_(None)) | (ReleaseExecution.lease_until <= instant))
        .order_by(ReleaseExecution.next_attempt_at, ReleaseExecution.release_id).limit(1))
    if not work: return None
    release = domain.get(db, EnvironmentRelease, work.release_id)
    try:
        if instant >= promotion.aware(release.deadline_at) or work.attempts >= 3: fail("RELEASE_EXECUTION_EXHAUSTED")
        eligible(db, release)
    except DomainError as exc:
        work.state = "FAILED"; work.lease_until = None
        event(db, release, "FAILED", "system:release", {"blocker": exc.message})
        return {"terminal": True}
    work.fence += 1; work.attempts += 1; work.state = "RUNNING"
    work.lease_until = min(instant + timedelta(seconds=30), promotion.aware(release.deadline_at))
    event(db, release, "VALIDATING", "system:release", {"phase": work.phase, "fence": work.fence})
    return {"release_id": release.id, "intent_digest": release.digest, "operation_id": work.operation_id,
        "fence": work.fence, "phase": work.phase, "context_fingerprint": release.intent['context_fingerprint'],
        "deadline_at": promotion.aware(release.deadline_at).isoformat(), "lease_until": promotion.aware(work.lease_until).isoformat()}


def accept(db, observation, *, instant=None):
    promotion.lock_governance(db)
    instant = instant or promotion.utcnow()
    work = db.get(ReleaseExecution, observation['release_id'])
    if not work: return False
    release = domain.get(db, EnvironmentRelease, work.release_id)
    matching = (work.state == "RUNNING" and work.operation_id == observation['operation_id'] and work.fence == observation['fence']
        and work.phase == observation['phase'] and release.digest == observation['intent_digest']
        and work.lease_until and instant < promotion.aware(work.lease_until) and instant < promotion.aware(release.deadline_at)
        and observation.get('context_fingerprint') == release.intent['context_fingerprint'])
    if not matching:
        event(db, release, "STALE_RESULT_REJECTED", "system:release")
        return False
    try: eligible(db, release)
    except DomainError as exc:
        work.state = "FAILED"; work.lease_until = None
        event(db, release, "FAILED", "system:release", {"blocker": exc.message})
        return False
    outcome = observation.get('outcome')
    if outcome not in {"PASS", "FAIL", "RETRY"}: fail("INVALID_CONTROLLER_RESULT", 422)
    work.lease_until = None
    work.observed = {"phase": work.phase, "outcome": outcome, "assurance": "LOCAL_SIMULATED"}
    if outcome == "RETRY":
        work.state = "QUEUED" if work.attempts < 3 else "FAILED"
        work.next_attempt_at = instant + timedelta(seconds=2 ** work.attempts)
        event(db, release, "RETRY" if work.state == "QUEUED" else "FAILED", "system:release")
    elif work.phase == "DEPLOY" and outcome == "PASS":
        work.phase = "SMOKE"; work.state = "QUEUED"; work.attempts = 0; work.next_attempt_at = instant
        event(db, release, "DEPLOY_OBSERVED", "system:release", work.observed)
    else:
        if work.phase == "SMOKE":
            db.add(ReleaseSmokeEvidence(release_id=release.id, fence=work.fence, intent_digest=release.digest,
                context_fingerprint=release.intent['context_fingerprint'], outcome=outcome,
                evidence={"adapter": "fake.smoke.v1", "identity": "ref:local/restricted-smoke", "customer_allocation": 0, "simulated": True}))
        work.state = "READY" if outcome == "PASS" else "FAILED"
        event(db, release, work.state, "system:release", work.observed)
    return True
