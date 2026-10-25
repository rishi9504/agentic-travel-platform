"""Thin owner-scoped runtime transport; server owns adapter and budget configuration."""
from fastapi import APIRouter,Depends,Header,Query
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from . import authorization as auth,promotion_domain as promotion
from .errors import DomainError
from . import runtime_views
from .runtime_models import RuntimeRun,RuntimeTrace
from services.super_agent.contracts import RuntimeInput,RuntimeOutput
from services.super_agent.orchestrator import RuntimeService

def create_router(factory,principal,service=None):
    router=APIRouter(tags=['Local Super Agent runtime']);service=service or RuntimeService(factory)
    def submit(body,key,actor,parent=None):
        result=service.run(actor,body,key,parent)
        if result['status']=='RUNNING':return JSONResponse(status_code=202,content=jsonable_encoder(result))
        return RuntimeOutput.model_validate(result)
    @router.post('/runtime/requests',response_model=RuntimeOutput,responses={202:{'model':RuntimeOutput}})
    def run(body:RuntimeInput,idempotency_key:str=Header(min_length=1,max_length=200),actor=Depends(principal)):
        return submit(body,idempotency_key,actor)
    @router.post('/runtime/requests/{id}/clarifications',response_model=RuntimeOutput,responses={202:{'model':RuntimeOutput}})
    def clarify(id:str,body:RuntimeInput,idempotency_key:str=Header(min_length=1,max_length=200),actor=Depends(principal)):
        return submit(body,idempotency_key,actor,id)
    @router.get('/runtime/requests',response_model=runtime_views.RuntimeHistory)
    def history(offset:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100),actor=Depends(principal)):
        return runtime_views.history(service.store,actor,offset,limit)
    @router.get('/runtime/requests/{id}',response_model=runtime_views.RuntimeDetail)
    def read(id:str,actor=Depends(principal)):
        return runtime_views.detail(service.store,actor,id)
    @router.get('/runtime/metrics')
    def metrics(actor=Depends(principal)):
        with factory.begin() as db:
            auth.require(db,actor,'runtime.consume');auth.require(db,actor,'rbac.manage')
            runs=list(db.scalars(select(RuntimeRun).order_by(RuntimeRun.created_at.desc()).limit(1000)))
            outcomes={key:sum(r.status==key for r in runs) for key in ['RUNNING','SUCCEEDED','PARTIAL','NEEDS_CLARIFICATION','BLOCKED','FAILED','INTERRUPTED']}
            errors=[e for run in runs for e in run.outcome.get('errors',[])]
            traces=list(db.scalars(select(RuntimeTrace).where(RuntimeTrace.run_id.in_([r.id for r in runs])))) if runs else []
            return {'observation_limit':1000,'outcomes':outcomes,'physical_calls':sum(r.outcome.get('calls',0) for r in runs),
                'budget_exhaustion':sum(e['code']=='RUNTIME_CALL_BUDGET' for e in errors),'no_route':sum(e['code']=='RUNTIME_NO_CAPABILITY' for e in errors),
                'authority_rejections':sum(e['code'] in {'RUNTIME_SELECTION_CHANGED','RUNTIME_RESULT_AUTHORITY_LOST','RUNTIME_PERMISSION_DENIED'} for e in errors),
                'mean_stage_latency_ms':sum(t.elapsed_ms for t in traces)/max(1,len(traces))}
    return router


class RuntimeBodyLimit:
    """Bound runtime JSON bodies even when a sender omits Content-Length."""
    def __init__(self,app,maximum=32768):self.app,self.maximum=app,maximum
    async def __call__(self,scope,receive,send):
        if scope['type']!='http' or scope.get('method')!='POST' or not scope.get('path','').startswith('/runtime/'):
            return await self.app(scope,receive,send)
        body=bytearray()
        while True:
            message=await receive()
            if message['type']=='http.disconnect':return
            body.extend(message.get('body',b''))
            if len(body)>self.maximum:
                return await JSONResponse(status_code=413,content={'detail':'Runtime request body exceeds limit'})(scope,receive,send)
            if not message.get('more_body',False):break
        delivered=False
        async def bounded_receive():
            nonlocal delivered
            if not delivered:
                delivered=True;return {'type':'http.request','body':bytes(body),'more_body':False}
            return await receive()
        return await self.app(scope,bounded_receive,send)
