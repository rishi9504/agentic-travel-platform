from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import func, select

from services.studio_api import domain
from services.studio_api.models import Agent, PromotionRequest


def test_concurrent_submission_has_one_winner(factory):
    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("Requires TEST_DATABASE_URL pointing to PostgreSQL")
    owner = domain.Principal("builder", "owner")
    with factory.begin() as db:
        agent = Agent(name="Planner", owner=owner.name)
        db.add(agent)
        db.flush()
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
