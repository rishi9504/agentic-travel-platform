from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event

import pytest
from sqlalchemy import func, select
from services.studio_api import domain, promotion_domain as promotion, seed_promotion
from services.studio_api.authorization import Principal
from services.studio_api.errors import DomainError
from services.studio_api.evaluation_worker import EvaluationWorker
from services.studio_api.models import AgentVersion, EvaluationRun, EvaluationExecutionGrant, PromotionDecision, RoleAssignment
from services.studio_api.promotion_models import CertificationRecord, CertificationEvent, PolicyEvaluation, PolicyEvaluationEvent, PromotionException, PromotionPolicyVersion
from .test_promotion_policy import post, request, review, decide, candidate, assess, advance


def test_invalidation_history_is_append_only_and_idempotent(client, factory, version):
    ids = candidate(client, factory, version)
    advance(client, version, ["UAT_READY", "CERTIFIED"])
    cert = client.get(f"/versions/{version['id']}/certificates").json()[0]
    with factory.begin() as db:
        run = domain.get(db, EvaluationRun, ids["run"])
        EvaluationWorker(factory)._aggregate(db, run)
    for _ in range(2):
        assert client.get(f"/versions/{version['id']}/certificates").json()[0]["status"] == "INVALIDATED"
    with factory() as db:
        record = db.get(CertificationRecord, cert["id"])
        old = db.get(PolicyEvaluation, record.assessment_id)
        assert old.outcome == "PASS"
        assert [e.kind for e in db.scalars(select(CertificationEvent).where(
            CertificationEvent.certificate_id == record.id).order_by(CertificationEvent.created_at))] == ["ISSUED", "INVALIDATED"]
        assert db.scalar(select(func.count()).select_from(PolicyEvaluationEvent).where(
            PolicyEvaluationEvent.assessment_id == old.id, PolicyEvaluationEvent.kind == "INVALIDATED")) == 1
    detail = client.get(f"/certificates/{cert['id']}/detail", headers={"Authorization": "Bearer admin"}).json()
    assert detail["status"] == "INVALIDATED" and len(detail["events"]) == 2
    req = request(client, version, "STAGING"); review(client, req); assess(client, req)
    assert decide(client, req).json()["detail"] == "VALID_CERTIFICATE_REQUIRED"


def test_new_assessment_supersedes_history_and_old_exception(client, factory, version):
    candidate(client, factory, version, failed=True, exceptions=True)
    req = request(client, version, "UAT_READY"); review(client, req)
    old = assess(client, req)
    body = {"assessment_id": old["id"], "gate_ids": ["quality:success"], "reason": "Temporary",
            "expires_at": (promotion.utcnow() + timedelta(minutes=5)).isoformat()}
    assert post(client, "/promotion-exceptions", body).status_code == 201
    new = assess(client, req)
    assert new["status"] == "FAIL" and decide(client, req).status_code == 409
    assert post(client, "/promotion-exceptions", body).json()["detail"] == "ASSESSMENT_STALE"
    detail = client.get(f"/policy-assessments/{old['id']}/detail", headers={"Authorization": "Bearer admin"}).json()
    assert detail["original_outcome"] == "FAIL" and detail["status"] == "INCOMPLETE"
    assert detail["events"][0]["kind"] == "SUPERSEDED" and detail["events"][0]["replacement_id"] == new["id"]


def test_readiness_uses_final_authority_without_issuing_certificate(client, factory, version):
    candidate(client, factory, version, hidden=True); advance(client, version, ["UAT_READY"])
    req = request(client, version, "CERTIFIED")
    url = f"/promotions/{req['id']}/readiness"
    assert not client.get(url, headers={"Authorization": "Bearer admin"}).json()["can_approve"]
    review(client, req); assess(client, req)
    result = client.get(url, headers={"Authorization": "Bearer admin"}).json()
    assert result == {"can_approve": True, "blocker": None, "required_reviews": ["EVALUATION"]}
    public = client.get(url).json()
    assert not public["can_approve"] and public["required_reviews"] == []
    assert set(public) == {"can_approve", "blocker", "required_reviews"}
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(CertificationRecord)) == 0
        assert db.get(AgentVersion, version["id"]).state == "UAT_READY"
    assert decide(client, req).status_code == 200
    assert not client.get(url, headers={"Authorization": "Bearer admin"}).json()["can_approve"]


