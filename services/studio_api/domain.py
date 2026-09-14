from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Agent, AgentVersion, AuditEvent, PromotionDecision, PromotionRequest, PromotionReview, RoleAssignment
from . import authorization as auth
from .authorization import Principal
from .errors import DomainError

NEXT = dict(zip(
    ["DRAFT", "DEV_READY", "UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION"],
    ["DEV_READY", "UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION", "DEPRECATED"],
))


def get(db, model, id):
    obj = db.scalar(select(model).where(model.id == id).with_for_update())
    if obj is None:
        raise DomainError("Resource not found", 404)
    return obj


def audit(db, actor, action, obj, **details):
    db.flush()
    agent_id = details.pop("agent_id", None)
    if isinstance(obj, Agent):
        agent_id = obj.id
    elif isinstance(obj, AgentVersion):
        agent_id = obj.agent_id
    elif isinstance(obj, RoleAssignment):
        agent_id = obj.agent_id
    elif isinstance(obj, PromotionRequest):
        agent_id = db.get(AgentVersion, obj.version_id).agent_id
    scope_type, scope_id = ("agent", agent_id) if agent_id else ("platform", "*")
    db.add(AuditEvent(actor=actor.name, action=action, entity_id=str(obj.id), scope_type=scope_type, scope_id=scope_id,
                      details={**details, "scope_type": scope_type, "scope_id": scope_id}))


def editable_agent(db, id, actor, permission="agent.update"):
    agent = get(db, Agent, id)
    auth.require(db, actor, permission, id)
    if agent.archived:
        raise DomainError("Agent is archived")
    return agent


def create_version(db: Session, agent_id, configuration, actor):
    editable_agent(db, agent_id, actor, "version.create")  # Parent lock serializes version numbering.
    number = db.scalar(select(func.coalesce(func.max(AgentVersion.number), 0)).where(AgentVersion.agent_id == agent_id)) + 1
    version = AgentVersion(agent_id=agent_id, number=number, configuration=configuration)
    db.add(version)
    audit(db, actor, "version.created", version)
    return version


def edit_version(db, id, actor, configuration=None, delete=False):
    version = get(db, AgentVersion, id)
    editable_agent(db, version.agent_id, actor, "version.delete" if delete else "version.update")
    if version.frozen:
        raise DomainError("Submitted versions are immutable; create a new version")
    if delete:
        audit(db, actor, "version.deleted", version)
        db.delete(version)
    else:
        version.configuration = configuration
        audit(db, actor, "version.updated", version)
    return version


def request_promotion(db, id, target, actor):
    version = get(db, AgentVersion, id)
    agent = editable_agent(db, version.agent_id, actor, "promotion.request")
    if NEXT.get(version.state) != target:
        raise DomainError("Illegal lifecycle transition")
    if db.scalar(select(PromotionRequest.id).where(PromotionRequest.version_id == id, PromotionRequest.status == "PENDING")):
        raise DomainError("A promotion is already pending")
    version.frozen = True
    request = PromotionRequest(version_id=id, source=version.state, target=target, requested_by=actor.name,
                               owner_identities=sorted(auth.owner_names(db, agent)))
    db.add(request)
    audit(db, actor, "promotion.requested", request, version_id=id, source=version.state, target=target)
    return request


