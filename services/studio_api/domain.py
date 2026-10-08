from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Agent, AgentManifestRecord, AgentVersion, AuditEvent, CapabilityRegistryEntry, PromotionDecision, PromotionRequest, PromotionReview, RoleAssignment
from . import authorization as auth
from .authorization import Principal
from .errors import DomainError
from .manifest import validate_manifest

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


def _version_content(configuration, manifest_schema_version, manifest):
    if (configuration is None) == (manifest is None):
        raise DomainError("Provide exactly one of configuration (legacy) or manifest", 422)
    if manifest is not None:
        try:
            manifest = validate_manifest(manifest_schema_version, manifest).model_dump(mode="json")
        except ValueError as exc:
            raise DomainError(str(exc), 422) from exc
    elif manifest_schema_version is not None:
        raise DomainError("Legacy configuration has no manifest schema version", 422)
    return configuration, manifest_schema_version, manifest


def create_version(db: Session, agent_id, configuration=None, actor=None, *, manifest_schema_version=None, manifest=None):
    editable_agent(db, agent_id, actor, "version.create")  # Parent lock serializes version numbering.
    configuration, manifest_schema_version, manifest = _version_content(configuration, manifest_schema_version, manifest)
    number = db.scalar(select(func.coalesce(func.max(AgentVersion.number), 0)).where(AgentVersion.agent_id == agent_id)) + 1
    version = AgentVersion(agent_id=agent_id, number=number, configuration=configuration or {},
                           content_format="AGENT_MANIFEST" if manifest is not None else "LEGACY_CONFIGURATION")
    db.add(version)
    db.flush()
    if manifest is not None:
        db.add(AgentManifestRecord(version_id=version.id, manifest_schema_version=manifest_schema_version, document=manifest))
    audit(db, actor, "manifest.created" if manifest is not None else "version.created", version,
          manifest_schema_version=manifest_schema_version, legacy=manifest is None)
    return version


def edit_version(db, id, actor, configuration=None, delete=False, *, manifest_schema_version=None, manifest=None):
    version = get(db, AgentVersion, id)
    editable_agent(db, version.agent_id, actor, "version.delete" if delete else "version.update")
    if version.frozen:
        raise DomainError("Submitted versions are immutable; create a new version")
    if delete:
        record = db.get(AgentManifestRecord, version.id)
        if record is not None:
            db.delete(record)
        audit(db, actor, "version.deleted", version)
        db.delete(version)
    else:
        configuration, manifest_schema_version, manifest = _version_content(configuration, manifest_schema_version, manifest)
        version.configuration = configuration or {}
        version.content_format = "AGENT_MANIFEST" if manifest is not None else "LEGACY_CONFIGURATION"
        record = db.get(AgentManifestRecord, version.id)
        if manifest is None and record is not None:
            db.delete(record)
        elif manifest is not None and record is None:
            db.add(AgentManifestRecord(version_id=version.id, manifest_schema_version=manifest_schema_version, document=manifest))
        elif manifest is not None:
            record.manifest_schema_version = manifest_schema_version
            record.document = manifest
        audit(db, actor, "manifest.updated" if manifest is not None else "version.updated", version,
              manifest_schema_version=manifest_schema_version, legacy=manifest is None)
    return version


def request_promotion(db, id, target, actor):
    from . import promotion_domain as promotion
    promotion.lock_governance(db)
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
    promotion.bind_request(db, request, version)
    return request


def decide(db, id, outcome, reason, actor, override_reason=None, *, preview=False):
    from . import promotion_domain as promotion
    promotion.lock_governance(db)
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
        if rejected_review and request.target in promotion.GOVERNED:
            raise DomainError("A rejected review requires a new promotion request")
        promotion.authorize_approval(db, actor, request, version, agent, issue=not preview)
        if preview: return request
        version.state = request.target
        if request.target == "DEPRECATED":
            entries = db.scalars(select(CapabilityRegistryEntry).where(
                CapabilityRegistryEntry.version_id == version.id,
                CapabilityRegistryEntry.status == "ACTIVE",
            ).with_for_update()).all()
            for entry in entries:
                entry.status = "DEPRECATED"
                entry.active_slot = None
                entry.ended_at = datetime.now(timezone.utc)
                audit(db, actor, "registry.deprecated", entry, agent_id=agent.id,
                      environment=entry.environment, capability_key=entry.capability_key,
                      reason="provider_version_deprecated")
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
    from .promotion_domain import lock_governance
    lock_governance(db)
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
    from .promotion_domain import lock_governance
    lock_governance(db)
    assignment = get(db, RoleAssignment, id)
    if assignment.agent_id != agent_id:
        raise DomainError("Role assignment not found in this scope", 404)
    auth.require_role_management(db, actor, assignment.role, agent_id)
    audit(db, actor, "role.revoked", assignment, subject=assignment.subject, role=assignment.role)
    db.delete(assignment)


def review(db, id, stage, outcome, reason, actor):
    from .promotion_domain import lock_governance
    lock_governance(db)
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
