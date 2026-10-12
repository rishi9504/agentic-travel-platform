from copy import deepcopy
from datetime import timedelta
from sqlalchemy import select
import pytest
from services.studio_api import domain, release_domain as release, promotion_domain as promotion
from services.studio_api.authorization import Principal
from services.studio_api.models import AgentVersion, CapabilityRegistryEntry, EvaluationRun
from services.studio_api.release_models import ReleaseExecution, ReleaseEvent, ReleaseSmokeEvidence
from services.studio_api.release_worker import ReleaseWorker
from services.studio_api.seed_bindings import prepare_context
from .test_bindings import bound_version
from .test_promotion_policy import post


@pytest.fixture
def intent(client, factory, bound_version):
    with factory.begin() as db:
        ctx = prepare_context(db, Principal('reviewer'), db.get(AgentVersion, bound_version['id']), env='DEV')
    approval = client.get(f"/versions/{bound_version['id']}/promotions").json()[0]
    body = {'environment': 'DEV', 'revision_id': ctx['revision'], 'approval_id': approval['id']}
    response = post(client, f"/versions/{bound_version['id']}/releases", body, key='release-one')
    assert response.status_code == 201, response.text
    return {**response.json(), 'body': body, 'version': bound_version}


def test_release_restart_readiness_is_simulated_zero_and_does_not_publish(client, factory, intent):
    assert ReleaseWorker(factory).run_once()
    assert client.get(f"/releases/{intent['id']}").json()['observed_state'] == 'QUEUED'
    assert ReleaseWorker(factory).run_once()
    result = client.get(f"/releases/{intent['id']}")
    assert result.json()['observed_state'] == 'READY'
    assert result.json()['customer_allocation'] == 0 and result.json()['assurance'] == 'LOCAL_SIMULATED'
    assert 'ref:' not in result.text and 'binding_context' not in result.text
    with factory() as db:
        smoke = db.scalar(select(ReleaseSmokeEvidence))
        assert smoke.outcome == 'PASS' and smoke.evidence['simulated']
        assert not db.scalar(select(CapabilityRegistryEntry.id))


@pytest.mark.parametrize('changed', ['fence', 'intent_digest', 'operation_id', 'context_fingerprint', 'phase'])
def test_release_callback_identity_is_fenced(factory, intent, changed):
    with factory.begin() as db: claim = release.claim(db)
    bad = {**claim, 'outcome': 'PASS'}
    bad[changed] = -1 if changed == 'fence' else 'foreign'
    with factory.begin() as db: assert not release.accept(db, bad)
    with factory.begin() as db: assert release.accept(db, {**claim, 'outcome': 'PASS'})
    with factory.begin() as db: assert not release.accept(db, {**claim, 'outcome': 'PASS'})
    with factory() as db: assert db.get(ReleaseExecution, intent['id']).phase == 'SMOKE'


def test_release_lease_takeover_rejects_old_and_expired_callback(factory, intent):
    now = promotion.utcnow()
    with factory.begin() as db: old = release.claim(db, instant=now)
    later = now + timedelta(seconds=31)
    with factory.begin() as db: new = release.claim(db, instant=later)
    assert old['operation_id'] == new['operation_id'] and old['fence'] < new['fence']
    with factory.begin() as db: assert not release.accept(db, {**old, 'outcome': 'PASS'}, instant=later)
    with factory.begin() as db: assert release.accept(db, {**new, 'outcome': 'PASS'}, instant=later)


def test_release_cancel_fences_inflight_and_is_idempotent(client, factory, intent):
    with factory.begin() as db: claim = release.claim(db)
    path = f"/releases/{intent['id']}/cancel"
    assert post(client, path, token='owner').status_code == 403
    assert post(client, path).json()['observed_state'] == 'CANCELLED'
    assert post(client, path).json()['observed_state'] == 'CANCELLED'
    with factory.begin() as db: assert not release.accept(db, {**claim, 'outcome': 'PASS'})


def test_release_failed_smoke_stays_zero(client, factory, intent):
    class FailedSmoke:
        def execute(self, claim): return {**claim, 'outcome': 'FAIL' if claim['phase'] == 'SMOKE' else 'PASS'}
    ReleaseWorker(factory, FailedSmoke()).drain()
    detail = client.get(f"/releases/{intent['id']}").json()
    assert detail['observed_state'] == 'FAILED' and detail['customer_allocation'] == 0
    with factory() as db: assert db.scalar(select(ReleaseSmokeEvidence)).outcome == 'FAIL'


