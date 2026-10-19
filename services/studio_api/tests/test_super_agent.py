from sqlalchemy import select
import pytest
from services.studio_api.authorization import Principal
from services.studio_api.errors import DomainError
from services.studio_api.models import CapabilityRegistryEntry, RoleAssignment
from services.studio_api.runtime_models import RuntimeRun,RuntimeTrace
from services.studio_api.runtime_contracts import Plan,Step,Observation,Classification
from services.studio_api.runtime_providers import FakeExecutor
from services.studio_api.super_agent import RuntimeService,NODES
from .test_manifest_registry import manifest,create_manifest_version,promote
from services.studio_api.seed_release_helpers import activate

@pytest.fixture
def ready(client,factory):
    agent=client.post('/agents',json={'name':'Runtime registry provider'}).json()
    version=create_manifest_version(client,agent['id']).json()
    promote(client,version,['DEV_READY']);id=activate(factory,version['id'],'DEV')
    return {**version,'release_id':id}

def request(service,query='Find a quiet stop',**kwargs):
    return service.run(Principal('reviewer'),{'query':query,'environment':'DEV','entities':{'route':'route-one'},**kwargs})

def test_simple_request_uses_direct_tool_and_all_ten_nodes(factory,ready):
    result=request(RuntimeService(factory),'Calculate distance')
    assert result['status']=='SUCCEEDED' and result['mode']=='DIRECT_TOOL' and result['execution_calls']==1
    assert result['evidence'][0]['release_id']==ready['release_id']
    with factory() as db:
        assert [t.node for t in db.scalars(select(RuntimeTrace).where(RuntimeTrace.run_id==result['id']).order_by(RuntimeTrace.created_at))]==list(NODES)
        stored=db.get(RuntimeRun,result['id']).outcome
        assert 'route-one' not in str(stored) and 'Calculate distance' not in str(stored) and 'summary' not in str(stored)

def test_discovery_selects_registry_expert(factory,ready):
    result=request(RuntimeService(factory))
    assert result['status']=='SUCCEEDED' and result['mode']=='EXPERT'
    assert result['provenance'][0]['version_id']==ready['id']

def test_missing_required_entity_returns_clarification_without_execution(factory,client):
    result=request(RuntimeService(factory),entities={})
    assert result['status']=='NEEDS_CLARIFICATION' and result['missing_entities']==['route'] and result['execution_calls']==0

@pytest.mark.parametrize('query,mode,status',[('Hello','DIRECT_RESPONSE','SUCCEEDED'),('Book a hotel','HUMAN','BLOCKED')])
def test_direct_and_human_hook_paths_do_not_invoke(factory,client,query,mode,status):
    result=request(RuntimeService(factory),query)
    assert (result['mode'],result['status'],result['execution_calls'])==(mode,status,0)

def test_multi_step_execution_passes_structured_prior_evidence(factory,ready):
    calls=[]
    class Executor(FakeExecutor):
        def invoke(self,envelope):
            calls.append(envelope);return super().invoke(envelope)
    result=request(RuntimeService(factory,executor=Executor()),'Find a stop then explain it')
    assert result['status']=='SUCCEEDED' and result['mode']=='WORKFLOW' and result['execution_calls']==2
    assert calls[1].prior_summaries==[result['evidence'][0]['summary']]
    assert calls[0].revision_id and calls[0].context_fingerprint and calls[0].dependency is None
    assert 'ref:' not in calls[0].model_dump_json()

def test_executor_failure_retries_and_replans_are_bounded_and_traced(factory,ready):
    calls=[]
    class Broken:
        def invoke(self,envelope):
            calls.append(envelope);raise __import__('services.studio_api.evaluation_adapters',fromlist=['AdapterFailure']).AdapterFailure('INFRASTRUCTURE_FAILURE','secret credential must not leak',True)
    result=request(RuntimeService(factory,executor=Broken()))
    assert result['status'] in {'FAILED','BLOCKED'} and result['execution_calls']==4 and result['replans']==1
    assert calls[0].invocation_id==calls[1].invocation_id!=calls[2].invocation_id
    assert all(e['stage']=='execution' for e in result['errors'])
    assert 'secret' not in str(result)
    with factory() as db:
        trace=list(db.scalars(select(RuntimeTrace).where(RuntimeTrace.run_id==result['id'],RuntimeTrace.status=='FAILED')))
        assert len(trace)==4 and all(t.node=='execution' for t in trace)

