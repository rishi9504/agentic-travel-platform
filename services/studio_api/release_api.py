"""Safe release status/history. Controller acceptance has no public callback route."""
from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import JSONResponse
from pydantic import Field
from sqlalchemy import select
from . import authorization as auth, domain, promotion_domain as promotion, release_domain as release
from .errors import DomainError
from .binding_schema import Environment
from . import rollout_domain as rollout
from typing import Literal
from .evaluation_api import values
from .release_models import RolloutRevision
from .promotion_policy import Strict
from .models import AgentVersion
from .release_models import EnvironmentRelease, ReleaseExecution, ReleaseEvent


class ReleaseInput(Strict):
    environment: Environment
    revision_id: str = Field(min_length=1, max_length=36)
    approval_id: str = Field(min_length=1, max_length=36)
    assertion_id: str | None = Field(default=None, min_length=1, max_length=36)


class RolloutInput(Strict):
    action: Literal["INTERNAL", "CANARY", "FULL", "PAUSE", "ROLLBACK"]
    expected_generation: int = Field(ge=0)
    release_id: str | None = Field(default=None, min_length=1, max_length=36)


def summary(db, row):
    work = db.get(ReleaseExecution, row.id)
    blocker = None
    try: release.eligible(db, row)
    except DomainError as exc: blocker = exc.message
    return {"id": row.id, "agent_id": row.agent_id, "version_id": row.version_id, "environment": row.environment,
        "desired": "READY", "observed_state": work.state, "observed": work.observed,
        "revision_id": row.revision_id, "approval_id": row.approval_id, "assertion_id": row.assertion_id, "assurance": "LOCAL_SIMULATED", "customer_allocation": 0,
        "deadline_at": promotion.aware(row.deadline_at), "eligible": blocker is None, "blocker": blocker, "allocation_scope": "INITIAL_INTENT_ONLY"}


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
        promotion.lock_governance(db)
        auth.require(db, actor, "release.read", id)
        return [summary(db, row) for row in db.scalars(select(EnvironmentRelease).where(EnvironmentRelease.agent_id == id)
            .order_by(EnvironmentRelease.created_at.desc(), EnvironmentRelease.id.desc()).offset(offset).limit(limit))]

    @router.get("/releases/{id}")
    def detail(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        row = domain.get(db, EnvironmentRelease, id)
        auth.require(db, actor, "release.read", row.agent_id)
        history = db.scalars(select(ReleaseEvent).where(ReleaseEvent.release_id == id).order_by(ReleaseEvent.created_at, ReleaseEvent.id).limit(100)).all()
        return {**summary(db, row), "events": [{"id": event.id, "kind": event.kind, "created_at": promotion.aware(event.created_at), "details": event.details} for event in history]}

    @router.post("/releases/{id}/cancel")
    def cancel(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return summary(db, release.cancel(db, actor, id))

    @router.post("/agents/{id}/environments/{environment}/rollout")
    def change_rollout(id: str, environment: Environment, body: RolloutInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        auth.require(db, actor, "rollback.invoke" if body.action == "ROLLBACK" else "release.manage", id)
        try:
            with db.begin_nested():
                row = rollout.command(db, actor, id, environment, body.action, body.expected_generation, body.release_id)
            return values(row)
        except DomainError as exc:
            row = db.get(EnvironmentRelease, body.release_id) if body.release_id else None
            if body.action != "ROLLBACK" or not row or row.agent_id != id or row.environment != environment: raise
            release.event(db, row, "ROLLBACK_BLOCKED", actor.name, {"blocker": exc.message})
            promotion._audit(db, actor, "release.rollback.blocked", row, id)
            return JSONResponse(status_code=exc.status, content={"detail": exc.message})

    @router.get("/agents/{id}/environments/{environment}/rollout")
    def get_rollout(id: str, environment: Environment, db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        auth.require(db, actor, "release.read", id)
        row = rollout.current(db, id, environment)
        if not row: release.fail("Resource not found", 404)
        return {**values(row), "eligible_primary": bool(row.primary_id and rollout.route_eligible(db, db.get(EnvironmentRelease, row.primary_id))), "assurance": "LOCAL_SIMULATED"}

    @router.get("/agents/{id}/rollout-history")
    def rollout_history(id: str, limit: int = Query(50, ge=1, le=100), db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require(db, actor, "release.read", id)
        return [values(row) for row in db.scalars(select(RolloutRevision).where(RolloutRevision.agent_id == id).order_by(RolloutRevision.created_at.desc()).limit(limit))]

    @router.get("/agents/{id}/environments/{environment}/simulated-route")
    def simulate(id: str, environment: Environment, bucket: int = Query(ge=0, le=99), db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require(db, actor, "release.read", id)
        return {"release_id": rollout.simulate_route(db, id, environment, bucket), "assurance": "LOCAL_SIMULATED"}

    @router.get("/agents/{id}/release-metrics")
    def metrics(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        auth.require(db, actor, "release.read", id)
        rows = list(db.scalars(select(EnvironmentRelease).where(EnvironmentRelease.agent_id == id).order_by(EnvironmentRelease.created_at.desc()).limit(1000)))
        events = list(db.scalars(select(ReleaseEvent).join(EnvironmentRelease, ReleaseEvent.release_id == EnvironmentRelease.id)
            .where(EnvironmentRelease.agent_id == id).order_by(ReleaseEvent.created_at.desc()).limit(1000)))
        revisions = list(db.scalars(select(RolloutRevision).where(RolloutRevision.agent_id == id).order_by(RolloutRevision.created_at.desc()).limit(1000)))
        pending = [row for row in rows if db.get(ReleaseExecution, row.id).state in {"QUEUED", "RUNNING"}]
        return {"observation_limit": 1000, "pending": len(pending),
            "oldest_queue_age_seconds": max([max(0, (promotion.utcnow() - promotion.aware(row.created_at)).total_seconds()) for row in pending], default=0),
            "reconciliation_failures": sum(event.kind == "FAILED" for event in events),
            "stale_results": sum(event.kind == "STALE_RESULT_REJECTED" for event in events),
            "route_invalidations": sum(event.kind == "ROUTE_INELIGIBLE" for event in events),
            "rollback_blocked": sum(event.kind == "ROLLBACK_BLOCKED" for event in events),
            "rollback_completed": sum(row.action == "ROLLBACK" for row in revisions)}

    return router
