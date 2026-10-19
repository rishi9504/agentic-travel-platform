"""Explicit offline fixture harness. No public runtime authorization bypass."""
import hashlib,json,time
from uuid import uuid4
from services.studio_api.manifest import validate_manifest
from services.studio_api.evaluation_adapters import ExecutionResult
from .contracts import RuntimeInput,Classification,Candidate,RequestContext,Plan,Invocation,Observation
from .providers import FakeClassifier,FakeExtractor,FakePlanner,FakeExecutor,FakeEvaluator
from .operation_policy import Contracts

class OfflineHarness:
    def run(self,manifest,body):
        document=validate_manifest(1,manifest).model_dump();contracts=Contracts();contracts.known(document)
        request=RuntimeInput.model_validate(body);id=str(uuid4());digest=hashlib.sha256(json.dumps(document,sort_keys=True).encode()).hexdigest()
        context=RequestContext(id=id,actor='offline:fixture',request=request,deadline=time.monotonic()+60,bucket=0)
        context.classification=Classification.model_validate(FakeClassifier().classify(context));context.entities=FakeExtractor().extract(context)
        missing=sorted((set(context.classification.required_entities)|set(document['routing']['required_entities']))-set(context.entities))
        if missing:return ExecutionResult(output={'status':'NEEDS_CLARIFICATION','missing_entities':missing,'assurance':'LOCAL_SIMULATED'},correlation_id=id)
        context.candidates=[Candidate(entry_id='offline',agent_id='offline',version_id=digest,release_id='offline',revision_id='offline',fingerprint=digest,
            capability=c['key'],handle=c['key'],rollout_generation=0,rollout_id='offline',manifest_digest=digest,intent_digest=digest,
            studio_release_id='offline',runtime_release_id='offline',studio_digest=digest,runtime_digest=digest,input_schema_ref=document['input_schema_ref'],output_schema_ref=document['output_schema_ref'],
            tools=document['tool_dependencies'],required_entities=document['routing']['required_entities'],required_permissions=[]) for c in document['capabilities']][:5]
        plan=Plan.model_validate(FakePlanner().plan(context));evidence=[]
        for step in plan.steps:
            args=contracts.arguments(document['input_schema_ref'],context.entities)
            call=Invocation(invocation_id=str(uuid4()),release_id='offline',version_id=digest,revision_id='offline',context_fingerprint=digest,actor='offline:fixture',
                capability=step.capability,dependency=step.dependency,deadline_monotonic=context.deadline,entities={k:str(v) for k,v in args.items()})
            evidence.append(contracts.output(document['output_schema_ref'],FakeExecutor().invoke(call),args).model_dump())
        status='BLOCKED' if plan.mode=='HUMAN' else 'SUCCEEDED' if plan.mode=='DIRECT_RESPONSE' or all(e['satisfied'] for e in evidence) else 'PARTIAL'
        return ExecutionResult(output={'status':status,'mode':plan.mode,'evidence':evidence,'assurance':'LOCAL_SIMULATED'},
            trajectory=[{'node':'execution','capability':s.capability,'snapshot':digest} for s in plan.steps],tool_calls=len(plan.steps),correlation_id=id)
