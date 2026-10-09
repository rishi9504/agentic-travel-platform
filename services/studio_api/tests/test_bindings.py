from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from threading import Barrier, Event
from uuid import uuid4
import pytest
from sqlalchemy import delete, select
from services.studio_api import binding_domain as binding, domain, promotion_domain as promotion, evaluation_domain as ev
from services.studio_api.authorization import Principal
from services.studio_api.binding_models import BindingAttestation, EnvironmentSelection, EnvironmentSelectionRevision, CertificationContextAssertion
from services.studio_api.models import AgentVersion, EvaluationRun, RoleAssignment
from services.studio_api.errors import DomainError
from services.studio_api.evaluation_adapters import FakeAgentVersionInvoker, EvaluationTargetRef, AdapterFailure
from services.studio_api.evaluation_worker import EvaluationWorker
from services.studio_api.promotion_models import CertificationRecord, PolicyActivation
from services.studio_api.seed_bindings import manifest, binding_document, prepare_context, seed
from services.studio_api.seed_promotion import prepare_evidence, policy_document
from .test_promotion_policy import post, bootstrap, advance, request, review, assess, decide


@pytest.fixture
def bound_version(client):
    agent = client.post("/agents", json={"name": "Binding candidate"}).json()
    response = post(client, f"/agents/{agent['id']}/versions", {"manifest_schema_version": 1, "manifest": manifest()}, "owner")
    assert response.status_code == 201, response.text
    version = response.json()
    bootstrap(client, version)
    assert post(client, f"/versions/{version['id']}/governed-risk", {"risk": "HIGH"}).status_code == 200
    return version


@pytest.fixture
def context(factory, bound_version):
    with factory.begin() as db:
        return prepare_context(db, Principal("reviewer"), db.get(AgentVersion, bound_version["id"]))


def validate(client, version, revision):
    response = post(client, f"/versions/{version['id']}/binding-validations", {"revision_id": revision})
    assert response.status_code == 201, response.text
    return response.json()


def drain(factory):
    worker = EvaluationWorker(factory)
    try: worker.drain("binding-test")
    finally: worker.call_pool.shutdown(wait=True)


def test_safe_views_immutability_idempotency_and_scope(client, factory, bound_version, context):
    path = f"/agents/{bound_version['agent_id']}/bindings?environment=UAT"
    safe = client.get(path)
    assert safe.status_code == 200
    assert "ref:" not in safe.text and "secret" not in safe.text and "endpoint" not in safe.text
    assert client.get(f"/bindings/{context['binding']}/detail").status_code == 403
    assert client.patch(f"/bindings/{context['binding']}", json={"allowed_operations": ["delete"]}).status_code in {404, 405}
    other = client.post("/agents", json={"name": "Other scope"}).json()
    response = post(client, f"/agents/{other['id']}/binding-sets", {"environment": "UAT", "name": "cross-scope", "binding_ids": [context['binding']]})
    assert response.status_code == 404
    response = post(client, f"/agents/{bound_version['agent_id']}/binding-sets", {"environment": "PROD", "name": "cross-env", "binding_ids": [context['binding']]})
    assert response.status_code == 422 or response.status_code == 409
    body = {"environment": "UAT", "document": binding_document(bound_version['agent_id'])}
    a = post(client, f"/agents/{bound_version['agent_id']}/bindings", body, key="same")
    b = post(client, f"/agents/{bound_version['agent_id']}/bindings", body, key="same")
    assert a.status_code == 201 and a.json()['id'] == b.json()['id']
    body['document']['allowed_operations'] = ['update']
    assert post(client, f"/agents/{bound_version['agent_id']}/bindings", body, key="same").status_code == 409
    assert post(client, f"/agents/{bound_version['agent_id']}/bindings", body, token="owner").status_code == 403
    assert "ref:" not in client.get("/audit-events").text
    assert validate(client, bound_version, context['revision'])['outcome'] == 'PASS'


