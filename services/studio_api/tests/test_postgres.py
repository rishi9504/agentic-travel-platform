from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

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

    def publish(item):
        barrier.wait(timeout=10)
        with factory.begin() as db:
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
