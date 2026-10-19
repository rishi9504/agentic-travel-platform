"""Bounded synchronous orchestration with monotonic durable request lifecycle."""
import copy,hashlib,json,time
from uuid import uuid4
from .contracts import RuntimeInput,Classification,Plan,Invocation,RequestContext,Node,T
from .providers import FakeClassifier,FakeExtractor,FakePlanner,FakeExecutor,FakeEvaluator
from .authority import RuntimeAuthority
from .execution import Limits,Calls,REQUEST_SLOTS
from .store import Store,empty
from services.studio_api.errors import DomainError
from services.studio_api import authorization as auth,promotion_domain as promotion
from services.studio_api.runtime_models import RuntimeTrace
from services.studio_api.evaluation_adapters import AdapterFailure

NODES=('request_processing','query_classification','intent_entity_extraction','clarification_check','capability_retrieval','planner_router','execution','evidence_aggregation','result_evaluation','post_processing')
SAFE_CODES={'RUNTIME_DEADLINE','RUNTIME_INVALID_PLAN','RUNTIME_NO_CAPABILITY','RUNTIME_UNRETRIEVED_TARGET','RUNTIME_INVALID_DEPENDENCY','RUNTIME_CALL_BUDGET','RUNTIME_INVALID_EVALUATION','RUNTIME_RESULT_AUTHORITY_LOST','RUNTIME_ROUTE_INELIGIBLE','RUNTIME_CAPABILITY_UNHEALTHY','RUNTIME_NO_ROUTE','RUNTIME_CONTRACT_MISMATCH','RUNTIME_PERMISSION_DECLARATION_UNSUPPORTED','RUNTIME_READ_ONLY_BINDING_REQUIRED','RUNTIME_SELECTION_CHANGED','RUNTIME_UNKNOWN_SCHEMA','RUNTIME_UNKNOWN_ADAPTER','RUNTIME_INVALID_ARGUMENTS','RUNTIME_INVALID_OUTPUT','RUNTIME_CAPACITY','RUNTIME_CALL_TIMEOUT','RUNTIME_PREREQUISITE','RUNTIME_TRANSIENT_FAILURE'}
AUTH_CODES={'RUNTIME_NO_CAPABILITY','RUNTIME_ROUTE_INELIGIBLE','RUNTIME_SELECTION_CHANGED','RUNTIME_RESULT_AUTHORITY_LOST','RUNTIME_PERMISSION_DENIED','RUNTIME_READ_ONLY_BINDING_REQUIRED','RUNTIME_PERMISSION_DECLARATION_UNSUPPORTED','RUNTIME_UNKNOWN_SCHEMA','RUNTIME_UNKNOWN_ADAPTER','RUNTIME_INVALID_ARGUMENTS','RUNTIME_INVALID_OUTPUT'}

class Failure(DomainError):
    def __init__(self,code,retryable=False):super().__init__(code);self.retryable=retryable

