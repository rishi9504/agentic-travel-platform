"""Bounded synchronous orchestration; adapters execute outside governance transactions."""
import hashlib
import time
from uuid import uuid4
from .errors import DomainError
from .runtime_contracts import RuntimeInput, Classification, Plan, Observation, Invocation, RequestContext, Node, T
from .runtime_providers import FakeClassifier, FakeExtractor, FakePlanner, FakeExecutor, FakeEvaluator
from .runtime_authority import RuntimeAuthority
from .runtime_models import RuntimeRun, RuntimeTrace

NODES = ("request_processing", "query_classification", "intent_entity_extraction", "clarification_check",
         "capability_retrieval", "planner_router", "execution", "evidence_aggregation", "result_evaluation", "post_processing")

SAFE_CODES = {
    "RUNTIME_DEADLINE", "RUNTIME_INVALID_PLAN", "RUNTIME_NO_CAPABILITY", "RUNTIME_UNRETRIEVED_TARGET",
    "RUNTIME_INVALID_DEPENDENCY", "RUNTIME_CALL_BUDGET", "RUNTIME_INVALID_EVALUATION", "RUNTIME_RESULT_AUTHORITY_LOST",
    "RUNTIME_ROUTE_INELIGIBLE", "RUNTIME_CAPABILITY_UNHEALTHY", "RUNTIME_NO_ROUTE", "RUNTIME_CONTRACT_MISMATCH",
    "RUNTIME_PERMISSION_DECLARATION_UNSUPPORTED", "RUNTIME_READ_ONLY_BINDING_REQUIRED", "RUNTIME_SELECTION_CHANGED",
}

