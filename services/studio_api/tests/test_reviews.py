from .test_api import decide, submit
from .test_rbac import grant, headers


def review(client, request, stage="EVALUATION", outcome="APPROVED", token="evaluator"):
    return client.post(f"/promotions/{request['id']}/reviews", headers=headers(token), json={"stage": stage, "outcome": outcome, "reason": "Review evidence"})


def test_multiple_reviews_are_separate_from_final_status(client, version):
    grant(client, version["agent_id"], "evaluator", "EVALUATOR")
    request = submit(client, version).json()
    assert review(client, request).status_code == 201
    assert review(client, request, "SECURITY", token="admin").status_code == 201
    assert review(client, request, "COMPLIANCE").status_code == 403
    assert decide(client, request, token="evaluator").status_code == 403
    assert client.get(f"/promotions/{request['id']}").json()["status"] == "PENDING"
    assert client.get(f"/versions/{version['id']}").json()["state"] == "DRAFT"
    history = client.get(f"/versions/{version['id']}/promotions").json()[0]
    assert len(history["reviews"]) == 2 and history["decision"] is None
    assert decide(client, request).status_code == 200
    assert review(client, request).status_code == 409
    history = client.get(f"/versions/{version['id']}/promotions").json()[0]
    assert len(history["reviews"]) == 2 and history["decision"]["outcome"] == "APPROVED"
    events = client.get("/audit-events").json()
    assert sum(e["action"] == "promotion.review_recorded" for e in events) == 2


def test_rejected_review_requires_audited_override(client, version):
    grant(client, version["agent_id"], "evaluator", "EVALUATOR")
    request = submit(client, version).json()
    assert review(client, request, outcome="REJECTED").status_code == 201
    assert decide(client, request).status_code == 409
    # Explicit bootstrap review is now required; the earlier rejection still vetoes.
    assert review(client, request, token="admin").status_code == 201
    assert decide(client, request).status_code == 409
    body = {"outcome": "APPROVED", "reason": "Release review", "override_reason": "Accepted documented risk"}
    assert client.post(f"/promotions/{request['id']}/decision", json=body).status_code == 403
    assert client.post(f"/promotions/{request['id']}/decision", headers=headers("admin"), json=body).status_code == 200
    events = client.get("/audit-events").json()
    override = next(e for e in events if e["action"] == "policy.override")
    assert override["actor"] == "reviewer" and override["scope_id"] == version["agent_id"]
    assert override["details"]["reason"] == body["override_reason"]


def test_owner_snapshot_and_requester_remain_disqualified(client, version):
    agent_id = version["agent_id"]
    # Two assigned owners; one is later removed and elevated to Super Admin.
    assignment = grant(client, agent_id, "other", "AGENT_OWNER").json()
    for target in ["DEV_READY", "UAT_READY", "CERTIFIED", "STAGING"]:
        assert decide(client, submit(client, version, target).json()).status_code == 200
    request = submit(client, version, "PRODUCTION").json()
    assert client.delete(f"/agents/{agent_id}/roles/{assignment['id']}", headers=headers("admin")).status_code == 204
    assert client.post("/role-assignments", headers=headers("admin"), json={"subject": "other", "role": "SUPER_ADMIN"}).status_code == 201
    body = {"outcome": "APPROVED", "reason": "Attempted self approval", "override_reason": "Override"}
    assert client.post(f"/promotions/{request['id']}/decision", headers=headers("other"), json=body).status_code == 403
    assert decide(client, request).status_code == 200


def test_nonowner_requester_cannot_self_approve_production(client, version):
    for target in ["DEV_READY", "UAT_READY", "CERTIFIED", "STAGING"]:
        assert decide(client, submit(client, version, target).json()).status_code == 200
    request = client.post(f"/versions/{version['id']}/promotions", headers=headers("admin"), json={"target": "PRODUCTION"}).json()
    assert decide(client, request).status_code == 403
    assert client.post("/role-assignments", headers=headers("admin"), json={"subject": "other", "role": "SUPER_ADMIN"}).status_code == 201
    assert decide(client, request, token="other").status_code == 200
