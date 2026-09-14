import pytest
from sqlalchemy import select

from services.studio_api import authorization as auth
from services.studio_api.errors import DomainError
from services.studio_api.main import create_app
from services.studio_api.models import RoleAssignment
from services.studio_api.seed import seed_admin
from .test_api import decide, submit


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def grant(client, agent_id, subject, role, token="admin"):
    return client.post(f"/agents/{agent_id}/roles", headers=headers(token), json={"subject": subject, "role": role})


def test_same_identity_different_scopes_and_revocation(client, version):
    a = version["agent_id"]
    b = client.post("/agents", headers=headers("other"), json={"name": "Other agent"}).json()["id"]
    vb = client.post(f"/agents/{b}/versions", headers=headers("other"), json={"configuration": {}}).json()["id"]
    assert client.get(f"/agents/{b}").status_code == 403
    assignment = grant(client, b, "builder", "BUILDER").json()
    assert "agent.update" in client.get(f"/agents/{a}/permissions/me").json()["permissions"]
    b_permissions = client.get(f"/agents/{b}/permissions/me").json()["permissions"]
    assert "version.update" in b_permissions and "agent.update" not in b_permissions
    assert client.patch(f"/versions/{vb}", json={"configuration": {"prompt": "allowed"}}).status_code == 200
    assert client.patch(f"/agents/{b}", json={"name": "forbidden"}).status_code == 403
    assert client.post(f"/versions/{vb}/promotions", json={"target": "DEV_READY"}).status_code == 403
    assert {x["id"] for x in client.get("/agents").json()} == {a, b}
    assert client.delete(f"/agents/{b}/roles/{assignment['id']}", headers=headers("admin")).status_code == 204
    assert client.patch(f"/versions/{vb}", json={"configuration": {}}).status_code == 403
    assert {x["id"] for x in client.get("/agents").json()} == {a}
    events = client.get("/audit-events", headers=headers("admin"), params={"entity_id": assignment["id"]}).json()
    assert [e["action"] for e in events] == ["role.granted", "role.revoked"]
    assert all(e["scope_type"] == "agent" and e["scope_id"] == b and e["details"]["subject"] == "builder" for e in events)


def test_builder_and_owner_delegation(client, version):
    id, agent_id = version["id"], version["agent_id"]
    assert client.patch(f"/versions/{id}", headers=headers("builder"), json={"configuration": {}}).status_code == 403
    response = grant(client, agent_id, "developer", "BUILDER", "owner")
    assert response.status_code == 201
    assert client.patch(f"/versions/{id}", headers=headers("builder"), json={"configuration": {"tools": []}}).status_code == 200
    assert client.post(f"/agents/{agent_id}/versions", headers=headers("builder"), json={"configuration": {}}).status_code == 201
    for role in ["AGENT_OWNER", "EVALUATOR", "SUPER_ADMIN"]:
        assert grant(client, agent_id, "developer", role, "owner").status_code == 403
    assert grant(client, agent_id, "another", "BUILDER", "builder").status_code == 403
    request = submit(client, version).json()
    assert client.patch(f"/versions/{id}", headers=headers("builder"), json={"configuration": {}}).status_code == 409
    assert decide(client, request, token="builder").status_code == 403
    assert client.post(f"/versions/{id}/evaluations/hidden", headers=headers("builder")).status_code == 403


