from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from services.studio_api import domain
from services.studio_api import registry
from services.studio_api.models import Agent, PromotionRequest, RoleAssignment, PromotionDecision, AuthorizationBootstrap


def test_concurrent_submission_has_one_winner(factory):
    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("Requires TEST_DATABASE_URL pointing to PostgreSQL")
    owner = domain.Principal("builder")
    with factory.begin() as db:
        agent = Agent(name="Planner", owner=owner.name)
        db.add(agent)
        db.flush()
        db.add(RoleAssignment(subject=owner.name, role="AGENT_OWNER", scope_type="agent", scope_id=agent.id, agent_id=agent.id))
        version = domain.create_version(db, agent.id, {}, owner)
        id = version.id
    barrier = Barrier(2)

    def submit():
        barrier.wait(timeout=10)
        try:
            with factory.begin() as db:
                domain.request_promotion(db, id, "DEV_READY", owner)
            return "created"
        except domain.DomainError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: submit(), range(2)))
    assert sorted(results) == ["conflict", "created"]
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(PromotionRequest)) == 1


def test_concurrent_final_decisions_have_one_winner(factory, client, version):
    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("Requires TEST_DATABASE_URL pointing to PostgreSQL")
    from .test_api import submit
    request = submit(client, version).json()
    barrier = Barrier(2)

    def decide(outcome):
        barrier.wait(timeout=10)
        try:
            with factory.begin() as db:
                domain.decide(db, request["id"], outcome, "Concurrent decision", domain.Principal("reviewer"))
            return "decided"
        except domain.DomainError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(decide, ["APPROVED", "REJECTED"]))
    assert sorted(results) == ["conflict", "decided"]
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(PromotionDecision)) == 1


def test_concurrent_bootstrap_has_one_winner(factory):
    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("Requires TEST_DATABASE_URL pointing to PostgreSQL")
    from sqlalchemy.exc import IntegrityError
    from services.studio_api.seed import seed_admin
    barrier = Barrier(2)

    def seed(subject):
        barrier.wait(timeout=10)
        try:
            with factory.begin() as db:
                seed_admin(db, subject)
            return "seeded"
        except (domain.DomainError, IntegrityError):
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(seed, ["first", "second"]))
    assert sorted(results) == ["conflict", "seeded"]
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(AuthorizationBootstrap)) == 1
        assert db.scalar(select(func.count()).select_from(RoleAssignment)) == 1


def test_concurrent_registry_publication_keeps_one_active(factory, client, version):
    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("Requires TEST_DATABASE_URL pointing to PostgreSQL")
    from .test_api import decide, submit
    from .test_manifest_registry import create_manifest_version, manifest
    capabilities = [{"key": "concurrent_capability", "description": "Concurrency test"}]
    first = create_manifest_version(client, version["agent_id"], manifest(capabilities)).json()
    second_agent = client.post("/agents", json={"name": "Competing provider"})
    assert second_agent.status_code == 201
    second = create_manifest_version(client, second_agent.json()["id"], manifest(capabilities)).json()
    versions = [first, second]
    for item in versions:
        assert decide(client, submit(client, item).json()).status_code == 200
    barrier = Barrier(2)

    from .release_fixtures import prepare_release
    from services.studio_api.release_worker import ReleaseWorker
    from services.studio_api import rollout_domain
    from services.studio_api.release_models import EnvironmentRelease
    release_ids = {item["id"]: prepare_release(factory, item["id"], "DEV") for item in versions}
    ReleaseWorker(factory).drain()

    def publish(item):
        barrier.wait(timeout=10)
        with factory.begin() as db:
            row = db.get(EnvironmentRelease, release_ids[item["id"]])
            rollout_domain.command(db, domain.Principal("reviewer"), row.agent_id, "DEV", "INTERNAL", 0, row.id)
            rollout_domain.command(db, domain.Principal("reviewer"), row.agent_id, "DEV", "FULL", 1, row.id)
            return registry.publish(db, item["id"], "DEV", domain.Principal("reviewer"))[0].id

    with ThreadPoolExecutor(max_workers=2) as pool:
        entry_ids = list(pool.map(publish, versions))
    assert len(set(entry_ids)) == 2
    with factory() as db:
        entries = db.scalars(select(registry.CapabilityRegistryEntry).where(
            registry.CapabilityRegistryEntry.environment == "DEV",
            registry.CapabilityRegistryEntry.capability_key == "concurrent_capability",
        )).all()
        assert len(entries) == 2
        assert sum(entry.status == "ACTIVE" for entry in entries) == 1
        assert sum(entry.status == "SUPERSEDED" for entry in entries) == 1


