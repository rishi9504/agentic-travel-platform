"""Explicit repeatable local runtime/release fixtures; no startup mutations."""
import argparse,hashlib,json
from sqlalchemy import select
from services.studio_api import domain,promotion_domain as promotion,rollout_domain as rollout,binding_domain as binding
from services.studio_api.authorization import Principal
from services.studio_api.models import Agent,AgentVersion
from services.studio_api.binding_models import EnvironmentSelection,EnvironmentSelectionRevision
from services.studio_api.release_models import EnvironmentRelease,ReleaseEvent
from services.studio_api.seed_release_helpers import activate,prepare_release
from services.studio_api.release_worker import ReleaseWorker
from services.studio_api.database import session_factory
from .providers import FakePlanner
from .orchestrator import RuntimeService

def document(number):
    return {'description':'Local route discovery fixture','system_prompt':'Read-only demonstration '+str(number),
        'model':{'provider':'fake','model':'fake'},'capabilities':[{'key':'discover_places_along_route','description':'Find route stops'},{'key':'explain_place','description':'Explain a stop'}],
        'routing':{'topics':['road_trip'],'required_entities':['route']},'tool_dependencies':['maps.search_along_route:v3'],
        'data_source_dependencies':[],'input_schema_ref':'discovery_request:v3','output_schema_ref':'discovery_response:v2','permissions':{},'risk':{}}

def seed(factory,admin_subject='reviewer'):
    admin,owner=Principal(admin_subject),Principal('builder')
    with factory.begin() as db:
        agent=db.scalar(select(Agent).where(Agent.name=='Task 006 local runtime demo'))
        if not agent:agent=domain.create_agent(db,'Task 006 local runtime demo','Explicit local read-only fixtures',owner)
        agent_id=agent.id
        complete=db.scalar(select(ReleaseEvent).join(EnvironmentRelease,ReleaseEvent.release_id==EnvironmentRelease.id).where(EnvironmentRelease.agent_id==agent_id,ReleaseEvent.kind=='RUNTIME_DEMO_COMPLETED'))
        if complete:return complete.details
    versions=[]
    for number in [1,2]:
        with factory.begin() as db:
            row=db.scalar(select(AgentVersion).where(AgentVersion.agent_id==agent_id,AgentVersion.number==number))
            if not row:row=domain.create_version(db,agent_id,actor=owner,manifest_schema_version=1,manifest=document(number))
            if row.state=='DRAFT':
                request=domain.request_promotion(db,row.id,'DEV_READY',owner)
                domain.review(db,request.id,'EVALUATION','APPROVED','Explicit fixture review',admin)
                domain.decide(db,request.id,'APPROVED','Local bootstrap',admin)
            versions.append(row.id)
    first=activate(factory,versions[0],'DEV',admin)
    chosen=next(str(i) for i in range(1000) if int(hashlib.sha256((str(i)+agent_id+'DEV').encode()).hexdigest()[:8],16)%100<10)
    service=RuntimeService(factory,seed_factory=lambda:chosen)
    output={'agent_id':agent_id,'assurance':'LOCAL_SIMULATED','requests':{}}
    def run(name,query,entities=None):
        result=service.run(admin,{'query':query,'environment':'DEV','entities':entities or {}},'runtime-demo-'+name)
        output['requests'][name]={'id':result['id'],'status':result['status'],'mode':result['mode'],'release_ids':sorted({e['release_id'] for e in result['evidence']})}
    run('direct_tool','Calculate distance',{'route':'local-route'})
    run('expert','Find a stop',{'route':'local-route'})
    run('workflow','Find a stop then explain it',{'route':'local-route'})
    run('clarification','Find a stop')
    second=prepare_release(factory,versions[1],'DEV',admin);ReleaseWorker(factory).drain()
    with factory.begin() as db:
        current=rollout.current(db,agent_id,'DEV');generation=current.generation
        rollout.command(db,admin,agent_id,'DEV','INTERNAL',generation,second)
        rollout.command(db,admin,agent_id,'DEV','CANARY',generation+1,second)
    run('canary','Find a stop',{'route':'local-route'})
    with factory.begin() as db:
        generation=rollout.current(db,agent_id,'DEV').generation
        rollout.command(db,admin,agent_id,'DEV','PAUSE',generation)
    run('pause','Find a stop',{'route':'local-route'})
    with factory.begin() as db:rollout.command(db,admin,agent_id,'DEV','ROLLBACK',generation+1,first)
    class Drift(FakePlanner):
        def plan(self,context):
            plan=super().plan(context)
            with factory.begin() as db:
                current=db.get(EnvironmentSelection,(agent_id,'DEV'));revision=db.get(EnvironmentSelectionRevision,current.revision_id)
                binding.select_environment(db,admin,agent_id,'DEV',{'expected_generation':current.generation,'binding_set_id':revision.binding_set_id,
                    'studio_release_id':revision.studio_release_id,'runtime_release_id':revision.runtime_release_id,'enabled_capabilities':revision.enabled_capabilities})
            return plan
    service.planner=Drift();run('stale_context','Find a stop',{'route':'local-route'})
    with factory.begin() as db:
        rollout.command(db,admin,agent_id,'DEV','PAUSE',generation+2)
        db.add(ReleaseEvent(release_id=first,kind='RUNTIME_DEMO_COMPLETED',actor=admin.name,details=output))
    return output

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--admin-subject',default='reviewer');args=parser.parse_args()
    print(json.dumps(seed(session_factory(),args.admin_subject),indent=2))
if __name__=='__main__':main()
