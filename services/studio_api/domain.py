from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Agent, AgentVersion, AuditEvent, PromotionDecision, PromotionRequest

NEXT = dict(zip(
    ["DRAFT", "DEV_READY", "UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION"],
    ["DEV_READY", "UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION", "DEPRECATED"],
))


class DomainError(Exception):
    def __init__(self, message, status=409):
        self.message, self.status = message, status


@dataclass
class Principal:
    name: str
    role: str


def get(db, model, id):
    obj = db.scalar(select(model).where(model.id == id).with_for_update())
    if obj is None:
        raise DomainError("Resource not found", 404)
    return obj


def owner_access(agent, actor):
    if actor.role != "admin" and not (actor.role == "owner" and actor.name == agent.owner):
        raise DomainError("Owner or admin required", 403)


def audit(db, actor, action, obj, **details):
    db.flush()
    db.add(AuditEvent(actor=actor.name, action=action, entity_id=obj.id, details=details))


def editable_agent(db, id, actor):
    agent = get(db, Agent, id)
    owner_access(agent, actor)
    if agent.archived:
        raise DomainError("Agent is archived")
    return agent


def create_version(db: Session, agent_id, configuration, actor):
    editable_agent(db, agent_id, actor)  # Parent lock serializes version numbering.
    number = db.scalar(select(func.coalesce(func.max(AgentVersion.number), 0)).where(AgentVersion.agent_id == agent_id)) + 1
    version = AgentVersion(agent_id=agent_id, number=number, configuration=configuration)
    db.add(version)
    audit(db, actor, "version.created", version)
    return version


def edit_version(db, id, actor, configuration=None, delete=False):
    version = get(db, AgentVersion, id)
    editable_agent(db, version.agent_id, actor)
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
    editable_agent(db, version.agent_id, actor)
    if NEXT.get(version.state) != target:
        raise DomainError("Illegal lifecycle transition")
    if db.scalar(select(PromotionRequest.id).where(PromotionRequest.version_id == id, PromotionRequest.status == "PENDING")):
        raise DomainError("A promotion is already pending")
    version.frozen = True
    request = PromotionRequest(version_id=id, source=version.state, target=target, requested_by=actor.name)
    db.add(request)
    audit(db, actor, "promotion.requested", request, version_id=id, source=version.state, target=target)
    return request


def decide(db, id, outcome, reason, actor):
    # Always lock version before request, matching submission's locking order.
    request = db.get(PromotionRequest, id)
    if request is None:
        raise DomainError("Resource not found", 404)
    version = get(db, AgentVersion, request.version_id)
    request = db.scalar(select(PromotionRequest).where(PromotionRequest.id == id).with_for_update().execution_options(populate_existing=True))
    agent = get(db, Agent, version.agent_id)
    if outcome == "CANCELLED":
        if actor.name != request.requested_by and actor.role != "admin":
            raise DomainError("Requester or admin required", 403)
    elif actor.role != "admin":
        raise DomainError("Admin required", 403)
    if request.status != "PENDING":
        raise DomainError("Promotion is already resolved")
    if outcome == "APPROVED":
        if agent.archived or version.state != request.source or NEXT.get(version.state) != request.target:
            raise DomainError("Promotion is no longer valid")
        if request.target == "PRODUCTION" and actor.name in {agent.owner, request.requested_by}:
            raise DomainError("Production requires an independent approver", 403)
        version.state = request.target
    request.status = outcome
    db.add(PromotionDecision(request_id=id, outcome=outcome, actor=actor.name, reason=reason))
    audit(db, actor, "promotion." + outcome.lower(), request, version_id=version.id, source=request.source, target=request.target, reason=reason)
    return request