@pytest.mark.parametrize('raises',[True,False])
def test_evaluator_failure_is_bounded(factory,ready,raises):
    class Evaluator:
        count=0
        def evaluate(self,context):
            self.count+=1
            if raises:raise RuntimeError('private judge details')
            return False
    evaluator=Evaluator();result=request(RuntimeService(factory,evaluator=evaluator))
    assert evaluator.count==2 and result['replans']==1 and result['status']=='PARTIAL'
    assert result['execution_calls']==1 and 'private judge' not in str(result)

def test_unhealthy_and_wrong_environment_entries_are_excluded(factory,ready):
    with factory.begin() as db:
        rows=list(db.scalars(select(CapabilityRegistryEntry)));rows[0].health_metadata={'status':'UNAVAILABLE'}
    result=request(RuntimeService(factory))
    assert result['status']=='SUCCEEDED' and result['provenance'][0]['capability']!=rows[0].capability_key
    result=request(RuntimeService(factory),environment='UAT')
    assert result['status'] in {'FAILED','BLOCKED'} and result['execution_calls']==0

@pytest.mark.parametrize('mode',['target','dependency','steps'])
def test_untrusted_planner_cannot_invent_targets_or_operations(factory,ready,mode):
    class Planner:
        def plan(self,context):
            cap=context.candidates[0].capability
            if mode=='target':return Plan(mode='EXPERT',steps=[Step(capability='invented',kind='EXPERT')])
            if mode=='dependency':return Plan(mode='DIRECT_TOOL',steps=[Step(capability=cap,kind='DIRECT_TOOL',dependency='booking.pay:v1')])
            return {'mode':'WORKFLOW','steps':[{'capability':cap,'kind':'EXPERT'}]*4}
    result=request(RuntimeService(factory,planner=Planner()))
    assert result['status'] in {'FAILED','BLOCKED'} and result['execution_calls']==0 and result['errors'][0]['stage']=='planner_router'

def test_revocation_during_invocation_rejects_result_without_holding_db_locks(factory,ready):
    from services.studio_api import rollout_domain as rollout
    class Pausing(FakeExecutor):
        def invoke(self,envelope):
            with factory.begin() as db:rollout.command(db,Principal('reviewer'),ready['agent_id'],'DEV','PAUSE',2)
            return super().invoke(envelope)
    result=request(RuntimeService(factory,executor=Pausing()))
    assert result['status'] in {'FAILED','BLOCKED'} and result['evidence']==[]

def test_revocation_during_evaluation_removes_previously_accepted_evidence(factory,ready):
    from services.studio_api import rollout_domain as rollout
    class Evaluator:
        def evaluate(self,context):
            with factory.begin() as db:rollout.command(db,Principal('reviewer'),ready['agent_id'],'DEV','PAUSE',2)
            return True
    result=request(RuntimeService(factory,evaluator=Evaluator()))
    assert result['status'] in {'FAILED','BLOCKED'} and result['evidence']==[]
    assert result['errors'][-1]['stage']=='post_processing'

def test_requester_role_revocation_blocks_adapter_result(factory,ready):
    class Revoking(FakeExecutor):
        def invoke(self,envelope):
            with factory.begin() as db:
                for row in db.scalars(select(RoleAssignment).where(RoleAssignment.subject=='reviewer')):db.delete(row)
            return super().invoke(envelope)
    result=request(RuntimeService(factory,executor=Revoking()))
    assert result['status'] in {'FAILED','BLOCKED'} and not result['evidence']

def test_deadline_prevents_late_result_and_caps_retries(factory,ready):
    now=[0.0]
    class Slow(FakeExecutor):
        def invoke(self,envelope):
            assert envelope.deadline_monotonic==10;now[0]=61
            return super().invoke(envelope)
    result=request(RuntimeService(factory,executor=Slow(),clock=lambda:now[0]))
    assert result['status'] in {'FAILED','BLOCKED'} and result['execution_calls']==1 and not result['evidence']
    assert any(e['code']=='RUNTIME_DEADLINE' for e in result['errors'])