def test_release_retry_budget_and_deadline_are_durable(factory, intent):
    now = promotion.utcnow()
    for attempt in range(3):
        with factory.begin() as db: claim = release.claim(db, instant=now)
        with factory.begin() as db: assert release.accept(db, {**claim, 'outcome': 'RETRY'}, instant=now)
        now += timedelta(seconds=10)
    with factory() as db: assert db.get(ReleaseExecution, intent['id']).state == 'FAILED'


def test_release_receipt_and_controller_recheck_context_drift(client, factory, intent):
    with factory.begin() as db:
        claim = release.claim(db)
        prepare_context(db, Principal('reviewer'), db.get(AgentVersion, intent['version']['id']), env='DEV', operations=['create', 'update'])
    path = f"/versions/{intent['version']['id']}/releases"
    assert post(client, path, intent['body'], key='release-one').status_code == 409
    with factory.begin() as db: assert not release.accept(db, {**claim, 'outcome': 'PASS'})
    assert client.get(f"/releases/{intent['id']}").json()['observed_state'] == 'FAILED'


def test_release_rbac_and_body_cannot_inject_controller_or_exposure(client, intent):
    path = f"/versions/{intent['version']['id']}/releases"
    assert post(client, path, intent['body'], token='owner').status_code == 403
    body = {**intent['body'], 'controller_url': 'https://example.invalid', 'customer_allocation': 100}
    assert post(client, path, body).status_code == 422
    assert client.get(f"/releases/{intent['id']}", headers={'Authorization': 'Bearer user'}).status_code == 403
    retry = post(client, path, intent['body'], key='release-one')
    assert retry.status_code == 201 and retry.json()['id'] == intent['id']



def test_release_claim_concurrency_has_one_winner(factory, client, intent):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    if factory.kw['bind'].dialect.name != 'postgresql': pytest.skip('Requires PostgreSQL')
    barrier = Barrier(2)
    def claim():
        barrier.wait(timeout=10)
        with factory.begin() as db: return release.claim(db)
    with ThreadPoolExecutor(max_workers=2) as pool: claims = list(pool.map(lambda _: claim(), range(2)))
    assert sum(c is not None for c in claims) == 1
    with factory() as db: assert db.get(ReleaseExecution, intent['id']).fence == 1


def test_release_cancel_and_callback_are_serialized(factory, client, intent):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    if factory.kw['bind'].dialect.name != 'postgresql': pytest.skip('Requires PostgreSQL')
    with factory.begin() as db: claim = release.claim(db)
    cancelled, callback_started = Event(), Event()
    def cancel():
        with factory.begin() as db:
            release.cancel(db, Principal('reviewer'), intent['id'])
            cancelled.set()
            assert callback_started.wait(timeout=10)
    def callback():
        assert cancelled.wait(timeout=10)
        callback_started.set()
        with factory.begin() as db: return release.accept(db, {**claim, 'outcome': 'PASS'})
    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(cancel), pool.submit(callback)
        a.result(timeout=20)
        assert not b.result(timeout=20)
    with factory() as db: assert db.get(ReleaseExecution, intent['id']).state == 'CANCELLED'


def test_release_expired_deadline_cannot_accept_result(factory, intent):
    from services.studio_api.release_models import EnvironmentRelease
    with factory.begin() as db:
        claim = release.claim(db)
        deadline = promotion.aware(db.get(EnvironmentRelease, intent['id']).deadline_at)
    with factory.begin() as db: assert not release.accept(db, {**claim, 'outcome': 'PASS'}, instant=deadline)
    with factory.begin() as db: assert release.claim(db, instant=deadline).get('terminal')
    with factory() as db: assert db.get(ReleaseExecution, intent['id']).state == 'FAILED'



