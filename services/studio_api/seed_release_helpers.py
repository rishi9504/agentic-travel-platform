"""Explicit local demo support; never called at startup or by serving paths."""
from datetime import timedelta
from sqlalchemy import select
from services.studio_api import binding_domain as binding, domain, evaluation_domain as ev, promotion_domain as promotion, release_domain as release, rollout_domain as rollout
from services.studio_api.authorization import Principal
from services.studio_api.models import AgentManifestRecord, AgentVersion, EvaluationRun, PromotionRequest
from services.studio_api.binding_models import EnvironmentSelection, BindingSetVersion, EnvironmentBindingVersion, PlatformRelease, CertificationContextAssertion
from services.studio_api.release_models import EnvironmentRelease
from services.studio_api.promotion_models import CertificationRecord, PromotionPolicyVersion
from services.studio_api.promotion_policy import PolicyDocument
from services.studio_api.evaluation_domain import canonical_hash
from services.studio_api.evaluation_worker import EvaluationWorker
from services.studio_api.release_worker import ReleaseWorker
from services.studio_api.seed_promotion import prepare_evidence, policy_document

ACTOR = Principal('reviewer')
ENV = {'DEV_READY':'DEV', 'UAT_READY':'UAT', 'CERTIFIED':'UAT', 'STAGING':'STAGING', 'PRODUCTION':'PROD'}


def context(factory, version_id, env, actor=ACTOR):
    with factory.begin() as db:
        version = db.get(AgentVersion, version_id)
        promotion.approve_risk(db, actor, version_id, 'HIGH')
        manifest = db.get(AgentManifestRecord, version_id).document
        current = db.get(EnvironmentSelection, (version.agent_id, env))
        expected = set(manifest['tool_dependencies'] + manifest['data_source_dependencies'])
        if current:
            from services.studio_api.binding_models import EnvironmentSelectionRevision
            revision = db.get(EnvironmentSelectionRevision, current.revision_id)
            bindings = db.get(BindingSetVersion, revision.binding_set_id)
            if {db.get(EnvironmentBindingVersion, id).dependency for id in bindings.binding_ids} == expected: return revision.id
        ids, contracts = [], {}
        for kind, dependencies in [('TOOL', manifest['tool_dependencies']), ('DATA', manifest['data_source_dependencies'])]:
            for dependency in dependencies:
                name, number = dependency.rsplit(':v', 1)
                contracts[name] = {'minimum': int(number), 'maximum': int(number)}
                doc = {'dependency': dependency, 'kind': kind, 'contract_digest': 'sha256:'+'1'*64,
                    'endpoint_reference':'ref:local/fixture', 'service_identity_reference':'ref:local/scoped-identity',
                    'resource_scope':'fixture-corpus', 'quota_scope':'fixture-budget', 'dependency_environment':env,
                    'allowed_operations':['search'], 'side_effect':'READ_ONLY', 'assurance':'EXACT'}
                if kind == 'DATA': doc['data_access'] = {'tenant_scope':version.agent_id, 'document_scopes':['approved-corpus'],
                    'index_version':'index-v1', 'pipeline_version':'pipeline-v1', 'observed_at':promotion.utcnow().isoformat(), 'max_age_seconds':86400}
                row = binding.publish_binding(db, actor, version.agent_id, env, doc)
                ids.append(row.id)
                for category in ['ENFORCEMENT'] + (['DATA_AUTHORIZATION'] if kind == 'DATA' else []):
                    binding.attest(db, actor, row.id, category, 'ref:evidence/local', 'sha256:'+'2'*64, promotion.utcnow()+timedelta(days=1))
        bindings = binding.publish_set(db, actor, version.agent_id, env, 'registry-fixture', ids, [])
        releases=[]
        for component in ['STUDIO','RUNTIME']:
            doc={'component':component, 'source_commit':'abcdef1', 'tag':'registry-fixture', 'manifest_versions':{'minimum':1,'maximum':1}, 'contracts':contracts, 'capabilities':[]}
            digest='sha256:'+canonical_hash(doc)
            row=db.scalar(select(PlatformRelease).where(PlatformRelease.component==component, PlatformRelease.artifact_digest==digest))
            if not row: row=binding.publish_platform(db, actor, {**doc,'artifact_digest':digest})
            releases.append(row.id)
        return binding.select_environment(db, actor, version.agent_id, env, {'expected_generation':current.generation if current else 0,
            'binding_set_id':bindings.id,'studio_release_id':releases[0],'runtime_release_id':releases[1],'enabled_capabilities':[]}).id