def test_evaluation_skip_locked_claims_and_single_finalize(factory, client, version):
    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("Requires TEST_DATABASE_URL pointing to PostgreSQL")
    from services.studio_api.evaluation_adapters import ExecutionResult, evaluator_adapter
    from services.studio_api.evaluation_worker import DatabaseJobDispatcher, EvaluationWorker
    from .test_evaluation import assets, freeze, submit_run
    _, dataset, _, suite = assets(client)
    freeze(client, version)
    run = submit_run(client, version["id"], dataset, suite).json()
    barrier = Barrier(2)
    def claim(worker_id):
        barrier.wait(timeout=10)
        return DatabaseJobDispatcher(factory).claim(worker_id)
    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = list(pool.map(claim, ["worker-a", "worker-b"]))
    assert all(claims) and claims[0].case_execution_id != claims[1].case_execution_id
    work = claims[0]; execution = ExecutionResult(output=work.case_input["fixture_output"])
    outcomes = [(item, evaluator_adapter(item["adapter_key"]).evaluate(execution, work.reference, item["configuration"])) for item in work.evaluators]
    finish_barrier = Barrier(2); worker = EvaluationWorker(factory)
    def finalize(_):
        finish_barrier.wait(timeout=10)
        return worker._finalize_success(work, execution, outcomes)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(finalize, range(2)))
    assert sorted(results) == [False, True]


def test_evaluation_concurrent_last_cases_finalize_once(factory, client, version):
    if factory.kw["bind"].dialect.name != "postgresql": pytest.skip("Requires PostgreSQL")
    from services.studio_api.evaluation_adapters import ExecutionResult, evaluator_adapter
    from services.studio_api.evaluation_worker import DatabaseJobDispatcher, EvaluationWorker
    from services.studio_api.models import EvaluationRun, RunMetric
    from .test_evaluation import assets, freeze, submit_run
    _, dataset, _, suite = assets(client, suffix="-two-last"); freeze(client, version)
    run = submit_run(client, version["id"], dataset, suite, key="two-last").json()
    dispatcher = DatabaseJobDispatcher(factory)
    works = [dispatcher.claim("a"), dispatcher.claim("b")]
    assert all(works)
    barrier = Barrier(2)
    def finish(work):
        execution = ExecutionResult(output=work.case_input["fixture_output"])
        outcomes = [(item, evaluator_adapter(item["adapter_key"]).evaluate(execution, work.reference, item["configuration"])) for item in work.evaluators]
        barrier.wait(timeout=10)
        return EvaluationWorker(factory)._finalize_success(work, execution, outcomes)
    with ThreadPoolExecutor(max_workers=2) as pool: assert all(pool.map(finish, works))
    with factory() as db:
        assert db.get(EvaluationRun, run["id"]).state == "COMPLETED"
        keys = db.scalars(select(RunMetric.metric_key).where(RunMetric.run_id == run["id"])).all()
        assert len(keys) == len(set(keys)) and keys


def test_evaluation_fairness_and_concurrent_cancellation_reconciliation(factory, client, version):
    if factory.kw["bind"].dialect.name != "postgresql": pytest.skip("Requires PostgreSQL")
    from services.studio_api.evaluation_worker import DatabaseJobDispatcher, EvaluationReconciler
    from services.studio_api.models import CaseExecution, EvaluationRun
    from .test_evaluation import assets, freeze, submit_run
    _, dataset, _, suite = assets(client, suffix="-fair"); freeze(client, version)
    policy = {**__import__('services.studio_api.evaluation_domain', fromlist=['DEFAULT_POLICY']).DEFAULT_POLICY, "max_concurrency": 1}
    first = submit_run(client, version["id"], dataset, suite, key="fair-a", policy=policy).json()
    second = submit_run(client, version["id"], dataset, suite, key="fair-b", policy=policy).json()
    dispatcher = DatabaseJobDispatcher(factory); abandoned = dispatcher.claim("dead", 1); other = dispatcher.claim("fair", 1)
    assert abandoned.run_id == first["id"] and other.run_id == second["id"]
    response = client.post(f"/evaluation-runs/{first['id']}/cancel", headers={"Authorization": "Bearer admin"})
    assert response.status_code == 200
    with factory.begin() as db:
        case = db.get(CaseExecution, abandoned.case_execution_id); case.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    barrier = Barrier(2)
    def reconcile(_): barrier.wait(timeout=10); return EvaluationReconciler(factory).reconcile_one()
    with ThreadPoolExecutor(max_workers=2) as pool: list(pool.map(reconcile, range(2)))
    with factory() as db: assert db.get(EvaluationRun, first["id"]).state == "CANCELLED"


def test_concurrent_identical_evaluation_submission_returns_one_run(factory, client, version):
    if factory.kw["bind"].dialect.name != "postgresql": pytest.skip("Requires PostgreSQL")
    from services.studio_api import evaluation_domain
    from services.studio_api.authorization import Principal
    from services.studio_api.models import EvaluationRun
    from .test_evaluation import assets, freeze
    _, dataset, _, suite = assets(client, suffix="-idem"); freeze(client, version)
    barrier = Barrier(2)
    def create(_):
        barrier.wait(timeout=10)
        with factory.begin() as db:
            return evaluation_domain.submit_run(db, Principal("builder"), version["id"], dataset["id"], suite["id"], "concurrent-key").id
    with ThreadPoolExecutor(max_workers=2) as pool: ids = list(pool.map(create, range(2)))
    assert ids[0] == ids[1]
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(EvaluationRun).where(EvaluationRun.id == ids[0])) == 1