def test_governed_release_requires_bound_approval_and_context_assertion(client, factory, bound_version):
    from .test_bindings import certified_context
    from .test_promotion_policy import request, review, assess, decide
    from services.studio_api.seed_promotion import policy_document
    ids = certified_context(client, factory, bound_version)
    body = {'certificate_id': ids['certificate'], 'revision_id': ids['revision'], 'run_ids': [ids['context_run']]}
    assert post(client, f"/versions/{bound_version['id']}/context-assertions", body).status_code == 201
    assertion_id = client.get(f"/versions/{bound_version['id']}/context-assertions").json()[0]['id']
    with factory.begin() as db:
        doc = policy_document('STAGING', ids['dataset'], ids['suite'], ids['evaluator'])
        doc.update(context='BOUND_V1', context_revision_id=ids['revision'])
        policy = promotion.publish_policy(db, Principal('reviewer'), 'release-bound-staging', doc)
        promotion.activate_policy(db, Principal('reviewer'), policy.id)
    req = request(client, bound_version, 'STAGING'); review(client, req)
    assert assess(client, req)['status'] == 'PASS'
    assert decide(client, req).status_code == 200
    path = f"/versions/{bound_version['id']}/releases"
    release_body = {'environment': 'STAGING', 'revision_id': ids['revision'], 'approval_id': req['id']}
    assert post(client, path, release_body).status_code == 409
    release_body['assertion_id'] = assertion_id
    response = post(client, path, release_body, key='governed')
    assert response.status_code == 201, response.text
    ReleaseWorker(factory).drain()
    assert client.get(f"/releases/{response.json()['id']}").json()['observed_state'] == 'READY'
    with factory.begin() as db: promotion.revoke_policy(db, Principal('reviewer'), policy.id)
    assert post(client, path, release_body, key='governed').status_code == 409


def test_release_worker_rechecks_original_review_authority(client, factory, intent):
    from services.studio_api.models import PromotionReview
    with factory.begin() as db:
        review = db.scalar(select(PromotionReview).where(PromotionReview.request_id == intent['body']['approval_id']))
        review.outcome = 'REJECTED'
    # A changed source approval can never become an accepted deployment observation.
    with factory.begin() as db:
        assert release.claim(db).get('terminal')
    assert client.get(f"/releases/{intent['id']}").json()['observed_state'] == 'FAILED'



def test_rollout_full_pause_and_rollback_reuse_descriptor(client, factory, intent):
    ReleaseWorker(factory).drain()
    path = f"/agents/{intent['agent_id']}/environments/DEV/rollout"
    def change(action, generation):
        return post(client, path, {'action': action, 'expected_generation': generation, 'release_id': intent['id']})
    assert change('FULL', 0).status_code == 409
    assert change('INTERNAL', 0).status_code == 200
    assert change('FULL', 1).status_code == 200
    direct = f"/versions/{intent['version_id']}/registry/DEV"
    entry = post(client, direct).json()[0]
    assert entry['verification'] == 'VERIFIED'
    assert change('PAUSE', 2).status_code == 200
    assert post(client, direct).status_code == 409
    assert client.get('/registry/capabilities?environment=DEV').json() == []
    assert change('ROLLBACK', 3).status_code == 200
    assert post(client, direct).json()[0]['id'] == entry['id']
    assert change('INTERNAL', 3).status_code == 409


def test_rollout_failed_smoke_cannot_expose_or_rollback(client, factory, intent):
    class Fail:
        def execute(self, claim): return {**claim, 'outcome': 'FAIL'}
    ReleaseWorker(factory, Fail()).drain()
    path = f"/agents/{intent['agent_id']}/environments/DEV/rollout"
    for action in ['INTERNAL','CANARY','FULL','ROLLBACK']:
        assert post(client, path, {'action': action, 'expected_generation': 0, 'release_id': intent['id']}).status_code == 409
    assert client.get('/registry/capabilities?environment=DEV').json() == []