def decide(db, id, outcome, reason, actor, override_reason=None):
    # Always lock version before request, matching submission's locking order.
    request = db.get(PromotionRequest, id)
    if request is None:
        raise DomainError("Resource not found", 404)
    version = get(db, AgentVersion, request.version_id)
    request = db.scalar(select(PromotionRequest).where(PromotionRequest.id == id).with_for_update().execution_options(populate_existing=True))
    agent = get(db, Agent, version.agent_id)
    if outcome == "CANCELLED":
        auth.require_cancellation(db, actor, request, agent.id)
    else:
        auth.require(db, actor, "promotion.approve", agent.id)
    if outcome not in {"APPROVED", "REJECTED", "CANCELLED", "EXPIRED"} or not reason.strip():
        raise DomainError("Invalid decision", 422)
    if override_reason is not None:
        auth.require(db, actor, "policy.override", agent.id)
        if outcome != "APPROVED" or not override_reason.strip():
            raise DomainError("An override requires approval and a reason", 422)
    if request.status != "PENDING":
        raise DomainError("Promotion is already resolved")
    if outcome == "APPROVED":
        if agent.archived or version.state != request.source or NEXT.get(version.state) != request.target:
            raise DomainError("Promotion is no longer valid")
        auth.require_independent_approver(db, actor, agent, request)
        rejected_review = db.scalar(select(PromotionReview.id).where(PromotionReview.request_id == id, PromotionReview.outcome == "REJECTED"))
        if rejected_review and override_reason is None:
            raise DomainError("A rejected review requires an explicit policy override")
        version.state = request.target
    if override_reason is not None:
        audit(db, actor, "policy.override", request, reason=override_reason, policy="review_rejection_veto")
    request.status = outcome
    db.add(PromotionDecision(request_id=id, outcome=outcome, actor=actor.name, reason=reason))
    audit(db, actor, "promotion." + outcome.lower(), request, version_id=version.id, source=request.source, target=request.target, reason=reason)
    return request


def create_agent(db, name, description, actor):
    auth.require(db, actor, "agent.create")
    agent = Agent(name=name, description=description, owner=actor.name)
    db.add(agent)
    audit(db, actor, "agent.created", agent)
    assignment = RoleAssignment(subject=actor.name, role="AGENT_OWNER", scope_type="agent", scope_id=agent.id, agent_id=agent.id)
    db.add(assignment)
    audit(db, actor, "role.granted", assignment, subject=actor.name, role=assignment.role)
    return agent


def grant_role(db, actor, subject, role, agent_id=None):
    auth.require_role_management(db, actor, role, agent_id)
    if role not in auth.ROLE_PERMISSIONS or not subject.strip() or (role == "SUPER_ADMIN" and agent_id):
        raise DomainError("Invalid role assignment", 422)
    if agent_id:
        get(db, Agent, agent_id)
    assignment = RoleAssignment(subject=subject, role=role, scope_type="agent" if agent_id else "platform", scope_id=agent_id or "*", agent_id=agent_id)
    db.add(assignment)
    audit(db, actor, "role.granted", assignment, subject=subject, role=role)
    return assignment


def revoke_role(db, actor, id, agent_id=None):
    assignment = get(db, RoleAssignment, id)
    if assignment.agent_id != agent_id:
        raise DomainError("Role assignment not found in this scope", 404)
    auth.require_role_management(db, actor, assignment.role, agent_id)
    audit(db, actor, "role.revoked", assignment, subject=assignment.subject, role=assignment.role)
    db.delete(assignment)


def review(db, id, stage, outcome, reason, actor):
    request = db.get(PromotionRequest, id)
    if request is None:
        raise DomainError("Resource not found", 404)
    version = get(db, AgentVersion, request.version_id)
    request = db.scalar(select(PromotionRequest).where(PromotionRequest.id == id).with_for_update().execution_options(populate_existing=True))
    auth.require_review_stage(db, actor, stage, version.agent_id)
    if request.status != "PENDING":
        raise DomainError("Promotion is already resolved")
    if stage not in {"EVALUATION", "SECURITY", "PLATFORM", "COMPLIANCE"} or outcome not in {"APPROVED", "REJECTED", "ABSTAINED"} or not reason.strip():
        raise DomainError("Invalid review", 422)
    record = PromotionReview(request_id=id, stage=stage, outcome=outcome, actor=actor.name, reason=reason)
    db.add(record)
    audit(db, actor, "promotion.review_recorded", record, agent_id=version.agent_id, request_id=id, stage=stage, outcome=outcome, reason=reason)
    return record


def evaluation_hook(db, id, kind, actor):
    version = get(db, AgentVersion, id)
    if kind not in {"visible", "certification", "hidden"}:
        raise DomainError("Unknown evaluation hook", 422)
    auth.require(db, actor, f"evaluation.{kind}.run", version.agent_id)
    audit(db, actor, "evaluation.hook_invoked", version, kind=kind)
    return {"version_id": id, "kind": kind, "status": "NOT_IMPLEMENTED"}
