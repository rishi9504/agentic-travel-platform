import pytest
from sqlalchemy import func, select

from services.studio_api import domain
from services.studio_api.models import Agent, AgentVersion, AuditEvent, PromotionRequest, RoleAssignment


def test_rules_without_http_and_atomic_rollback(factory):
    actor = domain.Principal("owner")
    with factory.begin() as db:
        agent = Agent(name="Planner", owner=actor.name)
        db.add(agent)
        db.flush()
        db.add(RoleAssignment(subject=actor.name, role="AGENT_OWNER", scope_type="agent", scope_id=agent.id, agent_id=agent.id))
        version = domain.create_version(db, agent.id, {"prompt": "original"}, actor)
        id = version.id
    with pytest.raises(RuntimeError):
        with factory.begin() as db:
            domain.request_promotion(db, id, "DEV_READY", actor)
            raise RuntimeError("Simulate transaction failure")
    with factory.begin() as db:
        assert not db.get(AgentVersion, id).frozen
        assert db.scalar(select(func.count()).select_from(PromotionRequest)) == 0
        assert db.scalar(select(func.count()).select_from(AuditEvent)) == 1
        domain.request_promotion(db, id, "DEV_READY", actor)
    with factory.begin() as db:
        with pytest.raises(domain.DomainError, match="immutable"):
            domain.edit_version(db, id, actor, {})