def test_multi_capability_canary_full_and_superseded_rollback_are_atomic(client, factory):
    from .test_manifest_registry import create_manifest_version, manifest, promote
    from .release_fixtures import activate, prepare_release
    from services.studio_api.release_models import RegistryActivation
    agent = client.post('/agents', json={'name':'Atomic release provider'}).json()
    first = create_manifest_version(client, agent['id']).json()
    promote(client,first,['DEV_READY'])
    first_release = activate(factory,first['id'],'DEV')
    old_entries = client.get('/registry/capabilities?environment=DEV').json()
    assert len(old_entries) == 2
    doc = manifest(); doc['system_prompt'] += ' New behavior.'
    second = create_manifest_version(client,agent['id'],doc).json()
    promote(client,second,['DEV_READY'])
    second_release = prepare_release(factory,second['id'],'DEV')
    ReleaseWorker(factory).drain()
    path=f"/agents/{agent['id']}/environments/DEV/rollout"
    def change(action,generation,id): return post(client,path,{'action':action,'expected_generation':generation,'release_id':id})
    assert change('INTERNAL',2,second_release).status_code == 200
    assert change('CANARY',3,second_release).status_code == 200
    assert {r['version_id'] for r in client.get('/registry/capabilities?environment=DEV').json()} == {first['id']}
    route=f"/agents/{agent['id']}/environments/DEV/simulated-route"
    assert client.get(route+'?bucket=0').json()['release_id']==second_release
    assert client.get(route+'?bucket=99').json()['release_id']==first_release
    assert change('FULL',4,second_release).status_code == 200
    assert {r['version_id'] for r in client.get('/registry/capabilities?environment=DEV').json()} == {second['id']}
    assert change('ROLLBACK',5,first_release).status_code == 200
    restored=client.get('/registry/capabilities?environment=DEV').json()
    assert {r['entry_id'] for r in restored}=={r['entry_id'] for r in old_entries}
    with factory() as db:
        entries=list(db.scalars(select(CapabilityRegistryEntry)))
        assert len(entries)==4 and sum(e.status=='ACTIVE' for e in entries)==2
        assert len(list(db.scalars(select(RegistryActivation))))==10


@pytest.mark.parametrize('mutation',['binding','expiry','deprecation'])
def test_active_route_and_exact_retry_recheck_invalidation(client,factory,intent,monkeypatch,mutation):
    from services.studio_api import rollout_domain as rollout
    ReleaseWorker(factory).drain()
    with factory.begin() as db:
        rollout.command(db,Principal('reviewer'),intent['agent_id'],'DEV','INTERNAL',0,intent['id'])
        rollout.command(db,Principal('reviewer'),intent['agent_id'],'DEV','FULL',1,intent['id'])
    if mutation=='binding':
        with factory.begin() as db: prepare_context(db,Principal('reviewer'),db.get(AgentVersion,intent['version_id']),env='DEV',operations=['create','update'])
    elif mutation=='expiry':
        future=promotion.utcnow()+timedelta(days=2); monkeypatch.setattr(promotion,'utcnow',lambda:future)
    else:
        with factory.begin() as db:
            promotion.lock_governance(db); db.get(AgentVersion,intent['version_id']).state='DEPRECATED'
    assert client.get('/registry/capabilities?environment=DEV').json()==[]
    assert post(client,f"/versions/{intent['version_id']}/registry/DEV").status_code==409
    path=f"/agents/{intent['agent_id']}/environments/DEV/rollout"
    assert post(client,path,{'action':'ROLLBACK','expected_generation':2,'release_id':intent['id']}).status_code==409
    assert post(client,path,{'action':'PAUSE','expected_generation':2}).status_code==200



def test_upgrade_marks_legacy_registry_unverified_without_inventing_evidence(client,factory,intent):
    from alembic import command
    from alembic.config import Config
    with factory.begin() as db:
        row=CapabilityRegistryEntry(environment='DEV',capability_key='legacy_fixture',provider_id=intent['agent_id'],provider_version=1,
            version_id=intent['version_id'],input_schema_ref='input:v1',output_schema_ref='output:v1',routing_metadata={})
        db.add(row); db.flush(); entry_id=row.id
    config=Config('alembic.ini')
    with factory.kw['bind'].begin() as connection:
        config.attributes['connection']=connection
        command.downgrade(config,'0052_release_foundation')
        command.upgrade(config,'head'); command.check(config)
    with factory() as db:
        row=db.get(CapabilityRegistryEntry,entry_id)
        assert row.verification=='LEGACY_UNVERIFIED' and row.release_id is None and row.status=='ACTIVE'
        assert not db.scalar(select(ReleaseSmokeEvidence.id))
    assert client.get('/registry/capabilities?environment=DEV').json()==[]
    assert client.get('/registry/capabilities?environment=DEV&active_only=false').json()[0]['entry_id']==entry_id
    assert post(client,f"/versions/{intent['version_id']}/registry/DEV").status_code==409