@pytest.mark.parametrize("mutation", ["endpoint", "readonly", "tenant", "wildcard", "unbounded"])
def test_reject_unsafe_registration(client, bound_version, mutation):
    doc = binding_document(bound_version['agent_id'], data=mutation == 'tenant')
    if mutation == 'endpoint': doc['endpoint_reference'] = 'https://untrusted.example/secret'
    if mutation == 'readonly': doc['side_effect'] = 'READ_ONLY'
    if mutation == 'tenant': doc['data_access']['tenant_scope'] = 'other-tenant'
    if mutation == 'wildcard': doc['resource_scope'] = '*'
    if mutation == 'unbounded': doc['write_policy'] = None
    response = post(client, f"/agents/{bound_version['agent_id']}/bindings", {'environment': 'UAT', 'document': doc})
    assert response.status_code == 422, response.text


@pytest.mark.parametrize('case,blocker', [('expired', 'REQUIRED_ATTESTATION_MISSING_OR_EXPIRED'), ('runtime', 'DEPENDENCY_CONTRACT_UNSUPPORTED'),
    ('capability', 'CAPABILITY_DISABLED'), ('prod', 'PRODUCTION_WRITE_ASSURANCE_REQUIRED'), ('nonprod', 'NONPRODUCTION_WRITE_ISOLATION_REQUIRED'),
    ('risk', 'GOVERNED_CONTEXT_RISK_REQUIRED'), ('retired', 'BINDING_RETIRED'), ('issuer', 'REQUIRED_ATTESTATION_MISSING_OR_EXPIRED')])
def test_context_blockers(factory, client, bound_version, context, case, blocker):
    with factory.begin() as db:
        version = db.get(AgentVersion, bound_version['id'])
        revision = context['revision']
        if case == 'expired':
            result = binding.resolve(db, version, revision, instant=promotion.utcnow() + timedelta(days=2))
        else:
            if case == 'runtime': revision = prepare_context(db, Principal('reviewer'), version, incompatible=True)['revision']
            elif case == 'prod': revision = prepare_context(db, Principal('reviewer'), version, env='PROD')['revision']
            elif case == 'nonprod': revision = prepare_context(db, Principal('reviewer'), version, dependency_environment='PROD')['revision']
            elif case == 'capability':
                old = db.get(EnvironmentSelectionRevision, revision)
                revision = binding.select_environment(db, Principal('reviewer'), version.agent_id, 'UAT', {'expected_generation': 1,
                    'binding_set_id': old.binding_set_id, 'studio_release_id': old.studio_release_id, 'runtime_release_id': old.runtime_release_id, 'enabled_capabilities': []}).id
            elif case == 'risk':
                from services.studio_api.promotion_models import GovernedRisk
                db.execute(delete(GovernedRisk).where(GovernedRisk.version_id == version.id))
            elif case == 'retired':
                from services.studio_api.binding_models import EnvironmentBindingVersion
                db.get(EnvironmentBindingVersion, context['binding']).retired_at = promotion.utcnow()
            elif case == 'issuer': db.execute(delete(RoleAssignment).where(RoleAssignment.subject == 'reviewer'))
            result = binding.resolve(db, version, revision)
        assert not result['eligible'] and blocker in result['blockers']


def test_read_only_production_sharing_requires_data_authorization(factory, client):
    agent = client.post('/agents', json={'name': 'Data candidate'}).json()
    version = post(client, f"/agents/{agent['id']}/versions", {'manifest_schema_version': 1, 'manifest': manifest(data=True)}, 'owner').json()
    bootstrap(client, version)
    with factory.begin() as db:
        promotion.approve_risk(db, Principal('reviewer'), version['id'], 'HIGH')
        item = prepare_context(db, Principal('reviewer'), db.get(AgentVersion, version['id']), data=True, dependency_environment='PROD', assurance='EXACT')
        assert binding.resolve(db, db.get(AgentVersion, version['id']), item['revision'])['eligible']
        for id in item['attestations']:
            row = db.get(BindingAttestation, id)
            if row.kind == 'DATA_AUTHORIZATION': row.revoked_at = promotion.utcnow()
        assert 'REQUIRED_ATTESTATION_MISSING_OR_EXPIRED' in binding.resolve(db, db.get(AgentVersion, version['id']), item['revision'])['blockers']


