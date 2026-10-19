import hashlib
import pytest
from sqlalchemy import select
from services.studio_api.authorization import Principal
from services.studio_api import rollout_domain as rollout,promotion_domain as promotion,binding_domain as binding
from services.studio_api.models import AgentVersion,RoleAssignment
from services.studio_api.binding_models import BindingAttestation,BindingSetVersion,EnvironmentSelection,EnvironmentSelectionRevision,CertificationContextAssertion
from services.studio_api.release_models import EnvironmentRelease
from services.super_agent.orchestrator import RuntimeService
from services.super_agent.providers import FakePlanner,FakeExecutor
from services.super_agent.contracts import Observation
from .test_super_agent import ready,request
from .test_manifest_registry import manifest,create_manifest_version,promote
from services.studio_api.seed_release_helpers import activate,prepare_release
from services.studio_api.release_worker import ReleaseWorker


def candidate(factory,client,ready):
    document=manifest();document['system_prompt']+=' Canary candidate.'
    version=create_manifest_version(client,ready['agent_id'],document).json();promote(client,version,['DEV_READY'])
    id=prepare_release(factory,version['id'],'DEV');ReleaseWorker(factory).drain()
    return version,id


def test_runtime_canary_bucket_is_stable_on_replay(factory,client,ready):
    version,id=candidate(factory,client,ready)
    with factory.begin() as db:
        rollout.command(db,Principal('reviewer'),ready['agent_id'],'DEV','INTERNAL',2,id)
        rollout.command(db,Principal('reviewer'),ready['agent_id'],'DEV','CANARY',3,id)
    service=RuntimeService(factory);body={'query':'Find stop','environment':'DEV','entities':{'route':'route'}}
    result=service.run(Principal('reviewer'),body,'canary-stable')
    from services.studio_api.runtime_models import RuntimeControl
    with factory.begin() as db:
        seed=db.get(RuntimeControl,result['id']).seed
        bucket=int(hashlib.sha256((seed+ready['agent_id']+'DEV').encode()).hexdigest()[:8],16)%100
        expected=rollout.simulate_route(db,ready['agent_id'],'DEV',bucket)
    assert result['evidence'][0]['release_id']==expected
    assert service.run(Principal('reviewer'),body,'canary-stable')==result


def test_runtime_pause_and_invalid_candidate_fail_closed(factory,client,ready):
    version,id=candidate(factory,client,ready)
    seed=next(str(i) for i in range(1000) if int(hashlib.sha256((str(i)+ready['agent_id']+'DEV').encode()).hexdigest()[:8],16)%100<10)
    service=RuntimeService(factory,seed_factory=lambda:seed)
    with factory.begin() as db:rollout.command(db,Principal('reviewer'),ready['agent_id'],'DEV','INTERNAL',2,id)
    internal=request(service)
    assert internal['evidence'][0]['release_id']==ready['release_id']
    with factory.begin() as db:
        rollout.command(db,Principal('reviewer'),ready['agent_id'],'DEV','CANARY',3,id)
        promotion.lock_governance(db);db.get(AgentVersion,version['id']).state='DEPRECATED'
    blocked=request(service)
    assert blocked['status']=='BLOCKED' and blocked['execution_calls']==0
    with factory.begin() as db:rollout.command(db,Principal('reviewer'),ready['agent_id'],'DEV','PAUSE',4)
    assert request(service)['status']=='BLOCKED'


@pytest.mark.parametrize('mutation',['binding','rollback','deprecation','attestation','expiry','role'])
def test_runtime_binding_and_rollout_drift_block_old_plan(factory,ready,mutation):
    class Planner(FakePlanner):
        def plan(self,context):
            plan=super().plan(context)
            with factory.begin() as db:
                promotion.lock_governance(db)
                row=db.get(EnvironmentRelease,ready['release_id'])
                if mutation=='binding':
                    selected=db.get(EnvironmentSelection,(ready['agent_id'],'DEV'));revision=db.get(EnvironmentSelectionRevision,selected.revision_id)
                    binding.select_environment(db,Principal('reviewer'),ready['agent_id'],'DEV',{'expected_generation':selected.generation,'binding_set_id':revision.binding_set_id,'studio_release_id':revision.studio_release_id,'runtime_release_id':revision.runtime_release_id,'enabled_capabilities':revision.enabled_capabilities})
                elif mutation=='rollback':rollout.command(db,Principal('reviewer'),ready['agent_id'],'DEV','ROLLBACK',2,ready['release_id'])
                elif mutation=='deprecation':db.get(AgentVersion,ready['id']).state='DEPRECATED'
                elif mutation=='role':
                    for role in db.scalars(select(RoleAssignment).where(RoleAssignment.subject=='reviewer')):db.delete(role)
                else:
                    from datetime import timedelta
                    bindings=db.get(BindingSetVersion,row.intent['binding_set_id'])
                    attestation=db.scalar(select(BindingAttestation).where(BindingAttestation.binding_id.in_(bindings.binding_ids)))
                    if mutation=='attestation':attestation.revoked_at=promotion.utcnow()
                    else:attestation.expires_at=promotion.utcnow()-timedelta(seconds=1)
            return plan
    result=request(RuntimeService(factory,planner=Planner()))
    assert result['status']=='BLOCKED' and result['execution_calls']==0


