"""Canonical request receipts and monotonic status-only recovery."""
import hashlib,json,os
from datetime import datetime,timedelta,timezone
from uuid import uuid4
from sqlalchemy import select,delete
from services.studio_api import authorization as auth,promotion_domain as promotion
from services.studio_api.errors import DomainError
from services.studio_api.runtime_models import RuntimeRun,RuntimeTrace,RuntimeControl

def utc():return datetime.now(timezone.utc)
def aware(value):return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value

def empty(id,status,code=None):
    return dict(id=id,status=status,answer='No live execution result is available.',missing_entities=[],evidence=[],mode=None,
        calls=0,replans=0,errors=[{'stage':'request_processing','code':code}] if code else [],provenance=[],assurance='LOCAL_SIMULATED',usage_tokens=0,execution_calls=0)

class Store:
    def __init__(self,factory,authority,limits,seed_factory=None):
        self.factory,self.authority,self.limits=factory,authority,limits
        self.seed_factory=seed_factory or uuid4
    def reserve(self,actor,body,key,parent=None):
        if not key or len(key)>200:raise DomainError('Idempotency-Key required',422)
        operation='clarification' if parent else 'request'
        digest=hashlib.sha256(json.dumps({'body':body.model_dump(mode='json'),'parent':parent},sort_keys=True,separators=(',',':')).encode()).hexdigest()
        with self.factory.begin() as db:
            promotion.lock_governance(db);self.authority.authorize_request(db,actor,body.environment)
            if parent:
                source=db.get(RuntimeRun,parent)
                if not source or source.requested_by!=actor.name:raise DomainError('Resource not found',404)
                if source.status!='NEEDS_CLARIFICATION':raise DomainError('RUNTIME_NOT_A_CLARIFICATION',409)
            control=db.scalar(select(RuntimeControl).where(RuntimeControl.actor==actor.name,RuntimeControl.operation==operation,RuntimeControl.key==key))
            if control:
                if control.body_hash!=digest:raise DomainError('IDEMPOTENCY_BODY_CONFLICT',409)
                self.interrupt(db,control)
                return control.run_id,control.seed,False
            now=utc();run=RuntimeRun(requested_by=actor.name,environment=body.environment)
            db.add(run);db.flush()
            days=max(1,min(365,int(os.environ.get('RUNTIME_RETENTION_DAYS','30'))))
            control=RuntimeControl(run_id=run.id,actor=actor.name,operation=operation,key=key,body_hash=digest,seed=str(self.seed_factory()),
                deadline_at=now+timedelta(seconds=self.limits.request_seconds),expires_at=now+timedelta(days=days),parent_id=parent)
            db.add(control);return run.id,control.seed,True
    def interrupt(self,db,control,instant=None):
        run=db.get(RuntimeRun,control.run_id)
        if run.status=='RUNNING' and (instant or utc())>=aware(control.deadline_at):
            run.status='INTERRUPTED';control.result=empty(run.id,'INTERRUPTED','RUNTIME_INTERRUPTED')
            run.outcome={'assurance':'LOCAL_SIMULATED','interrupted':True}
            db.add(RuntimeTrace(run_id=run.id,node='request_processing',status='FAILED',elapsed_ms=0,code='RUNTIME_INTERRUPTED'))
    def finish(self,id,result,context=None):
        with self.factory.begin() as db:
            promotion.lock_governance(db)
            control=db.get(RuntimeControl,id);self.interrupt(db,control)
            run=db.get(RuntimeRun,id)
            if run.status=='RUNNING':
                if context:
                    try:
                        self.authority.authorize_request(db,auth.Principal(context.actor),context.request.environment)
                        for candidate in context.admitted.values():self.authority.check_in_transaction(db,context,candidate)
                    except DomainError:
                        result={**result,'status':'BLOCKED','evidence':[],'provenance':[],'answer':'Current authority does not permit returning this result.',
                            'errors':result['errors']+[{'stage':'post_processing','code':'RUNTIME_RESULT_AUTHORITY_LOST'}]}
                run.status=result['status'];control.result={**result,'_scopes':sorted({c.agent_id for c in context.admitted.values()}) if context else []}
                run.outcome={k:result[k] for k in ['mode','calls','replans','errors','provenance','assurance','usage_tokens','execution_calls']}
            return {k:v for k,v in control.result.items() if not k.startswith('_')}
    def read(self,actor,id):
        with self.factory.begin() as db:
            promotion.lock_governance(db)
            return self.read_in_transaction(db,actor,id)
    def read_in_transaction(self,db,actor,id):
        run=db.get(RuntimeRun,id)
        if not run or run.requested_by!=actor.name:raise DomainError('Resource not found',404)
        self.authority.authorize_request(db,actor,run.environment)
        control=db.get(RuntimeControl,id)
        if control:self.interrupt(db,control)
        result=control.result if control and control.result else empty(id,run.status)
        for scope in result.get('_scopes',[]):
            auth.require(db,actor,'runtime.consume',scope)
            if run.environment!='PROD':auth.require(db,actor,'runtime.preview',scope)
        return {k:v for k,v in result.items() if not k.startswith('_')}
    def recover(self,instant=None,limit=100):
        count=0
        with self.factory.begin() as db:
            promotion.lock_governance(db)
            controls=list(db.scalars(select(RuntimeControl).join(RuntimeRun,RuntimeRun.id==RuntimeControl.run_id)
                .where(RuntimeRun.status=='RUNNING',RuntimeControl.deadline_at<=(instant or utc())).limit(limit)))
            for control in controls:self.interrupt(db,control,instant);count+=1
        return count
    def purge(self,instant=None,limit=100):
        with self.factory.begin() as db:
            promotion.lock_governance(db)
            ids=list(db.scalars(select(RuntimeControl.run_id).join(RuntimeRun,RuntimeRun.id==RuntimeControl.run_id)
                .where(RuntimeRun.status!='RUNNING',RuntimeControl.expires_at<=(instant or utc())).limit(limit)))
            for id in ids:
                db.execute(delete(RuntimeTrace).where(RuntimeTrace.run_id==id));db.execute(delete(RuntimeControl).where(RuntimeControl.run_id==id));db.execute(delete(RuntimeRun).where(RuntimeRun.id==id))
            return len(ids)