@pytest.mark.parametrize("token,subject,role", [("evaluator", "evaluator", "EVALUATOR"), ("viewer", "auditor", "AUDITOR"), ("user", "consumer", "AUTHENTICATED_USER")])
def test_non_authors_cannot_mutate(client, version, token, subject, role):
    agent_id, id = version["agent_id"], version["id"]
    assert grant(client, agent_id, subject, role).status_code == 201
    for method, path, body in [
        ("POST", "/agents", {"name": "Forbidden"}),
        ("PATCH", f"/agents/{agent_id}", {"name": "Forbidden"}),
        ("DELETE", f"/agents/{agent_id}", None),
        ("POST", f"/agents/{agent_id}/versions", {"configuration": {}}),
        ("PATCH", f"/versions/{id}", {"configuration": {}}),
        ("DELETE", f"/versions/{id}", None),
        ("POST", f"/versions/{id}/promotions", {"target": "DEV_READY"}),
        ("POST", f"/agents/{agent_id}/roles", {"subject": subject, "role": "AGENT_OWNER"}),
        ("POST", "/role-assignments", {"subject": subject, "role": "SUPER_ADMIN"}),
    ]:
        assert client.request(method, path, headers=headers(token), json=body).status_code == 403, path
    if token == "user":
        request = submit(client, version).json()
        for path in ["/agents", f"/agents/{agent_id}", f"/agents/{agent_id}/versions", f"/versions/{id}", f"/versions/{id}/promotions", f"/promotions/{request['id']}", f"/promotions/{request['id']}/reviews", "/audit-events", f"/agents/{agent_id}/roles", f"/agents/{agent_id}/permissions/me"]:
            assert client.get(path, headers=headers(token)).status_code == 403, path
    else:
        assert client.get(f"/versions/{id}", headers=headers(token)).status_code == 200


def test_scoped_audit_does_not_leak_other_resources(client, version):
    other = client.post("/agents", headers=headers("other"), json={"name": "Private"}).json()
    assert all(e["scope_id"] == version["agent_id"] for e in client.get("/audit-events").json())
    assert client.get("/audit-events", params={"entity_id": other["id"]}).json() == []
    assert client.get("/audit-events", params={"agent_id": other["id"]}).status_code == 403
    assert client.get(f"/agents/{other['id']}", headers=headers("admin")).status_code == 200


def test_role_constraints_and_scope_confusion(client, version):
    agent_id = version["agent_id"]
    response = grant(client, agent_id, "developer", "BUILDER")
    assert response.status_code == 201
    assert grant(client, agent_id, "developer", "BUILDER").status_code == 409
    assert grant(client, agent_id, "developer", "SUPER_ADMIN").status_code == 422
    assert grant(client, agent_id, " ", "BUILDER").status_code == 422
    assert client.delete(f"/role-assignments/{response.json()['id']}", headers=headers("admin")).status_code == 404
    assert client.get("/role-assignments").status_code == 403


def test_platform_grant_and_revoke_are_effective(client, version):
    assert client.get(f"/agents/{version['agent_id']}", headers=headers("user")).status_code == 403
    response = client.post("/role-assignments", headers=headers("admin"), json={"subject": "consumer", "role": "AUDITOR"})
    assert response.status_code == 201
    assert client.get(f"/agents/{version['agent_id']}", headers=headers("user")).status_code == 200
    assert client.delete(f"/role-assignments/{response.json()['id']}", headers=headers("admin")).status_code == 204
    assert client.get(f"/agents/{version['agent_id']}", headers=headers("user")).status_code == 403


def test_identity_adapter_rejects_embedded_authority(factory):
    with pytest.raises(ValueError, match="roles belong in the database"):
        create_app(factory, {"token": {"name": "attacker", "role": "SUPER_ADMIN"}})


def test_bootstrap_is_one_shot_even_after_admin_revocation(factory):
    with factory.begin() as db:
        seed_admin(db, "first-admin")
    with factory.begin() as db:
        assert "rbac.manage" in auth.permissions(db, auth.Principal("first-admin"))
        assignment = db.scalar(select(RoleAssignment).where(RoleAssignment.subject == "first-admin"))
        db.delete(assignment)
    with factory.begin() as db:
        with pytest.raises(DomainError, match="already bootstrapped"):
            seed_admin(db, "attacker")


def test_evaluation_hooks_do_not_certify_or_expose_hidden_results(client, version):
    id = version["id"]
    grant(client, version["agent_id"], "evaluator", "EVALUATOR")
    for kind, token in [("visible", "owner"), ("certification", "evaluator"), ("hidden", "admin")]:
        response = client.post(f"/versions/{id}/evaluations/{kind}", headers=headers(token))
        assert response.status_code == 200 and response.json()["status"] == "NOT_IMPLEMENTED"
    for token in ["owner", "evaluator", "viewer", "user"]:
        assert client.post(f"/versions/{id}/evaluations/hidden", headers=headers(token)).status_code == 403
    assert client.get(f"/versions/{id}").json()["state"] == "DRAFT"
