"""Identity-provider-neutral permission policy backed only by persisted assignments."""
from dataclasses import dataclass

from sqlalchemy import select

from .errors import DomainError
from .models import RoleAssignment


@dataclass(frozen=True)
class Principal:
    name: str


READ = {"agent.read", "evaluation.visible.read", "evaluation.summary.read", "promotion.read", "registry.read", "promotion.policy.read", "certification.read", "binding.read", "release.read"}
ROLE_PERMISSIONS = {
    "AGENT_OWNER": READ | {"agent.create", "agent.update", "agent.delete", "version.create", "version.update", "version.delete", "evaluation.visible.run", "evaluation.visible.detail.read", "promotion.request", "rbac.builders.manage", "rbac.read", "audit.read"},
    "BUILDER": READ | {"version.create", "version.update", "version.delete", "evaluation.visible.run", "evaluation.visible.detail.read"},
    "EVALUATOR": READ | {"evaluation.assets.visible.manage", "evaluation.assets.hidden.manage", "evaluation.certification.run", "evaluation.certification.read", "evaluation.hidden.detail.read", "evaluation.run.cancel", "evaluation.run.recover", "promotion.review"},
    "AUTHENTICATED_USER": {"runtime.consume"},
    "AUDITOR": READ | {"audit.read", "rbac.read"},
}
ALL_PERMISSIONS = set().union(*ROLE_PERMISSIONS.values()) | {
    "promotion.approve", "evaluation.hidden.run", "evaluation.hidden.read",
    "rbac.manage", "policy.override", "rollback.invoke",
    "registry.publish", "registry.update", "release.manage", "release.cancel", "runtime.preview",
    "evaluation.assets.visible.manage", "evaluation.assets.hidden.manage",
    "evaluation.visible.detail.read", "evaluation.hidden.detail.read",
    "evaluation.summary.read", "evaluation.run.cancel", "evaluation.run.recover",
    "promotion.policy.manage", "promotion.assess", "promotion.exception.manage", "certification.revoke",
    "binding.manage", "binding.attest", "binding.detail.read", "binding.validate", "binding.context.assert", "platform.manage",
}
ROLE_PERMISSIONS["EVALUATOR"] |= {"promotion.assess", "binding.validate"}
ROLE_PERMISSIONS["SUPER_ADMIN"] = ALL_PERMISSIONS


def assignments(db, actor):
    return db.scalars(select(RoleAssignment).where(RoleAssignment.subject == actor.name)).all()


def roles(db, actor, agent_id=None):
    return {a.role for a in assignments(db, actor) if a.scope_type == "platform" or (agent_id is not None and a.scope_type == "agent" and a.scope_id == agent_id)}


def permissions(db, actor, agent_id=None):
    return set().union(*(assignment_permissions(a) for a in assignments(db, actor)
                         if a.scope_type == "platform" or (agent_id is not None and a.scope_id == agent_id)))


def permissions_any_scope(db, actor):
    return set().union(*(assignment_permissions(a) for a in assignments(db, actor)))


def require_any_scope(db, actor, permission):
    if permission not in permissions_any_scope(db, actor):
        raise DomainError(f"Permission required: {permission}", 403)


def assignment_permissions(assignment):
    # Platform owner is permission to create owned agents, not ownership of everyone else's.
    if assignment.scope_type == "platform" and assignment.role == "AGENT_OWNER":
        return {"agent.create"}
    result = ROLE_PERMISSIONS[assignment.role]
    return result if assignment.scope_type == "platform" else result - {"agent.create"}


def require(db, actor, permission, agent_id=None):
    if permission not in permissions(db, actor, agent_id):
        raise DomainError(f"Permission required: {permission}", 403)


def readable_agent_ids(db, actor, permission="agent.read"):
    """None denotes platform-wide access; empty access is explicitly forbidden."""
    rows = assignments(db, actor)
    if any(a.scope_type == "platform" and permission in assignment_permissions(a) for a in rows):
        return None
    ids = {a.scope_id for a in rows if a.scope_type == "agent" and permission in assignment_permissions(a)}
    if not ids:
        raise DomainError(f"Permission required: {permission}", 403)
    return ids


def require_role_management(db, actor, role, agent_id=None):
    effective = permissions(db, actor, agent_id)
    if "rbac.manage" in effective:
        return
    if agent_id is not None and role == "BUILDER" and "rbac.builders.manage" in effective:
        return
    raise DomainError("Not authorized to manage this role and scope", 403)


def owner_names(db, agent):
    owners = db.scalars(select(RoleAssignment.subject).where(
        RoleAssignment.role == "AGENT_OWNER",
        RoleAssignment.agent_id == agent.id,
    )).all()
    return set(owners) | {agent.owner}


def require_independent_approver(db, actor, agent, request):
    excluded = owner_names(db, agent) | set(request.owner_identities) | {request.requested_by}
    if request.target in {"CERTIFIED", "STAGING", "PRODUCTION"} and actor.name in excluded:
        raise DomainError("Certification and production require an independent approver", 403)


def require_review_stage(db, actor, stage, agent_id):
    require(db, actor, "promotion.review", agent_id)
    if stage != "EVALUATION":
        require(db, actor, "promotion.approve", agent_id)


def require_cancellation(db, actor, request, agent_id):
    effective = permissions(db, actor, agent_id)
    if "promotion.approve" in effective or (request.requested_by == actor.name and "promotion.request" in effective):
        return
    raise DomainError("Authorized requester or Super Admin required", 403)