def governed_ready(client,factory,version):
    from .test_bindings import certified_context
    from .test_promotion_policy import request,review,assess,decide
    from services.studio_api.seed_promotion import policy_document
    ids=certified_context(client,factory,version)
    response=post(client,f"/versions/{version['id']}/context-assertions",{'certificate_id':ids['certificate'],'revision_id':ids['revision'],'run_ids':[ids['context_run']]})
    assert response.status_code==201
    with factory.begin() as db:
        doc=policy_document('STAGING',ids['dataset'],ids['suite'],ids['evaluator']);doc.update(context='BOUND_V1',context_revision_id=ids['revision'])
        policy=promotion.publish_policy(db,Principal('reviewer'),'race-release-staging',doc);promotion.activate_policy(db,Principal('reviewer'),policy.id);ids['policy']=policy.id
    req=request(client,version,'STAGING');review(client,req);assert assess(client,req)['status']=='PASS';assert decide(client,req).status_code==200
    result=post(client,f"/versions/{version['id']}/releases",{'environment':'STAGING','revision_id':ids['revision'],'approval_id':req['id'],'assertion_id':response.json()['id']})
    assert result.status_code==201,result.text
    ReleaseWorker(factory).drain()
    return {**ids,'release':result.json()['id']}


@pytest.mark.parametrize('mutation',['policy','certificate','evidence','binding'])
def test_governed_activation_waiting_behind_revocation_cannot_expose(factory,client,bound_version,mutation):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from services.studio_api import rollout_domain as rollout
    from services.studio_api.promotion_models import CertificationRecord
    from services.studio_api.errors import DomainError
    if factory.kw['bind'].dialect.name!='postgresql':pytest.skip('Requires PostgreSQL')
    ids=governed_ready(client,factory,bound_version)
    with factory.begin() as db:rollout.command(db,Principal('reviewer'),bound_version['agent_id'],'STAGING','INTERNAL',0,ids['release'])
    changed,attempted=Event(),Event()
    def invalidate():
        with factory.begin() as db:
            if mutation=='evidence': promotion._lock_runs(db,[ids['context_run']])
            else: promotion.lock_governance(db)
            if mutation=='policy':promotion.revoke_policy(db,Principal('reviewer'),ids['policy'])
            elif mutation=='certificate':promotion.revoke_certificate(db,Principal('reviewer'),ids['certificate'],'Critical fixture revocation')
            elif mutation=='evidence':db.get(EvaluationRun,ids['context_run']).evidence_revision+=1
            else:prepare_context(db,Principal('reviewer'),db.get(AgentVersion,bound_version['id']),env='STAGING',operations=['create','update'])
            changed.set();assert attempted.wait(timeout=10)
    def activate():
        assert changed.wait(timeout=10);attempted.set()
        try:
            with factory.begin() as db:rollout.command(db,Principal('reviewer'),bound_version['agent_id'],'STAGING','FULL',1,ids['release'])
            return 'active'
        except DomainError:return 'blocked'
    with ThreadPoolExecutor(max_workers=2) as pool:
        a,b=pool.submit(invalidate),pool.submit(activate);a.result(timeout=30);assert b.result(timeout=30)=='blocked'
    assert client.get('/registry/capabilities?environment=STAGING').json()==[]


def test_concurrent_full_and_rollback_have_one_generation_winner(factory,client,intent):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from services.studio_api import rollout_domain as rollout
    from services.studio_api.errors import DomainError
    if factory.kw['bind'].dialect.name!='postgresql':pytest.skip('Requires PostgreSQL')
    ReleaseWorker(factory).drain()
    with factory.begin() as db:
        rollout.command(db,Principal('reviewer'),intent['agent_id'],'DEV','INTERNAL',0,intent['id'])
        rollout.command(db,Principal('reviewer'),intent['agent_id'],'DEV','FULL',1,intent['id'])
        rollout.command(db,Principal('reviewer'),intent['agent_id'],'DEV','INTERNAL',2,intent['id'])
    barrier=Barrier(2)
    def change(action):
        barrier.wait(timeout=10)
        try:
            with factory.begin() as db:rollout.command(db,Principal('reviewer'),intent['agent_id'],'DEV',action,3,intent['id'])
            return 'changed'
        except DomainError as exc:return exc.message
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(change,['FULL','ROLLBACK']))
    assert sorted(results)==['ROLLOUT_GENERATION_CONFLICT','changed']
    assert len(client.get('/registry/capabilities?environment=DEV').json())==1