def test_evaluation_pins_context_and_fake_enforces_operations(factory, client, bound_version, context):
    ids = prepare_evidence(factory, bound_version['id'])
    with factory.begin() as db:
        run = ev.submit_run(db, Principal('reviewer'), bound_version['id'], ids['dataset'], ids['suite'], 'pinned', context_revision_id=context['revision'])
        snapshot = deepcopy(run.binding_context)
        run_id = run.id
        prepare_context(db, Principal('reviewer'), db.get(AgentVersion, bound_version['id']), operations=['create', 'update'])
    drain(factory)
    with factory() as db:
        run = db.get(EvaluationRun, run_id)
        assert run.state == 'COMPLETED' and run.binding_context == snapshot
        assert db.get(EvaluationRun, ids['run']).binding_context is None
        assert not binding.resolve(db, db.get(AgentVersion, bound_version['id']), context['revision'])['eligible']
    target = EvaluationTargetRef('AGENT_VERSION', bound_version['id'], 'hash', 'fake.agent_version.v1', {}, snapshot)
    invoker = FakeAgentVersionInvoker()
    assert invoker.invoke(target, {'binding_calls': [{'dependency': 'ticket.create:v1', 'operation': 'create'}]}, {'correlation_id': 'local'}).trajectory[0]['simulated']
    for calls in ([{'dependency': 'ticket.create:v1', 'operation': 'delete'}], [{'dependency': 'ticket.create:v1', 'operation': 'create'}] * 3):
        with pytest.raises(AdapterFailure, match='scope|budget'): invoker.invoke(target, {'binding_calls': calls}, {'correlation_id': 'local'})


def certified_context(client, factory, bound_version, *, env='STAGING'):
    ids = prepare_evidence(factory, bound_version['id'])
    advance(client, bound_version, ['UAT_READY', 'CERTIFIED'])
    with factory.begin() as db:
        ctx = prepare_context(db, Principal('reviewer'), db.get(AgentVersion, bound_version['id']), env=env)
        run = ev.submit_run(db, Principal('reviewer'), bound_version['id'], ids['dataset'], ids['suite'], str(uuid4()), context_revision_id=ctx['revision'])
        ids['context_run'] = run.id
        cert = db.scalar(select(CertificationRecord).where(CertificationRecord.version_id == bound_version['id']))
        ids['certificate'] = cert.id
    drain(factory)
    return {**ids, **ctx}


def test_context_assertion_requires_new_evidence_and_rechecks_drift(client, factory, bound_version):
    ids = certified_context(client, factory, bound_version)
    path = f"/versions/{bound_version['id']}/context-assertions"
    body = {'certificate_id': ids['certificate'], 'revision_id': ids['revision'], 'run_ids': [ids['run']]}
    assert post(client, path, body).status_code == 409
    body['run_ids'] = [ids['context_run']]
    issued = post(client, path, body, key='assert')
    assert issued.status_code == 201, issued.text
    assert post(client, path, body, key='assert').json()['id'] == issued.json()['id']
    assert client.get(path).json()[0]['status'] == 'VALID'
    with factory.begin() as db:
        prepare_context(db, Principal('reviewer'), db.get(AgentVersion, bound_version['id']), env='STAGING', operations=['create', 'update'])
    assert client.get(path).json()[0]['status'] == 'INVALIDATED'
    assert post(client, f"/context-assertions/{issued.json()['id']}/revoke").status_code == 200
    assert client.get(path).json()[0]['status'] == 'REVOKED'


@pytest.mark.parametrize('mutation', ['selection', 'attestation', 'issuer', 'certificate', 'evidence', 'none'])
def test_bound_approval_rechecks_context_after_assessment(client, factory, bound_version, mutation):
    ids = certified_context(client, factory, bound_version)
    body = {'certificate_id': ids['certificate'], 'revision_id': ids['revision'], 'run_ids': [ids['context_run']]}
    assert post(client, f"/versions/{bound_version['id']}/context-assertions", body).status_code == 201
    with factory.begin() as db:
        document = policy_document('STAGING', ids['dataset'], ids['suite'], ids['evaluator'])
        document.update(context='BOUND_V1', context_revision_id=ids['revision'])
        policy = promotion.publish_policy(db, Principal('reviewer'), 'bound-staging', document)
        promotion.activate_policy(db, Principal('reviewer'), policy.id)
        assert db.get(PolicyActivation, 'STAGING:HIGH').policy_version_id == ids['STAGING']
    req = request(client, bound_version, 'STAGING'); review(client, req)
    assert assess(client, req)['status'] == 'PASS'
    with factory.begin() as db:
        if mutation == 'selection': prepare_context(db, Principal('reviewer'), db.get(AgentVersion, bound_version['id']), env='STAGING', operations=['create', 'update'])
        elif mutation == 'attestation': db.get(BindingAttestation, ids['attestations'][0]).revoked_at = promotion.utcnow()
        elif mutation == 'issuer': db.execute(delete(RoleAssignment).where(RoleAssignment.subject == 'reviewer'))
        elif mutation == 'certificate': db.get(CertificationRecord, ids['certificate']).revoked_at = promotion.utcnow()
        elif mutation == 'evidence': db.get(EvaluationRun, ids['context_run']).evidence_revision += 1
    result = decide(client, req)
    assert result.status_code == (200 if mutation == 'none' else 403 if mutation == 'issuer' else 409), result.text


