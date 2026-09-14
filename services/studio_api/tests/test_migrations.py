from alembic import command
from alembic.config import Config
from sqlalchemy import inspect


def test_migration_round_trip_and_model_consistency(factory):
    config = Config("alembic.ini")
    with factory.kw["bind"].begin() as connection:
        config.attributes["connection"] = connection
        command.check(config)
        command.downgrade(config, "base")
        assert set(inspect(connection).get_table_names()) == {"alembic_version"}
        command.upgrade(config, "head")
        assert set(inspect(connection).get_table_names()) == {
            "alembic_version", "agents", "agent_versions", "promotion_requests",
            "promotion_decisions", "audit_events",
        }
        command.check(config)