def test_repeatable_full_release_demo_is_simulated_and_finishes_paused(client,factory):
    from services.studio_api.seed_release import seed
    result=seed(factory)
    assert result['assurance']=='LOCAL_SIMULATED' and result['current_simulated_route'] is None
    assert [r['action'] for r in result['rollouts']]==['INTERNAL','FULL','INTERNAL','CANARY','FULL','ROLLBACK','PAUSE']
    assert sorted(r['observed'] for r in result['releases'])==['FAILED','READY','READY']
    again=seed(factory)
    assert again==result


def test_release_metrics_and_rejected_rollback_preserve_no_route(client,factory,intent):
    ReleaseWorker(factory).drain()
    path=f"/agents/{intent['agent_id']}/environments/DEV/rollout"
    response=post(client,path,{'action':'ROLLBACK','expected_generation':0,'release_id':intent['id']})
    assert response.status_code==409
    metrics=client.get(f"/agents/{intent['agent_id']}/release-metrics").json()
    assert metrics['rollback_blocked']==1 and metrics['rollback_completed']==0
    assert 'ref:' not in str(metrics) and 'fingerprint' not in str(metrics)
    assert client.get('/registry/capabilities?environment=DEV').json()==[]



def test_partial_full_activation_failure_rolls_back_every_capability(client,factory,monkeypatch):
    from .test_manifest_registry import create_manifest_version,manifest,promote
    from services.studio_api.seed_release_helpers import activate,prepare_release
    from services.studio_api import registry
    agent=client.post('/agents',json={'name':'Atomic rollback on crash'}).json()
    first=create_manifest_version(client,agent['id']).json();promote(client,first,['DEV_READY'])
    activate(factory,first['id'],'DEV')
    old=client.get('/registry/capabilities?environment=DEV').json()
    document=manifest();document['system_prompt']+=' Changed.'
    second=create_manifest_version(client,agent['id'],document).json();promote(client,second,['DEV_READY'])
    id=prepare_release(factory,second['id'],'DEV');ReleaseWorker(factory).drain()
    path=f"/agents/{agent['id']}/environments/DEV/rollout"
    assert post(client,path,{'action':'INTERNAL','expected_generation':2,'release_id':id}).status_code==200
    original=registry._audit
    def crash(db,actor,action,entry,agent_id,**details):
        if action=='registry.published' and entry.version_id==second['id']:raise RuntimeError('Injected mid-bundle crash')
        return original(db,actor,action,entry,agent_id,**details)
    with monkeypatch.context() as scope:
        scope.setattr(registry,'_audit',crash)
        with pytest.raises(RuntimeError,match='mid-bundle'):
            post(client,path,{'action':'FULL','expected_generation':3,'release_id':id})
    restored=client.get('/registry/capabilities?environment=DEV').json()
    assert {e['entry_id'] for e in restored}=={e['entry_id'] for e in old}
    assert client.get(path).json()['generation']==3