def test_repeatable_binding_scenarios(client, factory):
    output = seed(factory)
    assert set(output) == {'sandbox-ticket', 'shared-retrieval', 'changed-operation-scope', 'expired-equivalence', 'incompatible-runtime'}
    assert output['sandbox-ticket']['outcome'] == output['shared-retrieval']['outcome'] == 'PASS'
    assert 'REQUIRED_ATTESTATION_MISSING_OR_EXPIRED' in output['expired-equivalence']['blockers']
    assert 'DEPENDENCY_CONTRACT_UNSUPPORTED' in output['incompatible-runtime']['blockers']
    again = seed(factory)
    assert {k: v['version_id'] for k, v in output.items()} == {k: v['version_id'] for k, v in again.items()}
    with factory() as db:
        changed = output['changed-operation-scope']
        assert 'CONTEXT_SELECTION_CHANGED' in binding.resolve(db, db.get(AgentVersion, changed['version_id']), changed['original_revision'])['blockers']


def test_concurrent_environment_selection_has_one_winner(factory, client, bound_version, context):
    if factory.kw['bind'].dialect.name != 'postgresql': pytest.skip('Requires PostgreSQL')
    with factory() as db:
        row = db.get(EnvironmentSelectionRevision, context['revision'])
        body = {'expected_generation': 1, 'binding_set_id': row.binding_set_id, 'studio_release_id': row.studio_release_id,
            'runtime_release_id': row.runtime_release_id, 'enabled_capabilities': ['binding_demo']}
    barrier = Barrier(2)
    def select_context():
        barrier.wait(timeout=10)
        try:
            with factory.begin() as db: binding.select_environment(db, Principal('reviewer'), bound_version['agent_id'], 'UAT', body)
            return 'selected'
        except DomainError as exc: return exc.message
    with ThreadPoolExecutor(max_workers=2) as pool: results = list(pool.map(lambda _: select_context(), range(2)))
    assert sorted(results) == ['SELECTION_GENERATION_CONFLICT', 'selected']


@pytest.mark.parametrize("mutation", ["selection", "attestation"])
def test_concurrent_context_change_blocks_waiting_approval(factory, client, bound_version, mutation):
    if factory.kw['bind'].dialect.name != 'postgresql': pytest.skip('Requires PostgreSQL')
    ids = certified_context(client, factory, bound_version)
    assert post(client, f"/versions/{bound_version['id']}/context-assertions", {'certificate_id': ids['certificate'], 'revision_id': ids['revision'], 'run_ids': [ids['context_run']]}).status_code == 201
    with factory.begin() as db:
        document = policy_document('STAGING', ids['dataset'], ids['suite'], ids['evaluator'])
        document.update(context='BOUND_V1', context_revision_id=ids['revision'])
        policy = promotion.publish_policy(db, Principal('reviewer'), 'race-policy', document)
        promotion.activate_policy(db, Principal('reviewer'), policy.id)
    req = request(client, bound_version, 'STAGING'); review(client, req)
    assert assess(client, req)['status'] == 'PASS'
    changed, attempted = Event(), Event()
    def change_context():
        with factory.begin() as db:
            promotion.lock_governance(db)
            if mutation == 'selection': prepare_context(db, Principal('reviewer'), db.get(AgentVersion, bound_version['id']), env='STAGING', operations=['create', 'update'])
            else: db.get(BindingAttestation, ids['attestations'][0]).revoked_at = promotion.utcnow()
            changed.set()
            assert attempted.wait(timeout=10)
    def approve():
        assert changed.wait(timeout=10)
        attempted.set()
        try:
            with factory.begin() as db: domain.decide(db, req['id'], 'APPROVED', 'Racing approval', Principal('reviewer'))
            return 'approved'
        except DomainError as exc: return exc.message
    with ThreadPoolExecutor(max_workers=2) as pool:
        mutation_future = pool.submit(change_context)
        approval_future = pool.submit(approve)
        mutation_future.result(timeout=20)
        assert approval_future.result(timeout=20) == 'ASSESSMENT_STALE'
    with factory() as db: assert db.get(AgentVersion, bound_version['id']).state == 'CERTIFIED'


