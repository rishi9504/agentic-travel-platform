import json
import os
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from . import domain, authorization as auth
from .database import session_factory
from .models import Agent, AgentVersion, AuditEvent, PromotionDecision, PromotionRequest, PromotionReview, RoleAssignment


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AgentInput(Input):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""


class VersionInput(Input):
    configuration: dict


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


def serialize(obj):
    values = {column.name: getattr(obj, column.name) for column in obj.__table__.columns}
    return {key: value.replace(tzinfo=timezone.utc) if isinstance(value, datetime) and value.tzinfo is None else value for key, value in values.items()}


def create_app(factory=None, tokens=None):
    app = FastAPI(title="Studio API", version="0.1.0")
    factory = factory or session_factory()
    # Tokens map to server-configured identities; callers cannot choose a role.
    identities = tokens if tokens is not None else json.loads(os.environ.get("STUDIO_API_TOKENS", "{}"))
    if not isinstance(identities, dict) or any(
        not isinstance(identity, dict) or set(identity) != {"name"}
        or not isinstance(identity["name"], str) or not identity["name"].strip()
        or len(identity["name"]) > 200
        for identity in identities.values()
    ):
        raise ValueError('STUDIO_API_TOKENS must map tokens to {"name": "identity"} only; roles belong in the database')

    def principal(authorization: Annotated[str | None, Header()] = None):
        identity = identities.get(authorization.removeprefix("Bearer ")) if authorization and authorization.startswith("Bearer ") else None
        if not identity:
            raise HTTPException(401, "Valid bearer token required")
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
        obj = domain.editable_agent(db, id, actor, "agent.delete")
        obj.archived = True
        domain.audit(db, actor, "agent.archived", obj)

    @app.post("/agents/{id}/versions", status_code=201)
    def create_version(id: str, body: VersionInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.create_version(db, id, body.configuration, actor))

    @app.get("/agents/{id}/versions")
    def versions(id: str, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        read_agent(db, actor, id)
        return [serialize(x) for x in db.scalars(select(AgentVersion).where(AgentVersion.agent_id == id).order_by(AgentVersion.number).offset(offset).limit(limit))]

    @app.get("/versions/{id}")
    def version(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(read_version(db, actor, id))

    @app.patch("/versions/{id}")
    def update_version(id: str, body: VersionInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.edit_version(db, id, actor, body.configuration))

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
    def events(entity_id: str | None = None, agent_id: str | None = None, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        ids = auth.readable_agent_ids(db, actor, "audit.read")
        query = select(AuditEvent).order_by(AuditEvent.created_at, AuditEvent.id)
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

    @app.post("/versions/{id}/evaluations/{kind}")
    def evaluation(id: str, kind: Literal["visible", "certification", "hidden"], db=Depends(session, scope="function"), actor=Depends(principal)):
        return domain.evaluation_hook(db, id, kind, actor)

    return app


app = create_app()
