import json
import os
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from . import domain
from .database import session_factory
from .models import Agent, AgentVersion, AuditEvent, PromotionDecision, PromotionRequest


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


def serialize(obj):
    values = {column.name: getattr(obj, column.name) for column in obj.__table__.columns}
    return {key: value.replace(tzinfo=timezone.utc) if isinstance(value, datetime) and value.tzinfo is None else value for key, value in values.items()}


def create_app(factory=None, tokens=None):
    app = FastAPI(title="Studio API", version="0.1.0")
    factory = factory or session_factory()
    # Tokens map to server-configured identities; callers cannot choose a role.
    identities = tokens if tokens is not None else json.loads(os.environ.get("STUDIO_API_TOKENS", "{}"))

    def principal(authorization: Annotated[str | None, Header()] = None):
        identity = identities.get(authorization.removeprefix("Bearer ")) if authorization and authorization.startswith("Bearer ") else None
        if not identity:
            raise HTTPException(401, "Valid bearer token required")
        return domain.Principal(**identity)

    def session():
        with factory() as db:
            with db.begin():
                yield db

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
        if actor.role not in {"owner", "admin"}:
            raise domain.DomainError("Owner or admin required", 403)
        agent = Agent(**body.model_dump(), owner=actor.name)
        db.add(agent)
        domain.audit(db, actor, "agent.created", agent)
        return serialize(agent)

    @app.get("/agents")
    def agents(offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        return [serialize(x) for x in db.scalars(select(Agent).order_by(Agent.created_at, Agent.id).offset(offset).limit(limit))]

    @app.get("/agents/{id}")
    def agent(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.get(db, Agent, id))

    @app.patch("/agents/{id}")
    def update_agent(id: str, body: AgentInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        obj = domain.editable_agent(db, id, actor)
        obj.name, obj.description = body.name, body.description
        domain.audit(db, actor, "agent.updated", obj)
        return serialize(obj)

    @app.delete("/agents/{id}", status_code=204)
    def delete_agent(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        obj = domain.editable_agent(db, id, actor)
        obj.archived = True
        domain.audit(db, actor, "agent.archived", obj)

    @app.post("/agents/{id}/versions", status_code=201)
    def create_version(id: str, body: VersionInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.create_version(db, id, body.configuration, actor))

    @app.get("/agents/{id}/versions")
    def versions(id: str, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        domain.get(db, Agent, id)
        return [serialize(x) for x in db.scalars(select(AgentVersion).where(AgentVersion.agent_id == id).order_by(AgentVersion.number).offset(offset).limit(limit))]

    @app.get("/versions/{id}")
    def version(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.get(db, AgentVersion, id))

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
        domain.get(db, AgentVersion, id)
        requests = db.scalars(select(PromotionRequest).where(PromotionRequest.version_id == id).order_by(PromotionRequest.created_at, PromotionRequest.id)).all()
        decisions = {x.request_id: serialize(x) for x in db.scalars(select(PromotionDecision).join(PromotionRequest, PromotionDecision.request_id == PromotionRequest.id).where(PromotionRequest.version_id == id))}
        return [{**serialize(x), "decision": decisions.get(x.id)} for x in requests]

    @app.get("/promotions/{id}")
    def promotion(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.get(db, PromotionRequest, id))

    @app.post("/promotions/{id}/decision")
    def decision(id: str, body: DecisionInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return serialize(domain.decide(db, id, body.outcome, body.reason, actor))

    @app.get("/audit-events")
    def events(entity_id: str | None = None, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        query = select(AuditEvent).order_by(AuditEvent.created_at, AuditEvent.id)
        if entity_id:
            query = query.where(AuditEvent.entity_id == entity_id)
        return [serialize(x) for x in db.scalars(query.offset(offset).limit(limit))]

    return app


app = create_app()
