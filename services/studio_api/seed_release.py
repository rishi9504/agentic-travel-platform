"""Repeatable local release demo; no network deployment or real traffic."""
import argparse
import json
from sqlalchemy import select
from . import domain, promotion_domain as promotion, release_domain as release, rollout_domain as rollout, seed_release_helpers as fixtures
from .authorization import Principal
from .database import session_factory
from .errors import DomainError
from .models import Agent, AgentVersion, PromotionRequest
from .promotion_models import CertificationRecord, PromotionBinding
from .release_models import EnvironmentRelease, ReleaseEvent, ReleaseExecution, RolloutRevision
from .release_worker import ReleaseWorker
from .seed_bindings import manifest


class FailedSmoke:
    def execute(self, claim): return {**claim, 'outcome': 'FAIL' if claim['phase']=='SMOKE' else 'PASS'}


def inspect_demo(factory, agent_id):
    with factory.begin() as db:
        promotion.lock_governance(db)
        rows=list(db.scalars(select(EnvironmentRelease).where(EnvironmentRelease.agent_id==agent_id).order_by(EnvironmentRelease.created_at)))
        history=list(db.scalars(select(RolloutRevision).where(RolloutRevision.agent_id==agent_id).order_by(RolloutRevision.generation)))
        return {'agent_id':agent_id,'assurance':'LOCAL_SIMULATED','releases':[{'id':row.id,'version_id':row.version_id,'observed':db.get(ReleaseExecution,row.id).state} for row in rows],
            'rollouts':[{'generation':row.generation,'action':row.action,'allocation':row.allocation,'primary':row.primary_id,'candidate':row.candidate_id} for row in history],
            'current_simulated_route':rollout.simulate_route(db,agent_id,'PROD',0)}


def seed(factory, admin_subject='reviewer'):
    admin,owner=Principal(admin_subject),Principal('builder')
    with factory.begin() as db:
        agent=db.scalar(select(Agent).where(Agent.name=='Task 005.2 local release demo'))
        if not agent:agent=domain.create_agent(db,'Task 005.2 local release demo','Explicit simulated release scenario',owner)
        agent_id=agent.id
        complete=db.scalar(select(ReleaseEvent.id).join(EnvironmentRelease,ReleaseEvent.release_id==EnvironmentRelease.id).where(EnvironmentRelease.agent_id==agent_id,ReleaseEvent.kind=='DEMO_COMPLETED'))
    if complete:return inspect_demo(factory,agent_id)
    versions=[];shared=None
    for number in [1,2]:
        with factory.begin() as db:
            version=db.scalar(select(AgentVersion).where(AgentVersion.agent_id==agent_id,AgentVersion.number==number))
            if not version:
                document=manifest(data=True);document['system_prompt']+=f' Local revision {number}.'
                version=domain.create_version(db,agent_id,actor=owner,manifest_schema_version=1,manifest=document)
            if version.state=='DRAFT':
                request=domain.request_promotion(db,version.id,'DEV_READY',owner)
                domain.review(db,request.id,'EVALUATION','APPROVED','Explicit local bootstrap review',admin)
                domain.decide(db,request.id,'APPROVED','Bootstrap approved',admin)
            version_id=version.id
        for target in ['UAT_READY','CERTIFIED','STAGING','PRODUCTION']:
            with factory() as db:state=db.get(AgentVersion,version_id).state
            if domain.NEXT.get(state)!=target:continue
            ids=fixtures.bound_policy(factory,version_id,target,admin,assets=shared)
            shared={k:ids[k] for k in ['dataset','suite','evaluator']}
            with factory.begin() as db:
                request=db.scalar(select(PromotionRequest).where(PromotionRequest.version_id==version_id,PromotionRequest.target==target,PromotionRequest.status=='PENDING'))
                if not request:request=domain.request_promotion(db,version_id,target,owner)
                domain.review(db,request.id,'EVALUATION','APPROVED','Independent bound local evidence review',admin)
                promotion.assess(db,admin,request.id)
                domain.decide(db,request.id,'APPROVED','Bound evidence and context reviewed',admin)
        if shared is None:
            from .seed_promotion import prepare_evidence
            ids=prepare_evidence(factory,version_id,admin_subject=admin.name)
            shared={k:ids[k] for k in ['dataset','suite','evaluator']}
        versions.append(version_id)
    first=fixtures.activate(factory,versions[0],'PROD',admin)
    def intent(version_id,key):
        revision=fixtures.context(factory,version_id,'PROD',admin)
        with factory.begin() as db:
            from .models import EvaluationRun
            run=db.scalar(select(EvaluationRun).where(EvaluationRun.target_version_id==version_id,EvaluationRun.context_revision_id==revision,EvaluationRun.state=='COMPLETED').order_by(EvaluationRun.created_at.desc()))
            assertion=fixtures.assertion(db,version_id,revision,run.id,admin)
            approval=db.scalar(select(PromotionRequest).where(PromotionRequest.version_id==version_id,PromotionRequest.target=='PRODUCTION',PromotionRequest.status=='APPROVED'))
            payload={'version_id':version_id,'environment':'PROD','revision_id':revision,'approval_id':approval.id,'assertion_id':assertion}
            row=promotion.create_once(db,admin,'release.request',key,payload,EnvironmentRelease,'release.manage',
                lambda:release.create(db,admin,version_id,'PROD',revision,approval.id,assertion),agent_id)
            return row.id
    failed=intent(versions[1],'local-demo-failed-smoke')
    ReleaseWorker(factory,FailedSmoke()).drain()
    second=intent(versions[1],'local-demo-passing-smoke')
    ReleaseWorker(factory).drain()
    with factory.begin() as db:
        previous=rollout.current(db,agent_id,'PROD');generation=previous.generation
        for action,id in [('INTERNAL',second),('CANARY',second),('FULL',second),('ROLLBACK',first)]:
            revision=rollout.command(db,admin,agent_id,'PROD',action,generation,id);generation=revision.generation
        approval=db.get(PromotionRequest,db.get(EnvironmentRelease,first).approval_id)
        binding=db.get(PromotionBinding,approval.id)
        promotion.revoke_policy(db,admin,binding.policy_version_id)
        try:
            with db.begin_nested():rollout.command(db,admin,agent_id,'PROD','ROLLBACK',generation,second)
        except DomainError as exc:
            release.event(db,db.get(EnvironmentRelease,second),'ROLLBACK_BLOCKED',admin.name,{'blocker':exc.message})
        rollout.command(db,admin,agent_id,'PROD','PAUSE',generation)
        release.event(db,db.get(EnvironmentRelease,first),'DEMO_COMPLETED',admin.name,{'failed_smoke_release':failed,'simulated':True})
    return inspect_demo(factory,agent_id)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--admin-subject',default='reviewer')
    args=parser.parse_args()
    print(json.dumps(seed(session_factory(),args.admin_subject),indent=2))


if __name__=='__main__':main()
