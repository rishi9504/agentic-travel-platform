"""Synchronous local runtime API, with requester-private structured trace reads."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from . import authorization as auth, promotion_domain as promotion
from .errors import DomainError
from .runtime_contracts import RuntimeInput, RuntimeOutput
from .runtime_models import RuntimeRun, RuntimeTrace
from .super_agent import RuntimeService

def create_router(factory, principal, service=None):
    router=APIRouter(tags=["Local Super Agent runtime"])
    service=service or RuntimeService(factory)

    @router.post("/runtime/requests",status_code=201,response_model=RuntimeOutput)
    def run(body:RuntimeInput,actor=Depends(principal)):
        return service.run(actor,body)

    @router.get("/runtime/requests/{id}")
    def read(id:str,actor=Depends(principal)):
        with factory.begin() as db:
            promotion.lock_governance(db)
            auth.require(db,actor,"runtime.consume")
            row=db.get(RuntimeRun,id)
            if not row or (row.requested_by!=actor.name and "rbac.manage" not in auth.permissions(db,actor)):
                raise DomainError("Resource not found",404)
            trace=list(db.scalars(select(RuntimeTrace).where(RuntimeTrace.run_id==id).order_by(RuntimeTrace.created_at,RuntimeTrace.id)))
            return {"id":row.id,"status":row.status,"environment":row.environment,"outcome":row.outcome,
                "trace":[{"node":t.node,"status":t.status,"elapsed_ms":t.elapsed_ms,"code":t.code} for t in trace]}
    return router
