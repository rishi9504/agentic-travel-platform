import pytest

from services.studio_api.domain import NEXT


def submit(client, version, target="DEV_READY"):
    # Task 005 replaces unconditional higher-stage approval with governed fixtures.
    if target in {"UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION"}:
        current = client.get(f"/versions/{version['id']}")
        if current.status_code == 200 and NEXT.get(current.json()["state"]) == target:
            from services.studio_api.seed_promotion import prepare_evidence
            prepare_evidence(client.factory, version["id"])
    return client.post(f"/versions/{version['id']}/promotions", json={"target": target})


def decide(client, request, outcome="APPROVED", token="admin"):
    if outcome == "APPROVED" and token in {"admin", "other"}:
        current = client.get(f"/promotions/{request['id']}", headers={"Authorization": "Bearer admin"}).json()
        if current.get("status") == "PENDING":
            reviews = client.get(f"/promotions/{request['id']}/reviews", headers={"Authorization": "Bearer admin"}).json()
            if not reviews:
                # The reviewer must be independent even when the requester is an admin.
                reviewer = "other" if current["requested_by"] == "reviewer" else "admin"
                client.post(f"/promotions/{request['id']}/reviews", headers={"Authorization": f"Bearer {reviewer}"},
                            json={"stage": "EVALUATION", "outcome": "APPROVED", "reason": "Explicit fixture review"})
            if current["target"] in {"UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION"}:
                client.post(f"/promotions/{request['id']}/assess", headers={"Authorization": "Bearer admin", "Idempotency-Key": request["id"]})
    return client.post(f"/promotions/{request['id']}/decision", headers={"Authorization": f"Bearer {token}"}, json={"outcome": outcome, "reason": "Reviewed configuration"})


def test_crud(client, version):
    id = version["id"]
    assert client.get("/health").status_code == 200
    assert client.get(f"/versions/{id}").json() == version
    assert client.patch(f"/versions/{id}", json={"configuration": {"prompt": "new"}}).status_code == 200
    assert len(client.get(f"/agents/{version['agent_id']}/versions").json()) == 1
    assert client.patch(f"/agents/{version['agent_id']}", json={"name": "Renamed"}).status_code == 200
    assert client.delete(f"/versions/{id}").status_code == 204
    assert client.get(f"/versions/{id}").status_code == 404
    assert client.delete(f"/agents/{version['agent_id']}").status_code == 204
    assert client.get(f"/agents/{version['agent_id']}").json()["archived"] is True
    assert client.post(f"/agents/{version['agent_id']}/versions", json={"configuration": {}}).status_code == 409


@pytest.mark.parametrize("outcome", ["REJECTED", "CANCELLED", "EXPIRED"])
def test_rejected_cancelled_expired_remain_frozen(client, version, outcome):
    request = submit(client, version).json()
    assert client.get(f"/versions/{version['id']}").json()["state"] == "DRAFT"
    assert submit(client, version).status_code == 409
    assert decide(client, request, outcome).status_code == 200
    current = client.get(f"/versions/{version['id']}").json()
    assert current["state"] == "DRAFT" and current["frozen"]
    assert client.patch(f"/versions/{version['id']}", json={"configuration": {}}).status_code == 409
    assert client.delete(f"/versions/{version['id']}").status_code == 409
    assert decide(client, request).status_code == 409
    assert submit(client, version).status_code == 201
    history = client.get(f"/versions/{version['id']}/promotions").json()
    assert len(history) == 2 and history[0]["decision"]["outcome"] == outcome
    events = client.get("/audit-events", params={"entity_id": request["id"]}).json()
    assert [e["action"] for e in events] == ["promotion.requested", f"promotion.{outcome.lower()}"]
    replacement = client.post(f"/agents/{version['agent_id']}/versions", json={"configuration": {"prompt": "fixed"}}).json()
    assert replacement["number"] == 2 and not replacement["frozen"]


def test_full_lifecycle_and_independent_production_approval(client, version, factory):
    for target in NEXT.values():
        response = submit(client, version, target)
        assert response.status_code == 201, response.text
        request = response.json()
        if target == "PRODUCTION":
            # Elevating the owner's persisted authority still cannot bypass independence.
            from services.studio_api.models import RoleAssignment
            with factory.begin() as db:
                db.add(RoleAssignment(subject="builder", role="SUPER_ADMIN", scope_type="platform", scope_id="*"))
            assert decide(client, request, token="owner-admin").status_code == 403
        assert decide(client, request).status_code == 200
        assert client.get(f"/versions/{version['id']}").json()["state"] == target
    assert submit(client, version).status_code == 409


def test_illegal_transitions_and_validation(client, version):
    for target in ["UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION", "DEPRECATED"]:
        assert submit(client, version, target).status_code == 409
    assert submit(client, version, "BOGUS").status_code == 422
    assert client.patch(f"/versions/{version['id']}", json={"configuration": {}, "state": "PRODUCTION"}).status_code == 422
    assert not client.get(f"/versions/{version['id']}").json()["frozen"]
    assert client.get(f"/versions/{version['id']}/promotions").json() == []


def test_auth_and_ownership(client, version):
    assert client.get("/agents", headers={"Authorization": "Bearer invalid"}).status_code == 401
    for token in ["viewer", "other"]:
        headers = {"Authorization": f"Bearer {token}"}
        assert client.patch(f"/versions/{version['id']}", headers=headers, json={"configuration": {}}).status_code == 403
        assert client.post(f"/versions/{version['id']}/promotions", headers=headers, json={"target": "DEV_READY"}).status_code == 403
    request = submit(client, version).json()
    assert decide(client, request, token="owner").status_code == 403
    assert decide(client, request, "CANCELLED", "other").status_code == 403
    assert decide(client, request, "CANCELLED", "owner").status_code == 200


def test_archived_agent_blocks_approval(client, version):
    request = submit(client, version).json()
    assert client.delete(f"/agents/{version['agent_id']}").status_code == 204
    assert decide(client, request).status_code == 409
    assert decide(client, request, "REJECTED").status_code == 200
