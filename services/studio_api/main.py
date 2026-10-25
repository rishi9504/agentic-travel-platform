import json
import os
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Security
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from . import domain, authorization as auth
from .database import session_factory
from .models import Agent, AgentManifestRecord, AgentVersion, AuditEvent, CapabilityRegistryEntry, PromotionDecision, PromotionRequest, PromotionReview, RoleAssignment
from . import registry
from .evaluation_api import create_router as create_evaluation_router
from .promotion_api import create_router as create_promotion_router
from .binding_api import create_router as create_binding_router
from .release_api import create_router as create_release_router
from .runtime_api import create_router as create_runtime_router, RuntimeBodyLimit


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AgentInput(Input):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""


class VersionInput(Input):
    configuration: dict | None = None
    manifest_schema_version: int | None = None
    manifest: dict | None = None

    @model_validator(mode="after")
    def exactly_one_format(self):
        if (self.configuration is None) == (self.manifest is None):
            raise ValueError("provide exactly one of configuration (legacy) or manifest")
        if self.manifest is not None and self.manifest_schema_version is None:
            raise ValueError("manifest_schema_version is required with manifest")
        if self.configuration is not None and self.manifest_schema_version is not None:
            raise ValueError("legacy configuration has no manifest_schema_version")
        return self


class ManifestInput(Input):
    manifest_schema_version: int
    manifest: dict


class PromotionInput(Input):
    target: Literal["DEV_READY", "UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION", "DEPRECATED"]


class DecisionInput(Input):
    outcome: Literal["APPROVED", "REJECTED", "CANCELLED", "EXPIRED"]
    reason: str = Field(min_length=1, max_length=4000)
    override_reason: str | None = Field(default=None, min_length=1, max_length=4000)


class RoleInput(Input):
    subject: str = Field(min_length=1, max_length=200)
    role: Literal["SUPER_ADMIN", "AGENT_OWNER", "BUILDER", "EVALUATOR", "AUTHENTICATED_USER", "AUDITOR"]


class ReviewInput(Input):
    stage: Literal["EVALUATION", "SECURITY", "PLATFORM", "COMPLIANCE"]
    outcome: Literal["APPROVED", "REJECTED", "ABSTAINED"]
    reason: str = Field(min_length=1, max_length=4000)


class RegistryStatusInput(Input):
    status: Literal["UNPUBLISHED", "DEPRECATED"]


def serialize(obj):
    values = {column.name: getattr(obj, column.name) for column in obj.__table__.columns}
    if isinstance(obj, AgentVersion) and obj.content_format == "AGENT_MANIFEST":
        values["configuration"] = None
    return {key: value.replace(tzinfo=timezone.utc) if isinstance(value, datetime) and value.tzinfo is None else value for key, value in values.items()}


