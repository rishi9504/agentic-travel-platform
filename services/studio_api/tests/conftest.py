import os
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from services.studio_api.main import create_app
from services.studio_api.models import RoleAssignment


@pytest.fixture
def factory(tmp_path, monkeypatch):
    # PostgreSQL runs use a disposable schema, never dropping existing tables.
    url = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    engine = create_engine(url)
    schema = "test_" + uuid4().hex
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        engine.dispose()
        engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    else:
        @event.listens_for(engine, "connect")
        def foreign_keys(connection, record):
            connection.execute("PRAGMA foreign_keys=ON")
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config("alembic.ini")
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    yield sessionmaker(engine, expire_on_commit=False)
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
    engine.dispose()


@pytest.fixture
def client(factory):
    tokens = {
        "owner": {"name": "builder"},
        "admin": {"name": "reviewer"},
        "owner-admin": {"name": "builder"},
        "other": {"name": "other"},
        "viewer": {"name": "auditor"},
        "builder": {"name": "developer"},
        "evaluator": {"name": "evaluator"},
        "user": {"name": "consumer"},
    }
    with factory.begin() as db:
        for subject, role in [("builder", "AGENT_OWNER"), ("other", "AGENT_OWNER"), ("reviewer", "SUPER_ADMIN"), ("auditor", "AUDITOR"), ("consumer", "AUTHENTICATED_USER")]:
            db.add(RoleAssignment(subject=subject, role=role, scope_type="platform", scope_id="*"))
    with TestClient(create_app(factory, tokens)) as client:
        client.factory = factory  # Explicit policy/evidence fixtures for legacy lifecycle tests.
        client.headers["Authorization"] = "Bearer owner"
        yield client


@pytest.fixture
def version(client):
    agent = client.post("/agents", json={"name": "Trip Planner"})
    assert agent.status_code == 201
    response = client.post(f"/agents/{agent.json()['id']}/versions", json={"configuration": {"prompt": "Plan a trip", "model": "fake", "routing": {"tags": ["travel"]}}})
    assert response.status_code == 201
    return response.json()
