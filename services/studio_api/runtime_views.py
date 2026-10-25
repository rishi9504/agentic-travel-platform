"""Owner-safe projections; never persist request input for history."""
from datetime import datetime
from pydantic import BaseModel
from sqlalchemy import select
from . import authorization as auth, promotion_domain as promotion
from .errors import DomainError
from .runtime_models import RuntimeRun, RuntimeControl, RuntimeTrace
from services.super_agent.contracts import RuntimeOutput

class RuntimeSummary(BaseModel):
    id: str
    status: str
    environment: str
    created_at: datetime

class RuntimeHistory(BaseModel):
    items: list[RuntimeSummary]
    offset: int
    limit: int
    next_offset: int | None

class RuntimeEvent(BaseModel):
    id: str
    created_at: datetime
    node: str
    status: str
    elapsed_ms: int
    code: str | None

class RuntimeDetail(RuntimeOutput):
    environment: str
    created_at: datetime
    parent_id: str | None
    child_ids: list[str]
    trace_limit: int
    child_limit: int
    trace: list[RuntimeEvent]

def history(store, actor, offset, limit):
    with store.factory.begin() as db:
        promotion.lock_governance(db)
        auth.require_any_scope(db, actor, 'runtime.consume')
        rows=list(db.scalars(select(RuntimeRun).where(RuntimeRun.requested_by==actor.name)
            .order_by(RuntimeRun.created_at.desc(),RuntimeRun.id.desc()).offset(offset).limit(limit)))
        items=[]
        for run in rows:
            try:store.read_in_transaction(db,actor,run.id)
            except DomainError as exc:
                if exc.status==403:continue
                raise
            items.append(dict(id=run.id,status=run.status,environment=run.environment,created_at=run.created_at))
        return dict(items=items,offset=offset,limit=limit,next_offset=offset+limit if len(rows)==limit else None)

def detail(store, actor, id):
    with store.factory.begin() as db:
        promotion.lock_governance(db)
        result=store.read_in_transaction(db,actor,id)
        run=db.get(RuntimeRun,id);control=db.get(RuntimeControl,id)
        traces=list(db.scalars(select(RuntimeTrace).where(RuntimeTrace.run_id==id)
            .order_by(RuntimeTrace.created_at,RuntimeTrace.id).limit(200)))
        children=[]
        for child in db.scalars(select(RuntimeControl).where(RuntimeControl.parent_id==id).order_by(RuntimeControl.run_id).limit(100)):
            try:store.read_in_transaction(db,actor,child.run_id)
            except DomainError:continue
            children.append(child.run_id)
        parent=None
        if control and control.parent_id:
            try:store.read_in_transaction(db,actor,control.parent_id);parent=control.parent_id
            except DomainError:pass
        return {**result,'environment':run.environment,'created_at':run.created_at,'parent_id':parent,'child_ids':children,
            'trace_limit':200,'child_limit':100,'trace':[dict(id=t.id,created_at=t.created_at,node=t.node,status=t.status,
                elapsed_ms=t.elapsed_ms,code=t.code) for t in traces]}