@pytest.mark.parametrize('mutation',['policy','certificate','expiry'])
def test_runtime_current_policy_and_certificate_rechecked_before_dispatch(factory,client,ready,mutation):
    from services.studio_api.promotion_models import PromotionBinding,CertificationRecord
    from datetime import timedelta
    promote(client,ready,['UAT_READY','CERTIFIED','STAGING','PRODUCTION']);id=activate(factory,ready['id'],'PROD')
    class Planner(FakePlanner):
        def plan(self,context):
            plan=super().plan(context)
            with factory.begin() as db:
                promotion.lock_governance(db);release=db.get(EnvironmentRelease,id)
                if mutation=='policy':promotion.revoke_policy(db,Principal('reviewer'),db.get(PromotionBinding,release.approval_id).policy_version_id)
                else:
                    assertion=db.get(CertificationContextAssertion,release.assertion_id)
                    if mutation=='certificate':promotion.revoke_certificate(db,Principal('reviewer'),assertion.certificate_id,'Runtime fixture')
                    else:db.get(CertificationRecord,assertion.certificate_id).expires_at=promotion.utcnow()-timedelta(seconds=1)
            return plan
    result=RuntimeService(factory,planner=Planner()).run(Principal('consumer'),{'query':'Find stop','entities':{'route':'route'}})
    assert result['status']=='BLOCKED' and result['execution_calls']==0


def test_runtime_revocation_before_dispatch_prevents_invocation(factory,ready):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    if factory.kw['bind'].dialect.name!='postgresql':pytest.skip('Requires PostgreSQL barrier')
    planned,withdrawn=Event(),Event()
    class Planner(FakePlanner):
        def plan(self,context):
            result=super().plan(context);planned.set();assert withdrawn.wait(timeout=10);return result
    with ThreadPoolExecutor(max_workers=1) as pool:
        result=pool.submit(request,RuntimeService(factory,planner=Planner()))
        assert planned.wait(timeout=10)
        with factory.begin() as db:rollout.command(db,Principal('reviewer'),ready['agent_id'],'DEV','PAUSE',2)
        withdrawn.set();response=result.result(timeout=20)
    assert response['status']=='BLOCKED' and response['execution_calls']==0


@pytest.mark.parametrize('change',['schema','adapter'])
def test_runtime_plan_injection_and_unknown_schema_rejected(factory,client,change):
    document=manifest()
    if change=='schema':document['output_schema_ref']='unknown:v1'
    else:document['model']['provider']='unregistered-transport'
    agent=client.post('/agents',json={'name':'Untrusted contracts'}).json()
    version=create_manifest_version(client,agent['id'],document).json();promote(client,version,['DEV_READY']);activate(factory,version['id'],'DEV')
    result=request(RuntimeService(factory))
    assert result['status']=='BLOCKED' and result['execution_calls']==0


def test_runtime_scope_filter_precedes_planner(factory,client):
    agents=[]
    for index in [0,1]:
        document=manifest(capabilities=[{'key':'scoped_capability_'+str(index),'description':'Scoped route fixture'}])
        agent=client.post('/agents',json={'name':'Scope '+str(index)}).json()
        version=create_manifest_version(client,agent['id'],document).json();promote(client,version,['DEV_READY','UAT_READY','CERTIFIED','STAGING','PRODUCTION']);activate(factory,version['id'],'PROD');agents.append(agent['id'])
    with factory.begin() as db:db.add(RoleAssignment(subject='scoped',role='AUTHENTICATED_USER',scope_type='agent',scope_id=agents[0],agent_id=agents[0]))
    seen=[]
    class Planner(FakePlanner):
        def plan(self,context):seen.extend(context.candidates);return super().plan(context)
    result=RuntimeService(factory,planner=Planner()).run(Principal('scoped'),{'query':'Find stop','entities':{'route':'route'}})
    assert result['status']=='SUCCEEDED' and {c.agent_id for c in seen}=={agents[0]}


def test_runtime_admission_counts_every_physical_authentication_retry(factory,ready):
    from services.studio_api.evaluation_runtime import InMemoryRateLimitCoordinator
    from services.studio_api.evaluation_adapters import AdapterFailure
    class Admission(InMemoryRateLimitCoordinator):
        count=0
        def reserve(self,*args,**kwargs):self.count+=1;return super().reserve(*args,**kwargs)
    class Executor(FakeExecutor):
        identities=[]
        def invoke(self,envelope):
            self.identities.append(envelope.invocation_id)
            if len(self.identities)==1:raise AdapterFailure('AUTHENTICATION_FAILURE','Expired fake identity',True)
            return super().invoke(envelope)
    admission=Admission();executor=Executor();result=request(RuntimeService(factory,admission=admission,executor=executor))
    assert result['status']=='SUCCEEDED' and admission.count==result['calls']==6
    assert executor.identities[0]==executor.identities[1] and result['usage_tokens']==12
    assert all(not reservation.active for reservation in admission.reservations.values())


def test_runtime_repeatable_explicit_demo_covers_contract(factory,client):
    from services.super_agent.demo import seed
    result=seed(factory)
    assert result['assurance']=='LOCAL_SIMULATED'
    assert {name:run['status'] for name,run in result['requests'].items()}=={'direct_tool':'SUCCEEDED','expert':'SUCCEEDED','workflow':'SUCCEEDED','clarification':'NEEDS_CLARIFICATION','canary':'SUCCEEDED','pause':'BLOCKED','stale_context':'BLOCKED'}
    assert seed(factory)==result