def test_binding_openapi_contract_and_context_scope(client, factory, bound_version, context):
    paths = client.get('/openapi.json').json()['paths']
    for path in ('/versions/{id}/context-assertions', '/versions/{id}/binding-validations', '/agents/{id}/bindings', '/platform-releases'):
        assert path in paths
    other = client.post('/agents', json={'name': 'Context isolation'}).json()
    version = post(client, f"/agents/{other['id']}/versions", {'manifest_schema_version': 1, 'manifest': manifest()}, 'owner').json()
    assert post(client, f"/versions/{version['id']}/binding-validations", {'revision_id': context['revision']}).status_code == 404



def test_upgrade_preserves_populated_offline_evidence_and_certificate(client, factory, bound_version):
    from alembic import command
    from alembic.config import Config
    ids = prepare_evidence(factory, bound_version['id'])
    advance(client, bound_version, ['UAT_READY', 'CERTIFIED'])
    with factory() as db:
        run = db.get(EvaluationRun, ids['run'])
        snapshot_hash, fingerprint = run.snapshot_hash, run.request_fingerprint
        cert = db.scalar(select(CertificationRecord).where(CertificationRecord.version_id == bound_version['id']))
        cert_id, cert_fingerprint = cert.id, cert.fingerprint
    config = Config('alembic.ini')
    with factory.kw['bind'].begin() as connection:
        config.attributes['connection'] = connection
        command.downgrade(config, '005_history')
        command.upgrade(config, 'head')
        command.check(config)
    with factory() as db:
        run = db.get(EvaluationRun, ids['run'])
        assert (run.snapshot_hash, run.request_fingerprint) == (snapshot_hash, fingerprint)
        assert run.context_revision_id is None and run.binding_context is None
        assert db.get(CertificationRecord, cert_id).fingerprint == cert_fingerprint
    assert client.get(f"/versions/{bound_version['id']}/certificates").json()[0]['status'] == 'VALID'



def test_exact_production_write_requires_bounded_test_attestation(factory, client, bound_version):
    with factory.begin() as db:
        version = db.get(AgentVersion, bound_version['id'])
        ctx = prepare_context(db, Principal('reviewer'), version, env='PROD', assurance='EXACT')
        assert not binding.resolve(db, version, ctx['revision'])['eligible']
        binding.attest(db, Principal('reviewer'), ctx['binding'], 'PRODUCTION_TEST', 'ref:evidence/bounded-test', 'sha256:' + '7' * 64, promotion.utcnow() + timedelta(hours=1))
        result = binding.resolve(db, version, ctx['revision'])
        assert result['eligible']
        assert result['snapshot']['bindings'][0]['write_policy']['max_operations'] == 2


@pytest.mark.parametrize('operation,classification', [('book', 'BOOKING'), ('charge', 'PAYMENT')])
def test_booking_and_payment_require_matching_bounded_classification(operation, classification):
    from pydantic import ValidationError
    from services.studio_api.binding_schema import BindingDocument
    document = binding_document('agent', operations=[operation])
    with pytest.raises(ValidationError): BindingDocument.model_validate(document)
    document['side_effect'] = classification
    assert BindingDocument.model_validate(document).write_policy.downstream_idempotency_required
    document['write_policy'] = None
    with pytest.raises(ValidationError): BindingDocument.model_validate(document)



def test_safe_binding_observation_metrics(client, bound_version, context):
    validate(client, bound_version, context['revision'])
    path = f"/agents/{bound_version['agent_id']}/binding-metrics"
    result = client.get(path)
    assert result.status_code == 200 and result.json()['observations'] == 1 and result.json()['incomplete'] == 0
    assert 'ref:' not in result.text and 'fingerprint' not in result.text
    assert client.get(path, headers={'Authorization': 'Bearer user'}).status_code == 403