def test_production_exception_requires_two_independent_current_authorities(client, factory, version):
    ids = candidate(client, factory, version)
    advance(client, version, ["UAT_READY", "CERTIFIED", "STAGING"])
    body = seed_promotion.policy_document("PRODUCTION", ids["dataset"], ids["suite"], ids["evaluator"], threshold="1.01", exceptions=True)
    policy = post(client, "/promotion-policies", {"name": "production-soft", "document": body}).json()
    post(client, f"/promotion-policies/{policy['id']}/activate", {})
    req = request(client, version, "PRODUCTION"); review(client, req); a = assess(client, req)
    exc = post(client, "/promotion-exceptions", {"assessment_id": a["id"], "gate_ids": ["quality:success"],
        "reason": "Bounded production deviation", "expires_at": (promotion.utcnow() + timedelta(minutes=10)).isoformat()}).json()
    assert decide(client, req).status_code == 409
    assert post(client, f"/promotion-exceptions/{exc['id']}/approve").status_code == 403
    post(client, "/role-assignments", {"subject": "builder", "role": "SUPER_ADMIN"})
    assert post(client, f"/promotion-exceptions/{exc['id']}/approve", token="owner-admin").status_code == 403
    assert decide(client, req, token="owner-admin").status_code == 403
    assignment = post(client, "/role-assignments", {"subject": "other", "role": "SUPER_ADMIN"}).json()
    assert post(client, f"/promotion-exceptions/{exc['id']}/approve", token="other").status_code == 200
    assert client.delete(f"/role-assignments/{assignment['id']}", headers={"Authorization": "Bearer admin"}).status_code == 204
    assert decide(client, req).status_code == 409
    post(client, "/role-assignments", {"subject": "other", "role": "SUPER_ADMIN"})
    assert decide(client, req).status_code == 200
    with factory() as db: assert db.get(PolicyEvaluation, a["id"]).outcome == "FAIL"


@pytest.mark.parametrize("state", ["PARTIAL", "CANCELLED", "FAILED", "RUNNING"])
def test_noncompleted_authoritative_runs_cannot_pass(client, factory, version, state):
    ids = candidate(client, factory, version)
    with factory.begin() as db: db.get(EvaluationRun, ids["run"]).state = state
    req = request(client, version, "UAT_READY"); review(client, req)
    assert assess(client, req)["status"] == "INCOMPLETE"
    assert decide(client, req).status_code == 409


@pytest.mark.parametrize("mutation", ["policy", "activation", "grant", "role", "expiry"])
def test_postgres_authority_change_wins_waiting_approval(client, factory, version, monkeypatch, mutation):
    if factory.kw["bind"].dialect.name != "postgresql": pytest.skip("PostgreSQL lock ordering proof")
    ids = candidate(client, factory, version)
    req = request(client, version, "UAT_READY"); review(client, req); a = assess(client, req)
    entered, release, started = Event(), Event(), Event()
    clock = promotion.utcnow()
    monkeypatch.setattr(promotion, "utcnow", lambda: clock)
    def change():
        nonlocal clock
        with factory.begin() as db:
            if mutation == "grant":
                domain.get(db, EvaluationRun, ids["run"])
                db.scalar(select(EvaluationExecutionGrant).where(EvaluationExecutionGrant.run_id == ids["run"])).revoked_at = clock
            else:
                promotion.lock_governance(db)
                if mutation == "policy": promotion.revoke_policy(db, Principal("reviewer"), ids["UAT_READY"])
                elif mutation == "activation":
                    doc = seed_promotion.policy_document("UAT_READY", ids["dataset"], ids["suite"], ids["evaluator"])
                    new = promotion.publish_policy(db, Principal("reviewer"), "invalidate", doc)
                    promotion.activate_policy(db, Principal("reviewer"), new.id, invalidate_previous=True)
                elif mutation == "role":
                    row = db.scalar(select(RoleAssignment).where(RoleAssignment.subject == "reviewer"))
                    domain.revoke_role(db, Principal("reviewer"), row.id)
            entered.set(); assert release.wait(20)
            if mutation == "expiry": clock += timedelta(days=2)
    def approve():
        started.set()
        try:
            with factory.begin() as db: domain.decide(db, req["id"], "APPROVED", "Race", Principal("reviewer"))
            return "approved"
        except DomainError as exc: return exc.message
    with ThreadPoolExecutor(max_workers=2) as pool:
        changing = pool.submit(change); assert entered.wait(20)
        approving = pool.submit(approve); assert started.wait(20)
        release.set(); changing.result(timeout=20)
        assert approving.result(timeout=20) != "approved"
    with factory() as db:
        assert db.get(AgentVersion, version["id"]).state == "DEV_READY"
        assert db.get(PolicyEvaluation, a["id"]).outcome == "PASS"
        assert not db.scalar(select(PromotionDecision).where(PromotionDecision.request_id == req["id"]))