def test_runtime_api_permissions_privacy_and_strict_input(client,factory):
    from services.studio_api.main import create_app
    from fastapi.testclient import TestClient
    with TestClient(create_app(factory,{'consumer':{'name':'consumer'},'reviewer':{'name':'reviewer'},'other':{'name':'other'}})) as api:
        assert api.post('/runtime/requests',json={'query':'Hello'}).status_code==401
        assert api.post('/runtime/requests',headers={'Authorization':'Bearer other','Idempotency-Key':'other'},json={'query':'Hello'}).status_code==403
        api.headers['Authorization']='Bearer consumer'
        api.headers['Idempotency-Key']='request-one'
        assert api.post('/runtime/requests',json={'query':'Hello','environment':'DEV'}).status_code==403
        assert api.post('/runtime/requests',json={'query':'Hello','adapter':'https://invalid'}).status_code==422
        response=api.post('/runtime/requests',json={'query':'Hello confidential query'})
        assert response.status_code==200,response.text
        id=response.json()['id'];detail=api.get('/runtime/requests/'+id)
        assert detail.status_code==200 and 'confidential query' not in detail.text
        with factory.begin() as db:db.add(RoleAssignment(subject='other',role='AUTHENTICATED_USER',scope_type='platform',scope_id='*'))
        assert api.get('/runtime/requests/'+id,headers={'Authorization':'Bearer other'}).status_code==404
        assert api.get('/runtime/requests/'+id,headers={'Authorization':'Bearer reviewer'}).status_code==404

def test_production_consumer_uses_only_current_bound_release(factory,client):
    agent=client.post('/agents',json={'name':'Production runtime provider'}).json()
    version=create_manifest_version(client,agent['id']).json()
    promote(client,version,['DEV_READY','UAT_READY','CERTIFIED','STAGING','PRODUCTION'])
    id=activate(factory,version['id'],'PROD')
    service=RuntimeService(factory)
    result=service.run(Principal('consumer'),{'query':'Find a quiet stop','entities':{'route':'route'}})
    assert result['status']=='SUCCEEDED' and result['provenance'][0]['release_id']==id
    from services.studio_api import promotion_domain as promotion
    from services.studio_api.promotion_models import PromotionBinding
    from services.studio_api.release_models import EnvironmentRelease
    with factory.begin() as db:
        row=db.get(EnvironmentRelease,id);binding=db.get(PromotionBinding,row.approval_id)
        promotion.revoke_policy(db,Principal('reviewer'),binding.policy_version_id)
    result=service.run(Principal('consumer'),{'query':'Find a quiet stop','entities':{'route':'route'}})
    assert result['status'] in {'FAILED','BLOCKED'} and result['execution_calls']==0


def test_runtime_canary_uses_selected_exact_candidate_and_pause_blocks(factory,client,ready):
    from services.studio_api import rollout_domain as rollout
    from services.studio_api.seed_release_helpers import prepare_release
    from services.studio_api.release_worker import ReleaseWorker
    document=manifest();document['system_prompt']+=' Candidate revision.'
    second=create_manifest_version(client,ready['agent_id'],document).json()
    promote(client,second,['DEV_READY']);candidate=prepare_release(factory,second['id'],'DEV')
    ReleaseWorker(factory).drain()
    with factory.begin() as db:
        rollout.command(db,Principal('reviewer'),ready['agent_id'],'DEV','INTERNAL',2,candidate)
        rollout.command(db,Principal('reviewer'),ready['agent_id'],'DEV','CANARY',3,candidate)
    service=RuntimeService(factory);retrieve=service.authority.retrieve
    def selected(context):
        import hashlib
        context.seed=next(str(i) for i in range(100) if int(hashlib.sha256((str(i)+ready['agent_id']+'DEV').encode()).hexdigest()[:8],16)%100<10)
        return retrieve(context)
    service.authority.retrieve=selected
    result=request(service)
    assert result['status']=='SUCCEEDED' and result['provenance'][0]['release_id']==candidate
    with factory.begin() as db:rollout.command(db,Principal('reviewer'),ready['agent_id'],'DEV','PAUSE',4)
    assert request(service)['execution_calls']==0


def test_injected_search_cannot_bypass_environment_or_local_authority(factory,ready):
    from services.studio_api.registry import SqlCapabilitySearch,CapabilitySearchQuery
    with factory.begin() as db:found=SqlCapabilitySearch().search(db,CapabilitySearchQuery(environment='DEV'))
    class Search:
        def search(self,db,query):return found
    result=request(RuntimeService(factory,search=Search()),environment='PROD')
    assert result['status'] in {'FAILED','BLOCKED'} and result['execution_calls']==0


