"""Safe release status/history. Controller acceptance has no public callback route."""
from fastapi import APIRouter, Depends, Header, Query
from pydantic import Field
from sqlalchemy import select
from . import authorization as auth, domain, promotion_domain as promotion, release_domain as release
from .binding_schema import Environment
from .promotion_policy import Strict
from .models import AgentVersion
from .release_models import EnvironmentRelease, ReleaseExecution, ReleaseEvent


class ReleaseInput(Strict):
    environment: Environment
    revision_id: str = Field(min_length=1, max_length=36)
    approval_id: str = Field(min_length=1, max_length=36)
    assertion_id: str | None = Field(default=None, min_length=1, max_length=36)


def summary(db, row):
    work = db.get(ReleaseExecution, row.id)
    return {"id": row.id, "agent_id": row.agent_id, "version_id": row.version_id, "environment": row.environment,
        "desired": "READY", "observed_state": work.state, "observed": work.observed,
        "revision_id": row.revision_id, "assurance": "LOCAL_SIMULATED", "customer_allocation": 0,
        "deadline_at": promotion.aware(row.deadline_at)}


def create_router(session, principal):
    router = APIRouter(tags=["Local environment releases"])

    @router.post("/versions/{id}/releases", status_code=201)
    def create(id: str, body: ReleaseInput, idempotency_key: str = Header(min_length=1, max_length=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        version = domain.get(db, AgentVersion, id)
        row = promotion.create_once(db, actor, "release.request", idempotency_key, {"version_id": id, **body.model_dump()}, EnvironmentRelease,
            "release.manage", lambda: release.create(db, actor, id, body.environment, body.revision_id, body.approval_id, body.assertion_id), version.agent_id)
        release.eligible(db, row)  # Receipt retries never bypass current authority.
        return summary(db, row)

    @router.get("/agents/{id}/releases")
    def releases(id: str, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100), db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require(db, actor, "release.read", id)
        return [summary(db, row) for row in db.scalars(select(EnvironmentRelease).where(EnvironmentRelease.agent_id == id)
            .order_by(EnvironmentRelease.created_at.desc(), EnvironmentRelease.id.desc()).offset(offset).limit(limit))]

    @router.get("/releases/{id}")
    def detail(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        row = domain.get(db, EnvironmentRelease, id)
        auth.require(db, actor, "release.read", row.agent_id)
        history = db.scalars(select(ReleaseEvent).where(ReleaseEvent.release_id == id).order_by(ReleaseEvent.created_at, ReleaseEvent.id).limit(100)).all()
        return {**summary(db, row), "events": [{"id": event.id, "kind": event.kind, "created_at": promotion.aware(event.created_at), "details": event.details} for event in history]}

    @router.post("/releases/{id}/cancel")
    def cancel(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return summary(db, release.cancel(db, actor, id))

    return router