def test_deprecation_decision_serializes_before_waiting_activation(factory,client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from .test_manifest_registry import create_manifest_version,promote
    from services.studio_api.seed_release_helpers import prepare_release
    from services.studio_api import rollout_domain as rollout
    from services.studio_api.errors import DomainError
    if factory.kw['bind'].dialect.name!='postgresql':pytest.skip('Requires PostgreSQL')
    agent=client.post('/agents',json={'name':'Deprecation race provider'}).json()
    version=create_manifest_version(client,agent['id']).json()
    promote(client,version,['DEV_READY','UAT_READY','CERTIFIED','STAGING','PRODUCTION'])
    id=prepare_release(factory,version['id'],'DEV');ReleaseWorker(factory).drain()
    with factory.begin() as db:
        rollout.command(db,Principal('reviewer'),agent['id'],'DEV','INTERNAL',0,id)
        request=domain.request_promotion(db,version['id'],'DEPRECATED',Principal('builder'));request_id=request.id
    changed,attempted=Event(),Event()
    def deprecate():
        with factory.begin() as db:
            domain.decide(db,request_id,'APPROVED','Retire exact version',Principal('reviewer'))
            changed.set();assert attempted.wait(timeout=10)
    def activate():
        assert changed.wait(timeout=10);attempted.set()
        try:
            with factory.begin() as db:rollout.command(db,Principal('reviewer'),agent['id'],'DEV','FULL',1,id)
            return 'active'
        except DomainError:return 'blocked'
    with ThreadPoolExecutor(max_workers=2) as pool:
        a,b=pool.submit(deprecate),pool.submit(activate);a.result(timeout=30);assert b.result(timeout=30)=='blocked'
    assert client.get('/registry/capabilities?environment=DEV').json()==[]


def test_distinct_environment_versions_survive_lifecycle_progress(client,factory):
    from .test_manifest_registry import create_manifest_version,manifest,promote
    from services.studio_api.seed_release_helpers import activate
    agent=client.post('/agents',json={'name':'Independent environment releases'}).json()
    first=create_manifest_version(client,agent['id']).json()
    promote(client,first,['DEV_READY','UAT_READY','CERTIFIED'])
    activate(factory,first['id'],'UAT')
    document=manifest();document['system_prompt']+=' Development candidate.'
    second=create_manifest_version(client,agent['id'],document).json()
    promote(client,second,['DEV_READY']);activate(factory,second['id'],'DEV')
    promote(client,first,['STAGING','PRODUCTION'])
    assert {r['version_id'] for r in client.get('/registry/capabilities?environment=UAT').json()}=={first['id']}
    assert {r['version_id'] for r in client.get('/registry/capabilities?environment=DEV').json()}=={second['id']}


def test_promotion_decision_serializes_with_waiting_activation(factory,client,intent):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from services.studio_api.seed_release_helpers import bound_policy
    from .test_promotion_policy import request,review,assess
    from services.studio_api import rollout_domain as rollout
    if factory.kw['bind'].dialect.name!='postgresql':pytest.skip('Requires PostgreSQL')
    version={'id':intent['version_id'],'agent_id':intent['agent_id']}
    bound_policy(factory,version['id'],'UAT_READY')
    req=request(client,version,'UAT_READY');review(client,req);assert assess(client,req)['status']=='PASS'
    ReleaseWorker(factory).drain()
    with factory.begin() as db:rollout.command(db,Principal('reviewer'),intent['agent_id'],'DEV','INTERNAL',0,intent['id'])
    changed,attempted=Event(),Event()
    def promote():
        with factory.begin() as db:
            domain.decide(db,req['id'],'APPROVED','Advance without changing DEV release',Principal('reviewer'))
            changed.set();assert attempted.wait(timeout=10)
    def activate():
        assert changed.wait(timeout=10);attempted.set()
        with factory.begin() as db:rollout.command(db,Principal('reviewer'),intent['agent_id'],'DEV','FULL',1,intent['id'])
    with ThreadPoolExecutor(max_workers=2) as pool:
        a,b=pool.submit(promote),pool.submit(activate);a.result(timeout=30);b.result(timeout=30)
    assert {r['version_id'] for r in client.get('/registry/capabilities?environment=DEV').json()}=={intent['version_id']}


def test_governed_release_rechecks_current_owner_independence(client,factory,bound_version):
    from services.studio_api.models import Agent
    from services.studio_api import rollout_domain as rollout
    from services.studio_api.release_models import EnvironmentRelease
    ids=governed_ready(client,factory,bound_version)
    with factory.begin() as db:
        rollout.command(db,Principal('reviewer'),bound_version['agent_id'],'STAGING','INTERNAL',0,ids['release'])
        promotion.lock_governance(db);db.get(Agent,bound_version['agent_id']).owner='reviewer'
    response=post(client,f"/agents/{bound_version['agent_id']}/environments/STAGING/rollout",
        {'action':'FULL','expected_generation':1,'release_id':ids['release']})
    assert response.status_code==403
    with factory() as db:
        row=db.get(EnvironmentRelease,ids['release'])
        body={'environment':'STAGING','revision_id':row.revision_id,'approval_id':row.approval_id,'assertion_id':row.assertion_id}
    assert post(client,f"/versions/{bound_version['id']}/releases",body).status_code==403
    assert client.get('/registry/capabilities?environment=STAGING').json()==[]