class RuntimeService:
    def __init__(self,factory,*,search=None,classifier=None,extractor=None,planner=None,executor=None,evaluator=None,trace_hook=None,clock=time.monotonic,limits=None,pool=None,request_slots=None,admission=None,seed_factory=None):
        self.factory,self.authority=factory,RuntimeAuthority(factory,search)
        self.classifier,self.extractor=classifier or FakeClassifier(),extractor or FakeExtractor()
        self.planner,self.executor=planner or FakePlanner(),executor or FakeExecutor()
        self.evaluator,self.trace_hook,self.clock=evaluator or FakeEvaluator(),trace_hook,clock
        self.limits=limits or Limits();self.calls=Calls(self.limits,clock,pool,admission)
        self.store=Store(factory,self.authority,self.limits,seed_factory);self.request_slots=request_slots or REQUEST_SLOTS

    def node(self,context:RequestContext,name:str,function:Node[T],*,deadline=True)->T:
        start=self.clock();code=None;status='SUCCEEDED'
        try:
            if deadline and start>=context.deadline:raise Failure('RUNTIME_DEADLINE')
            result=function()
            if deadline and self.clock()>=context.deadline:raise Failure('RUNTIME_DEADLINE')
            return result
        except Exception as exc:
            retryable=isinstance(exc,AdapterFailure) and exc.retryable and exc.category in {'INFRASTRUCTURE_FAILURE','RATE_LIMIT','AUTHENTICATION_FAILURE','TIMEOUT'}
            code='RUNTIME_TRANSIENT_FAILURE' if retryable else exc.message if isinstance(exc,DomainError) and exc.message in SAFE_CODES else 'RUNTIME_PERMISSION_DENIED' if isinstance(exc,DomainError) and exc.status==403 else 'RUNTIME_PROVIDER_FAILED'
            context.errors.append({'stage':name,'code':code});status='FAILED'
            raise Failure(code,retryable) from None
        finally:
            elapsed=max(0,int((self.clock()-start)*1000))
            with self.factory.begin() as db:db.add(RuntimeTrace(run_id=context.id,node=name,status=status,elapsed_ms=elapsed,code=code))
            if self.trace_hook:
                try:self.trace_hook.observe(context.id,name,status,elapsed,code)
                except Exception:pass

    def provider_context(self,context,cancel,deadline):
        snapshot=copy.deepcopy(context);snapshot.deadline=deadline;snapshot.cancellation_event=cancel
        return snapshot

    def physical(self,context,function):
        # Classification/planning/checking calls also require current caller authority.
        def authorize():
            with self.factory.begin() as db:
                promotion.lock_governance(db)
                self.authority.authorize_request(db,auth.Principal(context.actor),context.request.environment)
        authorize()
        value=self.calls.invoke(context,function)
        authorize()
        return value

    def validate_plan(self,context):
        plan=Plan.model_validate(self.physical(context,lambda cancel,deadline:self.planner.plan(self.provider_context(context,cancel,deadline))))
        if plan.mode in {'DIRECT_RESPONSE','HUMAN'}:
            if plan.steps or (plan.mode=='DIRECT_RESPONSE' and context.classification.intent!='GENERAL'):raise Failure('RUNTIME_INVALID_PLAN')
            return plan
        if not plan.steps:raise Failure('RUNTIME_NO_CAPABILITY')
        if len(plan.steps)>self.limits.steps or (plan.mode!='WORKFLOW' and len(plan.steps)!=1):raise Failure('RUNTIME_INVALID_PLAN')
        if plan.mode in {'DIRECT_TOOL','EXPERT'} and plan.steps[0].kind!=('TOOL' if plan.mode=='DIRECT_TOOL' else 'EXPERT'):raise Failure('RUNTIME_INVALID_PLAN')
        seen=set()
        for step in plan.steps:
            if step.id in seen or not set(step.requires)<=seen:raise Failure('RUNTIME_PREREQUISITE')
            for argument,source in step.mappings.items():
                if '.' not in source or source.split('.')[0] not in step.requires or source.split('.')[1]!='summary':raise Failure('RUNTIME_PREREQUISITE')
            seen.add(step.id)
            candidate=next((c for c in context.candidates if c.handle==step.handle and c.capability==step.capability and c.capability not in context.excluded),None)
            if not candidate:raise Failure('RUNTIME_UNRETRIEVED_TARGET')
            self.authority.contracts.arguments(candidate.input_schema_ref,{**context.entities,**{k:'mapped summary' for k in step.mappings}})
            if (step.kind=='TOOL' and step.dependency not in candidate.tools) or (step.kind=='EXPERT' and step.dependency is not None):raise Failure('RUNTIME_INVALID_DEPENDENCY')
        return plan

    def execute(self,context):
        outputs={}
        for step in context.plan.steps:
            candidate=next(c for c in context.candidates if c.handle==step.handle)
            missing=set(candidate.required_entities)-set(context.entities)
            if missing:context.missing=sorted(missing);context.status='NEEDS_CLARIFICATION';return False
            entities=dict(context.entities)
            for argument,source in step.mappings.items():entities[argument]=outputs[source.split('.')[0]]['summary']
            arguments=self.authority.contracts.arguments(candidate.input_schema_ref,entities)
            signature=hashlib.sha256(json.dumps([candidate.handle,step.kind,step.dependency,arguments],sort_keys=True).encode()).hexdigest()
            if signature in context.completed:
                self.authority.check(context,candidate);outputs[step.id]=context.completed[signature];continue
            identity=str(uuid4())
            for attempt in range(2):
                def invoke():
                    self.authority.check(context,candidate)
                    def call(cancel,deadline):
                        self.authority.check(context,candidate)
                        envelope=Invocation(invocation_id=identity,release_id=candidate.release_id,version_id=candidate.version_id,revision_id=candidate.revision_id,
                            context_fingerprint=candidate.fingerprint,actor=context.actor,capability=candidate.capability,dependency=step.dependency,
                            deadline_monotonic=deadline,cancellation_event=cancel,resource_scope=candidate.resources.get(step.dependency,"agent:"+candidate.agent_id),permitted_resources=candidate.resources,entities={k:str(v) for k,v in arguments.items()},prior_summaries=[e['summary'] for e in context.evidence[-4:]])
                        return self.executor.invoke(envelope)
                    if context.calls<self.limits.physical_calls:context.execution_calls+=1
                    observation=self.physical(context,call)
                    self.authority.check(context,candidate)
                    result=self.authority.contracts.output(candidate.output_schema_ref,observation,arguments)
                    return {**result.model_dump(),'release_id':candidate.release_id,'version_id':candidate.version_id,'revision_id':candidate.revision_id,'capability':candidate.capability,'invocation_id':identity}
                try:
                    evidence=self.node(context,'execution',invoke)
                    def aggregate():
                        context.admitted[identity]=candidate;context.evidence.append(evidence);context.completed[signature]=evidence;outputs[step.id]=evidence
                    self.node(context,'evidence_aggregation',aggregate);break
                except Failure as exc:
                    if not exc.retryable:raise
                    if attempt==1:context.excluded.add(candidate.capability);return False
        return True

    def run(self,actor,body,key=None,parent=None):
        body=RuntimeInput.model_validate(body)
        id,seed,new=self.store.reserve(actor,body,key or str(uuid4()),parent)
        if not new:return self.store.read(actor,id)
        context=RequestContext(id=id,actor=actor.name,request=body,deadline=self.clock()+self.limits.request_seconds,bucket=0,seed=seed)
        if not self.request_slots.acquire(blocking=False):return self.store.finish(id,empty(id,'BLOCKED','RUNTIME_CAPACITY'))
        try:return self._run(context)
        finally:self.request_slots.release()

    def _run(self,context):
        body=context.request
        try:
            self.node(context,'request_processing',lambda:RuntimeInput.model_validate(body))
            context.classification=self.node(context,'query_classification',lambda:Classification.model_validate(self.physical(context,lambda cancel,deadline:self.classifier.classify(self.provider_context(context,cancel,deadline)))))
            context.entities=self.node(context,'intent_entity_extraction',lambda:RuntimeInput(query=body.query,environment=body.environment,entities=self.physical(context,lambda cancel,deadline:self.extractor.extract(self.provider_context(context,cancel,deadline)))).entities)
            def clarify():context.missing=sorted(set(context.classification.required_entities)-set(context.entities));return bool(context.missing)
            if self.node(context,'clarification_check',clarify):context.status='NEEDS_CLARIFICATION'
            else:
                context.candidates=self.node(context,'capability_retrieval',lambda:self.authority.retrieve(context)[:self.limits.candidates])
                for round in range(2):
                    context.replans=round
                    context.plan=self.node(context,'planner_router',lambda:self.validate_plan(context))
                    if context.plan.mode in {'DIRECT_RESPONSE','HUMAN'}:
                        context.status='SUCCEEDED' if context.plan.mode=='DIRECT_RESPONSE' else 'BLOCKED';break
                    completed=self.execute(context)
                    if context.status=='NEEDS_CLARIFICATION':break
                    accepted=False
                    if completed:
                        def evaluate():
                            verdict=self.physical(context,lambda cancel,deadline:self.evaluator.evaluate(self.provider_context(context,cancel,deadline)))
                            if type(verdict) is not bool:raise Failure('RUNTIME_INVALID_EVALUATION')
                            return verdict
                        try:accepted=self.node(context,'result_evaluation',evaluate)
                        except Failure as exc:
                            if exc.message in {'RUNTIME_DEADLINE','RUNTIME_CALL_BUDGET','RUNTIME_CALL_TIMEOUT','RUNTIME_CAPACITY'}:raise
                    if accepted:context.status='SUCCEEDED';break
                    if round==1:context.status='PARTIAL' if context.evidence else 'FAILED'
        except DomainError as exc:
            context.status='BLOCKED' if exc.message in AUTH_CODES|{'RUNTIME_CAPACITY'} or exc.status==403 else 'PARTIAL' if context.evidence else 'FAILED'
        def finish():
            for candidate in context.admitted.values():
                try:self.authority.check(context,candidate)
                except DomainError:
                    context.evidence=[];context.status='BLOCKED';raise Failure('RUNTIME_RESULT_AUTHORITY_LOST') from None
            if context.status=='NEEDS_CLARIFICATION':context.answer='Please provide: '+', '.join(context.missing)
            elif context.plan and context.plan.mode=='HUMAN':context.answer='Human action is required; no approval, ticket or write was performed.'
            elif context.status=='SUCCEEDED':context.answer='Hello. I can help with read-only capability requests.' if context.plan.mode=='DIRECT_RESPONSE' else 'Local simulation completed; see attributed evidence.'
            else:context.answer='The request could not complete under its policy and execution budget.'
        try:self.node(context,'post_processing',finish,deadline=False)
        except DomainError:context.answer='Current authority does not permit returning this result.'
        result=dict(id=context.id,status=context.status,answer=context.answer,missing_entities=context.missing,evidence=context.evidence,
            mode=context.plan.mode if context.plan else None,calls=context.calls,replans=context.replans,errors=context.errors,
            provenance=[{k:e[k] for k in ['release_id','version_id','revision_id','capability','invocation_id']} for e in context.evidence],assurance='LOCAL_SIMULATED',usage_tokens=context.usage_tokens,execution_calls=context.execution_calls)
        return self.store.finish(context.id,result,context)