class RuntimeService:
    def __init__(self, factory, *, search=None, classifier=None, extractor=None, planner=None,
                 executor=None, evaluator=None, trace_hook=None, clock=time.monotonic):
        self.factory, self.authority = factory, RuntimeAuthority(factory,search)
        self.classifier, self.extractor = classifier or FakeClassifier(), extractor or FakeExtractor()
        self.planner, self.executor = planner or FakePlanner(), executor or FakeExecutor()
        self.evaluator, self.trace_hook, self.clock = evaluator or FakeEvaluator(), trace_hook, clock

    def node(self, context: RequestContext, name: str, function: Node[T], *, deadline: bool=True) -> T:
        start=self.clock(); code=None; status="SUCCEEDED"
        try:
            if deadline and start >= context.deadline: raise DomainError("RUNTIME_DEADLINE")
            result=function()
            if deadline and self.clock() >= context.deadline: raise DomainError("RUNTIME_DEADLINE")
            return result
        except Exception as exc:
            status="FAILED"; code=exc.message if isinstance(exc,DomainError) and exc.message in SAFE_CODES else "RUNTIME_PROVIDER_FAILED"
            context.errors.append({"stage":name,"code":code})
            raise DomainError(code) from None
        finally:
            elapsed=max(0,int((self.clock()-start)*1000))
            with self.factory.begin() as db:
                db.add(RuntimeTrace(run_id=context.id,node=name,status=status,elapsed_ms=elapsed,code=code))
            if self.trace_hook:
                try: self.trace_hook.observe(context.id,name,status,elapsed,code)
                except Exception: pass  # Optional telemetry cannot grant authority or break execution.

    def clarification(self, context: RequestContext) -> bool:
        required=set(context.classification.required_entities)
        context.missing=sorted(required-set(context.entities))
        return bool(context.missing)

    def validate_plan(self, context: RequestContext) -> Plan:
        plan=Plan.model_validate(self.planner.plan(context))
        if plan.mode in {"DIRECT","HUMAN"}:
            if plan.steps: raise DomainError("RUNTIME_INVALID_PLAN")
            if plan.mode=="DIRECT" and context.classification.intent!="GENERAL": raise DomainError("RUNTIME_INVALID_PLAN")
            return plan
        if not plan.steps or (plan.mode!="WORKFLOW" and len(plan.steps)!=1): raise DomainError("RUNTIME_NO_CAPABILITY")
        if plan.mode in {"TOOL","EXPERT"} and plan.steps[0].kind != plan.mode: raise DomainError("RUNTIME_INVALID_PLAN")
        for step in plan.steps:
            candidate=next((c for c in context.candidates if c.capability==step.capability and c.capability not in context.excluded),None)
            if not candidate: raise DomainError("RUNTIME_UNRETRIEVED_TARGET")
            if (step.kind=="TOOL" and step.dependency not in candidate.tools) or (step.kind=="EXPERT" and step.dependency is not None):
                raise DomainError("RUNTIME_INVALID_DEPENDENCY")
        return plan

    def execute_step(self, context, step, candidate, invocation_id):
        self.authority.check(context,candidate)
        context.calls+=1
        if context.calls>12: raise DomainError("RUNTIME_CALL_BUDGET")
        envelope=Invocation(invocation_id=invocation_id, release_id=candidate.release_id,version_id=candidate.version_id,
            revision_id=candidate.revision_id,context_fingerprint=candidate.fingerprint,actor=context.actor,
            capability=candidate.capability,dependency=step.dependency,deadline_monotonic=context.deadline,
            entities=context.entities,prior_summaries=[e["summary"] for e in context.evidence[-3:]])
        observation=Observation.model_validate(self.executor.invoke(envelope))
        self.authority.check(context,candidate)  # A late result cannot revive revoked authority.
        return {**observation.model_dump(),"release_id":candidate.release_id,"version_id":candidate.version_id,
            "revision_id":candidate.revision_id,"capability":candidate.capability,"invocation_id":invocation_id}

    def execute(self, context: RequestContext) -> bool:
        for step in context.plan.steps:
            candidate=next(c for c in context.candidates if c.capability==step.capability)
            missing=set(candidate.required_entities)-set(context.entities)
            if missing:
                context.missing=sorted(missing);context.status="CLARIFICATION_REQUIRED";return False
            invocation_id=str(uuid4())
            for attempt in range(2):
                try:
                    evidence=self.node(context,"execution",lambda:self.execute_step(context,step,candidate,invocation_id))
                    def aggregate():
                        context.admitted[invocation_id]=candidate
                        context.evidence.append(evidence)
                    self.node(context,"evidence_aggregation",aggregate)
                    break
                except DomainError:
                    if self.clock()>=context.deadline: raise
                    if attempt==1:
                        context.excluded.add(candidate.capability);return False
        return True

    def run(self, actor, body):
        body=RuntimeInput.model_validate(body)
        with self.factory.begin() as db:
            from .promotion_domain import lock_governance
            lock_governance(db);self.authority.authorize_request(db,actor,body.environment)
            row=RuntimeRun(requested_by=actor.name,environment=body.environment)
            db.add(row);db.flush();id=row.id
        context=RequestContext(id=id,actor=actor.name,request=body,deadline=self.clock()+30,
            bucket=int(hashlib.sha256(id.encode()).hexdigest()[:8],16)%100)
        try:
            self.node(context,"request_processing",lambda:RuntimeInput.model_validate(body))
            context.classification=self.node(context,"query_classification",lambda:Classification.model_validate(self.classifier.classify(context)))
            context.entities=self.node(context,"intent_entity_extraction",lambda:RuntimeInput(query=body.query,environment=body.environment,entities=self.extractor.extract(context)).entities)
            if self.node(context,"clarification_check",lambda:self.clarification(context)):
                context.status="CLARIFICATION_REQUIRED"
            else:
                for round in range(2):
                    context.replans=round
                    context.candidates=self.node(context,"capability_retrieval",lambda:self.authority.retrieve(context))
                    context.plan=self.node(context,"planner_router",lambda:self.validate_plan(context))
                    if context.plan.mode in {"DIRECT","HUMAN"}:
                        context.status="SUCCEEDED" if context.plan.mode=="DIRECT" else "HUMAN_REQUIRED";break
                    completed=self.execute(context)
                    if context.status=="CLARIFICATION_REQUIRED": break
                    accepted=False
                    if completed:
                        def evaluate():
                            result=self.evaluator.evaluate(context)
                            if type(result) is not bool: raise DomainError("RUNTIME_INVALID_EVALUATION")
                            return result
                        try: accepted=self.node(context,"result_evaluation",evaluate)
                        except DomainError: accepted=False
                    if accepted:
                        context.status="SUCCEEDED";break
                    if round==1: context.status="PARTIAL" if context.evidence else "FAILED"
        except DomainError:
            context.status="PARTIAL" if context.evidence else "FAILED"
        def finish():
            # Do not return previously accepted evidence after authority changes during evaluation.
            for candidate in context.admitted.values():
                try: self.authority.check(context,candidate)
                except DomainError:
                    context.evidence=[];context.status="FAILED"
                    raise DomainError("RUNTIME_RESULT_AUTHORITY_LOST") from None
            if context.status=="CLARIFICATION_REQUIRED": context.answer="Please provide: " + ", ".join(context.missing)
            elif context.status=="HUMAN_REQUIRED": context.answer="Human approval is required. Human and ticket workflows are not implemented."
            elif context.status=="SUCCEEDED": context.answer="Hello. I can help with read-only capability requests." if context.plan.mode=="DIRECT" else "Local simulation completed; see the attributed evidence."
            else: context.answer="The request could not be completed within the allowed execution policy and budget."
        try: self.node(context,"post_processing",finish,deadline=False)
        except DomainError:
            context.status="PARTIAL" if context.evidence else "FAILED";context.answer="The runtime deadline or processing policy prevented completion."
        outcome={"mode":context.plan.mode if context.plan else None,"calls":context.calls,"replans":context.replans,
            "errors":context.errors,"provenance":[{k:e[k] for k in ("release_id","version_id","revision_id","capability","invocation_id")} for e in context.evidence],"assurance":"LOCAL_SIMULATED"}
        with self.factory.begin() as db:
            row=db.get(RuntimeRun,id);row.status=context.status;row.outcome=outcome
        return {"id":id,"status":context.status,"answer":context.answer,"missing_entities":context.missing,
            "evidence":context.evidence,**outcome}