def test_manifest_permission_is_filtered_before_planning(factory,client):
    document=manifest();document['permissions']={'required_permissions':['registry.publish']}
    agent=client.post('/agents',json={'name':'Permission-filtered provider'}).json()
    version=create_manifest_version(client,agent['id'],document).json()
    promote(client,version,['DEV_READY','UAT_READY','CERTIFIED','STAGING','PRODUCTION']);activate(factory,version['id'],'PROD')
    # A read-only runtime caller cannot acquire a privileged capability by asking the planner.
    with factory.begin() as db:db.add(RoleAssignment(subject='limited',role='AUTHENTICATED_USER',scope_type='platform',scope_id='*'))
    with factory.begin() as db:db.add(RoleAssignment(subject='limited',role='AUDITOR',scope_type='agent',scope_id=agent['id'],agent_id=agent['id']))
    result=RuntimeService(factory).run(Principal('limited'),{'query':'Find stop','entities':{'route':'route'}})
    assert result['status'] in {'FAILED','BLOCKED'} and result['execution_calls']==0


def test_registry_required_entity_is_checked_before_invocation(factory,client):
    document=manifest();document['routing']['required_entities']=['route','destination']
    agent=client.post('/agents',json={'name':'Specific input requirements'}).json()
    version=create_manifest_version(client,agent['id'],document).json();promote(client,version,['DEV_READY']);activate(factory,version['id'],'DEV')
    result=request(RuntimeService(factory))
    assert result['status']=='NEEDS_CLARIFICATION' and result['missing_entities']==['destination'] and result['execution_calls']==0


from .test_bindings import bound_version

def test_write_capability_requires_future_human_workflow_and_cannot_execute(factory,client,bound_version):
    from services.studio_api.seed_bindings import prepare_context
    from services.studio_api.models import AgentVersion
    from services.studio_api import promotion_domain as promotion
    with factory.begin() as db:
        prepare_context(db,Principal('reviewer'),db.get(AgentVersion,bound_version['id']),env='DEV')
    activate(factory,bound_version['id'],'DEV')
    assert client.get('/registry/capabilities?environment=DEV').json()
    class Classifier:
        def classify(self,context):return Classification(intent='DISCOVERY')
    result=request(RuntimeService(factory,classifier=Classifier()))
    assert result['status'] in {'FAILED','BLOCKED'} and result['execution_calls']==0


@pytest.mark.parametrize('deadline',[False,True])
def test_replan_or_deadline_cannot_return_obsolete_evidence(factory,ready,deadline):
    from services.studio_api import rollout_domain as rollout
    now=[0.0]
    class Evaluator:
        def evaluate(self,context):
            with factory.begin() as db:rollout.command(db,Principal('reviewer'),ready['agent_id'],'DEV','PAUSE',2)
            if deadline:now[0]=61
            return False
    result=request(RuntimeService(factory,evaluator=Evaluator(),clock=lambda:now[0]))
    assert result['status'] in {'FAILED','BLOCKED'} and result['evidence']==[] and result['provenance']==[]
    assert result['errors'][-1]=={'stage':'post_processing','code':'RUNTIME_RESULT_AUTHORITY_LOST'}


def test_postgres_pause_commits_while_provider_is_inflight(factory,ready):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from services.studio_api import rollout_domain as rollout
    if factory.kw['bind'].dialect.name!='postgresql':pytest.skip('Requires PostgreSQL barrier')
    entered,withdrawn=Event(),Event()
    class Executor(FakeExecutor):
        def invoke(self,envelope):
            entered.set();assert withdrawn.wait(timeout=10)
            return super().invoke(envelope)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(request,RuntimeService(factory,executor=Executor()))
        assert entered.wait(timeout=10)
        with factory.begin() as db:rollout.command(db,Principal('reviewer'),ready['agent_id'],'DEV','PAUSE',2)
        withdrawn.set();result=future.result(timeout=20)
    assert result['status'] in {'FAILED','BLOCKED'} and result['evidence']==[]


def test_optional_trace_sink_failure_does_not_break_durable_trace(factory,client):
    class Hook:
        def observe(self,*args):raise RuntimeError('telemetry unavailable')
    result=request(RuntimeService(factory,trace_hook=Hook()),'Hello')
    assert result['status']=='SUCCEEDED'
    with factory() as db:assert db.scalar(select(RuntimeTrace).where(RuntimeTrace.run_id==result['id']))
