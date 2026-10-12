from copy import deepcopy
from datetime import timedelta
from sqlalchemy import select
import pytest
from services.studio_api import domain, release_domain as release, promotion_domain as promotion
from services.studio_api.authorization import Principal
from services.studio_api.models import AgentVersion, CapabilityRegistryEntry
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