def test_seed_resumes_after_interruption_and_includes_real_exceptions(client, factory, monkeypatch):
    real = seed_promotion.prepare_evidence
    def interrupted(*args, **kwargs): raise RuntimeError("Simulated interruption after bootstrap commit")
    monkeypatch.setattr(seed_promotion, "prepare_evidence", interrupted)
    with pytest.raises(RuntimeError): seed_promotion.seed(factory)
    monkeypatch.setattr(seed_promotion, "prepare_evidence", real)
    result = seed_promotion.seed(factory)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(AgentVersion)) == 7
        assert db.get(PromotionException, result["exception"]["exception_id"])
        assert db.get(AgentVersion, result["exception"]["version_id"]).state == "UAT_READY"
        assert db.get(PolicyEvaluation, result["expired"]["assessment_id"]).outcome == "INCOMPLETE"
    req = {"id": result["policy-change"]["request_id"]}
    assert decide(client, req).json()["detail"] == "GOVERNED_POLICY_REQUIRED"
    assert seed_promotion.seed(factory) == result
    with factory() as db:
        assert db.get(PromotionPolicyVersion, result["exception"]["UAT_READY"]).revoked_at is None


def test_unknown_currency_and_safety_override_fail_closed(client, factory, version):
    ids = candidate(client, factory, version)
    body = seed_promotion.policy_document("UAT_READY", ids["dataset"], ids["suite"], ids["evaluator"])
    gate = body["evidence"][0]["gates"][0]
    gate.update(metric="cost.estimated", unit="unknown", aggregation="SUM")
    assert post(client, "/promotion-policies", {"name": "invalid-currency", "document": body}).status_code == 422
    gate.update(metric="task_success", unit=None, aggregation="MEAN", safety=True, overridable=True)
    assert post(client, "/promotion-policies", {"name": "invalid-safety", "document": body}).status_code == 422


def test_observed_certificate_invalidation_cannot_resurrect_after_authority_restored(client, factory, version):
    candidate(client, factory, version, failed=True, exceptions=True)
    for target in ("UAT_READY", "CERTIFIED"):
        req = request(client, version, target); review(client, req); a = assess(client, req)
        post(client, "/promotion-exceptions", {"assessment_id": a["id"], "gate_ids": ["quality:success"],
            "reason": "Soft fixture", "expires_at": (promotion.utcnow() + timedelta(minutes=10)).isoformat()})
        assert decide(client, req).status_code == 200
    post(client, "/role-assignments", {"subject": "other", "role": "SUPER_ADMIN"})
    with factory.begin() as db:
        role = db.scalar(select(RoleAssignment).where(RoleAssignment.subject == "reviewer"))
        domain.revoke_role(db, Principal("other"), role.id)
    assert client.get(f"/versions/{version['id']}/certificates").json()[0]["status"] == "INVALIDATED"
    post(client, "/role-assignments", {"subject": "reviewer", "role": "SUPER_ADMIN"}, token="other")
    assert client.get(f"/versions/{version['id']}/certificates").json()[0]["status"] == "INVALIDATED"
