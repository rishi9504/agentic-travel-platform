import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from services.studio_api import authorization as auth
from services.studio_api.errors import DomainError
from services.studio_api.main import create_app
from services.studio_api.models import AuditEvent, RoleAssignment
from services.studio_api.seed import seed_admin
from services.studio_api.seed_demo import DEMO_ASSIGNMENTS, seed_demo_roles


def test_bearer_security_is_in_openapi_and_resolves_identity(factory):
    with factory.begin() as db:
        db.add(RoleAssignment(subject="builder", role="AGENT_OWNER", scope_type="platform", scope_id="*"))
    with TestClient(create_app(factory, {"local-owner-token": {"name": "builder"}})) as client:
        schema = client.get("/openapi.json").json()
        assert schema["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"
        assert schema["paths"]["/agents"]["get"]["security"] == [{"HTTPBearer": []}]
        created = client.post("/agents", headers={"Authorization": "Bearer local-owner-token"}, json={"name": "Bearer identity"})
        assert created.status_code == 201 and created.json()["owner"] == "builder"
        denied = client.get("/agents", headers={"Authorization": "Basic local-owner-token"})
        assert denied.status_code == 401 and denied.headers["www-authenticate"] == "Bearer"


def test_cors_is_limited_to_configured_studio_origin(factory):
    with TestClient(create_app(factory, {}, cors_origins=["http://localhost:5173", "http://127.0.0.1:5173"])) as client:
        headers = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"}
        assert client.options("/agents", headers=headers).headers["access-control-allow-origin"] == "http://localhost:5173"
        headers["Origin"] = "http://127.0.0.1:5173"
        assert client.options("/agents", headers=headers).headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
        headers["Origin"] = "https://untrusted.example"
        assert "access-control-allow-origin" not in client.options("/agents", headers=headers).headers


def test_demo_bootstrap_requires_first_admin_and_is_idempotent(factory):
    with factory.begin() as db:
        with pytest.raises(DomainError, match="first Super Admin"):
            seed_demo_roles(db, "reviewer")
    with factory.begin() as db:
        seed_admin(db, "reviewer")
    with factory.begin() as db:
        assert len(seed_demo_roles(db, "reviewer")) == 4
    with factory.begin() as db:
        assert seed_demo_roles(db, "reviewer") == []
        rows = db.scalars(select(RoleAssignment).where(RoleAssignment.subject.in_([x[0] for x in DEMO_ASSIGNMENTS]))).all()
        assert {(row.subject, row.role, row.scope_type, row.scope_id) for row in rows} == {
            (subject, role, "platform", "*") for subject, role in DEMO_ASSIGNMENTS
        }
        events = db.scalars(select(AuditEvent).where(AuditEvent.action == "role.granted")).all()
        assert len(events) == 5  # first administrator plus the four demo grants
        for subject, role in DEMO_ASSIGNMENTS:
            permissions = auth.permissions(db, auth.Principal(subject))
            assert permissions == auth.assignment_permissions(next(row for row in rows if row.subject == subject and row.role == role))


def test_demo_bootstrap_requires_real_persisted_admin_permission(factory):
    with factory.begin() as db:
        seed_admin(db, "reviewer")
    with factory.begin() as db:
        with pytest.raises(DomainError, match="rbac.manage"):
            seed_demo_roles(db, "attacker")