def bound_policy(factory, version_id, target, actor=ACTOR, assets=None):
    ids=assets or prepare_evidence(factory, version_id, admin_subject=actor.name)
    revision=context(factory, version_id, ENV[target], actor)
    with factory.begin() as db:
        run=ev.submit_run(db, actor, version_id, ids['dataset'], ids['suite'], 'local-bound-'+version_id+'-'+target, context_revision_id=revision)
        run_id=run.id
    worker=EvaluationWorker(factory)
    try: worker.drain('registry-bound')
    finally: worker.call_pool.shutdown(wait=True)
    with factory.begin() as db:
        if target in {'STAGING','PRODUCTION'}: assertion(db, version_id, revision, run_id, actor)
        doc=policy_document(target, ids['dataset'], ids['suite'], ids['evaluator'])
        doc.update(context='BOUND_V1', context_revision_id=revision)
        digest=canonical_hash(PolicyDocument.model_validate(doc).model_dump(mode='json'))
        policy=db.scalar(select(PromotionPolicyVersion).where(PromotionPolicyVersion.content_hash==digest,PromotionPolicyVersion.revoked_at.is_(None)))
        if not policy: policy=promotion.publish_policy(db, actor, 'local-bound-'+version_id+'-'+target, doc)
        promotion.activate_policy(db, actor, policy.id)
        return {**ids, "bound_run":run_id, "policy":policy.id, "revision":revision}


def assertion(db, version_id, revision, run_id, actor=ACTOR):
    existing=binding.assertion_for(db, version_id, revision)
    if existing and binding.assertion_valid(db, existing, db.get(AgentVersion,version_id)): return existing.id
    cert=db.scalar(select(CertificationRecord).where(CertificationRecord.version_id==version_id))
    return binding.issue_assertion(db, actor, version_id, cert.id, revision, [run_id]).id


def prepare_release(factory, version_id, env, actor=ACTOR):
    revision=context(factory, version_id, env, actor)
    with factory.begin() as db:
        existing=db.scalar(select(EnvironmentRelease).where(EnvironmentRelease.version_id==version_id,EnvironmentRelease.environment==env))
        if existing: return existing.id
        approval=db.scalar(select(PromotionRequest).where(PromotionRequest.version_id==version_id,PromotionRequest.target=={v:k for k,v in ENV.items() if k!='CERTIFIED'}[env], PromotionRequest.status=='APPROVED'))
        assertion_id=None
        if env!='DEV':
            run=db.scalar(select(EvaluationRun).where(EvaluationRun.target_version_id==version_id,EvaluationRun.context_revision_id==revision, EvaluationRun.state=='COMPLETED').order_by(EvaluationRun.created_at.desc()))
            assertion_id=assertion(db,version_id,revision,run.id,actor)
        row=release.create(db,actor,version_id,env,revision,approval.id,assertion_id)
        return row.id


def activate(factory, version_id, env, actor=ACTOR):
    id=prepare_release(factory,version_id,env,actor)
    ReleaseWorker(factory).drain()
    with factory.begin() as db:
        row=db.get(EnvironmentRelease,id)
        old=rollout.current(db,row.agent_id,env)
        if old and old.primary_id==id and rollout.route_eligible(db,row): return id
        generation=old.generation if old else 0
        rollout.command(db,actor,row.agent_id,env,'INTERNAL',generation,id)
        rollout.command(db,actor,row.agent_id,env,'FULL',generation+1,id)
    return id
