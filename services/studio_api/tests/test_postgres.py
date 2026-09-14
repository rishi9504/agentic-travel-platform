from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import func, select

from services.studio_api import domain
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