def create_app(factory=None, tokens=None, capability_search=None, cors_origins=None, runtime_service=None):
    app = FastAPI(title="Studio API", version="0.4.2")
    app.add_middleware(RuntimeBodyLimit)
    factory = factory or session_factory()
    capability_search = capability_search or registry.SqlCapabilitySearch()
    # Tokens map to server-configured identities; callers cannot choose a role.
    identities = tokens if tokens is not None else json.loads(os.environ.get("STUDIO_API_TOKENS", "{}"))
    if not isinstance(identities, dict) or any(
        not isinstance(identity, dict) or set(identity) != {"name"}
        or not isinstance(identity["name"], str) or not identity["name"].strip()
        or len(identity["name"]) > 200
        for identity in identities.values()
    ):
        raise ValueError('STUDIO_API_TOKENS must map tokens to {"name": "identity"} only; roles belong in the database')

    configured_origins = cors_origins
    if configured_origins is None:
        configured_origins = json.loads(os.environ.get("STUDIO_CORS_ORIGINS", "[]"))
    if not isinstance(configured_origins, list) or any(not isinstance(origin, str) for origin in configured_origins):
        raise ValueError("STUDIO_CORS_ORIGINS must be a JSON array of origins")
    if configured_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=configured_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
        )

    bearer = HTTPBearer(auto_error=False, description="Local development or configured API bearer token")

    def principal(credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)] = None):
        identity = identities.get(credentials.credentials) if credentials and credentials.scheme.lower() == "bearer" else None
        if not identity:
            raise HTTPException(401, "Valid bearer token required", headers={"WWW-Authenticate": "Bearer"})
        return domain.Principal(**identity)

    def session():
        with factory() as db:
            with db.begin():
                yield db

    def read_agent(db, actor, id, permission="agent.read"):
        obj = domain.get(db, Agent, id)
        auth.require(db, actor, permission, id)
        return obj

    def read_version(db, actor, id):
        obj = domain.get(db, AgentVersion, id)
        auth.require(db, actor, "agent.read", obj.agent_id)
        return obj

    def read_promotion(db, actor, id):
        obj = domain.get(db, PromotionRequest, id)
        version = db.get(AgentVersion, obj.version_id)
        auth.require(db, actor, "promotion.read", version.agent_id)
        return obj

    def registry_provider_ids(db, actor, environment):
        if environment == "PROD" and "runtime.consume" in auth.permissions(db, actor):
            return None
        return auth.readable_agent_ids(db, actor, "registry.read")

    def read_registry_entry(db, actor, id):
        from .promotion_domain import lock_governance
        from .rollout_domain import entry_eligible
        lock_governance(db)
        obj = db.get(CapabilityRegistryEntry, id)
        if not obj: raise domain.DomainError("Resource not found", 404)
        if obj.environment != "PROD" or not entry_eligible(db, obj) or "runtime.consume" not in auth.permissions(db, actor):
            auth.require(db, actor, "registry.read", obj.provider_id)
        return obj

    @app.exception_handler(domain.DomainError)
    async def domain_error(request, exc):
        return JSONResponse(status_code=exc.status, content={"detail": exc.message})

    @app.exception_handler(IntegrityError)
    async def integrity_error(request, exc):
        return JSONResponse(status_code=409, content={"detail": "Conflicting resource state"})

    @app.get("/health")
    def health(db=Depends(session, scope="function")):
        db.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.post("/agents", status_code=201)
    def create_agent(body: AgentInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.create_agent(db, body.name, body.description, actor))

    @app.get("/agents")
    def agents(offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        ids = auth.readable_agent_ids(db, actor)
        query = select(Agent)
        if ids is not None:
            query = query.where(Agent.id.in_(ids))
        return [serialize(x) for x in db.scalars(query.order_by(Agent.created_at, Agent.id).offset(offset).limit(limit))]

    @app.get("/agents/{id}")
    def agent(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(read_agent(db, actor, id))

    @app.patch("/agents/{id}")
    def update_agent(id: str, body: AgentInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        obj = domain.editable_agent(db, id, actor)
        obj.name, obj.description = body.name, body.description
        domain.audit(db, actor, "agent.updated", obj)
        return serialize(obj)

    @app.delete("/agents/{id}", status_code=204)
    def delete_agent(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        from .promotion_domain import lock_governance
        lock_governance(db)
        obj = domain.editable_agent(db, id, actor, "agent.delete")
        if db.scalar(select(CapabilityRegistryEntry.id).where(
            CapabilityRegistryEntry.provider_id == id, CapabilityRegistryEntry.status == "ACTIVE"
        )):
            raise domain.DomainError("Retire active registry capabilities before archiving the agent")
        obj.archived = True
        domain.audit(db, actor, "agent.archived", obj)

    @app.post("/agents/{id}/versions", status_code=201)
    def create_version(id: str, body: VersionInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.create_version(db, id, body.configuration, actor,
                         manifest_schema_version=body.manifest_schema_version, manifest=body.manifest))

    @app.get("/agents/{id}/versions")
    def versions(id: str, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        read_agent(db, actor, id)
        return [serialize(x) for x in db.scalars(select(AgentVersion).where(AgentVersion.agent_id == id).order_by(AgentVersion.number).offset(offset).limit(limit))]

    @app.get("/versions/{id}")
    def version(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(read_version(db, actor, id))

    @app.patch("/versions/{id}")
    def update_version(id: str, body: VersionInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.edit_version(db, id, actor, body.configuration,
                         manifest_schema_version=body.manifest_schema_version, manifest=body.manifest))

    @app.get("/versions/{id}/manifest")
    def get_manifest(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        obj = read_version(db, actor, id)
        record = db.get(AgentManifestRecord, obj.id)
        if obj.content_format != "AGENT_MANIFEST" or record is None:
            raise domain.DomainError("This is an explicit legacy configuration version; create a manifest version", 409)
        agent = db.get(Agent, obj.agent_id)
        return {"agent_id": agent.id, "agent_name": agent.name, "version_id": obj.id,
                "version_number": obj.number, "lifecycle_state": obj.state, "frozen": obj.frozen,
                "manifest_schema_version": record.manifest_schema_version, "manifest": record.document}

    @app.patch("/versions/{id}/manifest")
    def update_manifest(id: str, body: ManifestInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.edit_version(db, id, actor, manifest_schema_version=body.manifest_schema_version, manifest=body.manifest))

    @app.delete("/versions/{id}", status_code=204)
    def delete_version(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        domain.edit_version(db, id, actor, delete=True)

    @app.post("/versions/{id}/promotions", status_code=201)
    def promote(id: str, body: PromotionInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.request_promotion(db, id, body.target, actor))

    @app.get("/versions/{id}/promotions")
    def history(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        read_version(db, actor, id)
        requests = db.scalars(select(PromotionRequest).where(PromotionRequest.version_id == id).order_by(PromotionRequest.created_at, PromotionRequest.id)).all()
        decisions = {x.request_id: serialize(x) for x in db.scalars(select(PromotionDecision).join(PromotionRequest, PromotionDecision.request_id == PromotionRequest.id).where(PromotionRequest.version_id == id))}
        reviews = {}
        for record in db.scalars(select(PromotionReview).join(PromotionRequest, PromotionReview.request_id == PromotionRequest.id).where(PromotionRequest.version_id == id).order_by(PromotionReview.created_at, PromotionReview.id)):
            reviews.setdefault(record.request_id, []).append(serialize(record))
        return [{**serialize(x), "decision": decisions.get(x.id), "reviews": reviews.get(x.id, [])} for x in requests]

    @app.get("/promotions/{id}")
    def promotion(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(read_promotion(db, actor, id))

    @app.post("/promotions/{id}/decision")
    def decision(id: str, body: DecisionInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.decide(db, id, body.outcome, body.reason, actor, body.override_reason))

    @app.get("/audit-events")
    def events(entity_id: str | None = None, agent_id: str | None = None, newest_first: bool = False, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        ids = auth.readable_agent_ids(db, actor, "audit.read")
        order = (AuditEvent.created_at.desc(), AuditEvent.id.desc()) if newest_first else (AuditEvent.created_at, AuditEvent.id)
        query = select(AuditEvent).order_by(*order)
        if agent_id:
            read_agent(db, actor, agent_id, "audit.read")
            query = query.where(AuditEvent.scope_type == "agent", AuditEvent.scope_id == agent_id)
        elif ids is not None:
            query = query.where(AuditEvent.scope_type == "agent", AuditEvent.scope_id.in_(ids))
        if entity_id:
            query = query.where(AuditEvent.entity_id == entity_id)
        return [serialize(x) for x in db.scalars(query.offset(offset).limit(limit))]

    @app.get("/agents/{id}/roles")
    def agent_roles(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        read_agent(db, actor, id, "rbac.read")
        return [serialize(x) for x in db.scalars(select(RoleAssignment).where(RoleAssignment.agent_id == id).order_by(RoleAssignment.created_at, RoleAssignment.id))]

    @app.post("/agents/{id}/roles", status_code=201)
    def grant_agent_role(id: str, body: RoleInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.grant_role(db, actor, body.subject, body.role, id))

    @app.delete("/agents/{id}/roles/{assignment_id}", status_code=204)
    def revoke_agent_role(id: str, assignment_id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        domain.revoke_role(db, actor, assignment_id, id)

    @app.get("/agents/{id}/permissions/me")
    def effective_permissions(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        read_agent(db, actor, id)
        return {"subject": actor.name, "agent_id": id, "roles": sorted(auth.roles(db, actor, id)), "permissions": sorted(auth.permissions(db, actor, id))}

    @app.get("/permissions/me")
    def platform_permissions(db=Depends(session, scope="function"), actor=Depends(principal)):
        return {"subject": actor.name, "roles": sorted(auth.roles(db, actor)), "permissions": sorted(auth.permissions(db, actor))}

    @app.get("/workspace-permissions/me")
    def workspace_permissions(db=Depends(session, scope="function"), actor=Depends(principal)):
        return {"subject": actor.name, "roles": sorted(auth.roles(db, actor)), "permissions": sorted(auth.permissions_any_scope(db, actor))}

    @app.get("/role-assignments")
    def platform_roles(db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require(db, actor, "rbac.manage")
        return [serialize(x) for x in db.scalars(select(RoleAssignment).where(RoleAssignment.scope_type == "platform").order_by(RoleAssignment.created_at, RoleAssignment.id))]

    @app.post("/role-assignments", status_code=201)
    def grant_platform_role(body: RoleInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.grant_role(db, actor, body.subject, body.role))

    @app.delete("/role-assignments/{id}", status_code=204)
    def revoke_platform_role(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        domain.revoke_role(db, actor, id)

    @app.post("/promotions/{id}/reviews", status_code=201)
    def record_review(id: str, body: ReviewInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.review(db, id, body.stage, body.outcome, body.reason, actor))

    @app.get("/promotions/{id}/reviews")
    def reviews(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        read_promotion(db, actor, id)
        return [serialize(x) for x in db.scalars(select(PromotionReview).where(PromotionReview.request_id == id).order_by(PromotionReview.created_at, PromotionReview.id))]

    @app.post("/versions/{id}/registry/{environment}", status_code=201)
    def publish_capabilities(id: str, environment: Literal["DEV", "UAT", "STAGING", "PROD"], db=Depends(session, scope="function"), actor=Depends(principal)):
        return [serialize(item) for item in registry.publish(db, id, environment, actor)]

    @app.get("/registry/capabilities")
    def search_capabilities(
        environment: Literal["DEV", "UAT", "STAGING", "PROD"],
        capability: str | None = None, text_query: str | None = Query(default=None, alias="text", max_length=500),
        topics: list[str] = Query(default=[]), provider_type: Literal["agent", "tool", "workflow"] | None = None,
        active_only: bool = True, limit: int = Query(20, ge=1, le=100),
        db=Depends(session, scope="function"), actor=Depends(principal),
    ):
        if environment == "PROD" and "runtime.consume" in auth.permissions(db, actor) and "registry.read" not in auth.permissions(db, actor) and not active_only:
            raise domain.DomainError("Runtime consumers may search only active Production capabilities", 403)
        provider_ids = registry_provider_ids(db, actor, environment)
        query = registry.CapabilitySearchQuery(environment=environment, capability=capability, text=text_query,
            topics=tuple(topics), provider_type=provider_type, active_only=active_only, limit=limit,
            provider_ids=None if provider_ids is None else frozenset(provider_ids))
        return [item.as_dict() for item in capability_search.search(db, query)]

    @app.get("/registry/capabilities/{environment}/{capability_key}")
    def current_capability(environment: Literal["DEV", "UAT", "STAGING", "PROD"], capability_key: str,
                           db=Depends(session, scope="function"), actor=Depends(principal)):
        provider_ids = registry_provider_ids(db, actor, environment)
        items = capability_search.search(db, registry.CapabilitySearchQuery(environment=environment,
            capability=capability_key, limit=1, provider_ids=None if provider_ids is None else frozenset(provider_ids)))
        if not items:
            raise domain.DomainError("Resource not found", 404)
        return items[0].as_dict()

    @app.get("/registry/entries/{id}")
    def registry_entry(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(read_registry_entry(db, actor, id))

    @app.post("/registry/entries/{id}/status")
    def registry_status(id: str, body: RegistryStatusInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(registry.change_status(db, id, body.status, actor))

    app.include_router(create_evaluation_router(session, principal))
    app.include_router(create_promotion_router(session, principal))
    app.include_router(create_binding_router(session, principal))
    app.include_router(create_release_router(session, principal))
    app.include_router(create_runtime_router(factory, principal, runtime_service))

    return app


app = create_app()
