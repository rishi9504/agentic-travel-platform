from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier, Event
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from services.studio_api import domain, promotion_domain as promotion, evaluation_domain
from services.studio_api.authorization import Principal
from services.studio_api.errors import DomainError
from services.studio_api.evaluation_worker import EvaluationWorker
from services.studio_api.models import AgentVersion, EvaluationRun, PromotionDecision, RunMetric, RoleAssignment
from services.studio_api.promotion_models import CertificationRecord, PolicyEvaluation, PromotionPolicyVersion, CertificationAttempt
from services.studio_api.promotion_policy import PolicyDocument, evaluate
from services.studio_api.seed_promotion import prepare_evidence, policy_document


def post(client, path, body=None, token="admin", key=None):
    return client.post(path, headers={"Authorization": f"Bearer {token}", "Idempotency-Key": key or str(uuid4())}, json=body)


def request(client, version, target):
    result = post(client, f"/versions/{version['id']}/promotions", {"target": target}, "owner")
    assert result.status_code == 201, result.text
    return result.json()


def review(client, req, token="admin", outcome="APPROVED", stage="EVALUATION"):
    result = post(client, f"/promotions/{req['id']}/reviews", {"stage": stage, "outcome": outcome, "reason": "Independent fixture review"}, token)
    assert result.status_code == 201, result.text


def decide(client, req, token="admin", outcome="APPROVED", **extra):
    return post(client, f"/promotions/{req['id']}/decision", {"outcome": outcome, "reason": "Reviewed authoritative evidence", **extra}, token)


def bootstrap(client, version):
    req = request(client, version, "DEV_READY"); review(client, req)
    result = decide(client, req)
    assert result.status_code == 200, result.text


def candidate(client, factory, version, **options):
    bootstrap(client, version)
    return prepare_evidence(factory, version["id"], **options)


def assess(client, req):
    response = post(client, f"/promotions/{req['id']}/assess")
    assert response.status_code == 201, response.text
    return response.json()


def advance(client, version, targets):
    for target in targets:
        req = request(client, version, target); review(client, req)
        assert assess(client, req)["status"] == "PASS"
        result = decide(client, req)
        assert result.status_code == 200, result.text
    return req


def pure_fixture():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    policy = PolicyDocument.model_validate(policy_document("UAT_READY", "dataset", "suite", "evaluator"))
    item = {"eligible": True, "dataset_version_id": "dataset", "suite_version_id": "suite", "evaluators": ["evaluator"],
        "execution_context": {"policy": {}, "adapter": "fake.agent_version.v1", "configuration": {}},
        "total": 2, "completed": 2, "finished_at": now.isoformat(), "metrics": {"task_success": {
            "samples": 2, "unit": None, "aggregation": "MEAN", "value": "1"}}}
    return policy, {"quality": item}, now


@pytest.mark.parametrize("change,expected", [
    (lambda x: None, "PASS"),
    (lambda x: x.update(eligible=False), "INCOMPLETE"),
    (lambda x: x.update(total=0, completed=0), "INCOMPLETE"),
    (lambda x: x.update(completed=1), "INCOMPLETE"),
    (lambda x: x.update(dataset_version_id="foreign"), "INCOMPLETE"),
    (lambda x: x.update(suite_version_id="foreign"), "INCOMPLETE"),
    (lambda x: x.update(evaluators=["foreign"]), "INCOMPLETE"),
    (lambda x: x.update(finished_at="2025-01-01T00:00:00+00:00"), "INCOMPLETE"),
    (lambda x: x.update(metrics={}), "INCOMPLETE"),
    (lambda x: x["metrics"]["task_success"].update(samples=0), "INCOMPLETE"),
    (lambda x: x["metrics"]["task_success"].update(unit="USD"), "INCOMPLETE"),
    (lambda x: x["metrics"]["task_success"].update(value="0.999999999"), "FAIL"),
    (lambda x: x.update(severe=True), "FAIL"),
])
def test_pure_policy_boundaries(change, expected):
    policy, evidence, now = pure_fixture(); change(evidence["quality"])
    assert evaluate(policy, evidence, now)[0] == expected


def test_pure_baseline_direction_and_missing_judge():
    policy, evidence, now = pure_fixture()
    group = policy.evidence[0]; group.baseline_run_id = "baseline"; group.gates[0].baseline_delta = True
    group.gates[0].threshold = 0; group.gates[0].direction = "AT_MOST"
    assert evaluate(policy, evidence, now)[0] == "INCOMPLETE"
    baseline = deepcopy(evidence["quality"]); baseline["id"] = "baseline"
    evidence["quality"]["baseline"] = baseline
    assert evaluate(policy, evidence, now)[0] == "PASS"
    baseline["execution_context"] = {"adapter": "different"}
    assert evaluate(policy, evidence, now)[0] == "INCOMPLETE"
    baseline["execution_context"] = deepcopy(evidence["quality"]["execution_context"])
    baseline["dataset_version_id"] = "foreign"
    assert evaluate(policy, evidence, now)[0] == "INCOMPLETE"


def test_bootstrap_explicit_review_missing_policy_and_legacy_certificate(client, version):
    req = request(client, version, "DEV_READY")
    assert decide(client, req).json()["detail"] == "BOOTSTRAP_REVIEW_REQUIRED"
    review(client, req); assert decide(client, req).status_code == 200
    req = request(client, version, "UAT_READY"); review(client, req)
    assert decide(client, req).json()["detail"] == "GOVERNED_POLICY_REQUIRED"
    assert client.get(f"/versions/{version['id']}/certificates").json() == []
    assert post(client, f"/versions/{version['id']}/promotions", {"target": "UAT_READY", "risk": "LOW", "metrics": {"task_success": 1}}, "owner").status_code == 422


def test_full_policy_lifecycle_issues_exact_certificate_and_preserves_independence(client, factory, version):
    ids = candidate(client, factory, version)
    advance(client, version, ["UAT_READY"])
    req = request(client, version, "CERTIFIED"); review(client, req); assess(client, req)
    with factory.begin() as db:
        db.add(RoleAssignment(subject="builder", role="SUPER_ADMIN", scope_type="platform", scope_id="*"))
    assert decide(client, req, "owner-admin").status_code == 403
    assert decide(client, req).status_code == 200
    certificates = client.get(f"/versions/{version['id']}/certificates").json()
    assert len(certificates) == 1 and certificates[0]["status"] == "VALID"
    advance(client, version, ["STAGING", "PRODUCTION"])
    with factory() as db:
        cert = db.scalar(select(CertificationRecord).where(CertificationRecord.version_id == version["id"]))
        assert cert.scope == {"context": "OFFLINE_V1", "binding_assertion": None, "release_assertion": None}
        assert db.get(EvaluationRun, ids["run"]).target_digest == cert.target_digest


@pytest.mark.parametrize("mutation", ["repair", "withdraw", "policy", "grant", "role", "expiry"])
def test_approval_revalidates_every_authority_boundary(client, factory, version, monkeypatch, mutation):
    ids = candidate(client, factory, version)
    req = request(client, version, "UAT_READY"); review(client, req)
    assessment = assess(client, req)
    if mutation in {"repair", "withdraw"}:
        with factory.begin() as db:
            run = domain.get(db, EvaluationRun, ids["run"])
            if mutation == "repair": EvaluationWorker(factory)._aggregate(db, run)
            else:
                db.execute(delete(RunMetric).where(RunMetric.run_id == run.id)); run.evidence_revision += 1
    elif mutation == "policy": post(client, f"/promotion-policies/{ids['UAT_READY']}/revoke")
    elif mutation == "grant": post(client, f"/evaluation-runs/{ids['run']}/execution-grant/revoke", {"name": "Revoke"})
    elif mutation == "role":
        with factory.begin() as db:
            db.execute(delete(RoleAssignment).where(RoleAssignment.subject == "reviewer"))
    else:
        clock = promotion.utcnow() + timedelta(days=2); monkeypatch.setattr(promotion, "utcnow", lambda: clock)
    result = decide(client, req)
    assert result.status_code in {403, 409}, result.text
    with factory() as db:
        assert db.get(AgentVersion, version["id"]).state == "DEV_READY"
        assert db.get(PolicyEvaluation, assessment["id"]).outcome == "PASS"
        assert not db.scalar(select(PromotionDecision).where(PromotionDecision.request_id == req["id"]))


def test_policy_activation_pins_requests_and_rejects_unknown_metrics(client, factory, version):
    ids = candidate(client, factory, version)
    req = request(client, version, "UAT_READY"); review(client, req); assess(client, req)
    body = policy_document("UAT_READY", ids["dataset"], ids["suite"], ids["evaluator"], threshold="1.01")
    response = post(client, "/promotion-policies", {"name": "replacement", "document": body}, key="publish")
    assert response.status_code == 201, response.text
    assert post(client, "/promotion-policies", {"name": "replacement", "document": body}, key="publish").json()["id"] == response.json()["id"]
    post(client, f"/promotion-policies/{response.json()['id']}/activate", {"invalidate_previous": False})
    assert decide(client, req).status_code == 200
    body["evidence"][0]["gates"][0]["metric"] = "invented"
    assert post(client, "/promotion-policies", {"name": "invalid", "document": body}).status_code == 422
    body["risk"] = "ANY"
    assert post(client, "/promotion-policies", {"name": "ambiguous", "document": body}).status_code == 422
    assert post(client, f"/versions/{version['id']}/governed-risk", {"risk": "LOW"}).status_code == 422


def test_hidden_shapes_and_attempt_limit_cover_original_endpoint(client, factory, version):
    ids = candidate(client, factory, version, hidden=True)
    advance(client, version, ["UAT_READY", "CERTIFIED"])
    cert = client.get(f"/versions/{version['id']}/certificates").json()[0]
    req = request(client, version, "STAGING"); review(client, req); assessment = assess(client, req)
    public = client.get(f"/promotions/{req['id']}/assessments").json()[0]
    assert public["restricted"] and set(public) == {"id", "request_id", "status", "restricted"}
    assert client.get(f"/policy-assessments/{assessment['id']}/detail").status_code == 403
    assert client.get(f"/certificates/{cert['id']}/detail").status_code == 403
    assert client.get(f"/promotion-policies/{ids['CERTIFIED']}/detail").status_code == 403
    assert client.get(f"/promotions/{req['id']}/exceptions").status_code == 403
    public_text = str(client.get("/promotion-policies").json()) + str(client.get("/audit-events", params={"limit": 200}).json())
    assert ids["dataset"] not in public_text and "threshold" not in public_text and "task_success" not in public_text
    body = {"target_version_id": version["id"], "dataset_version_id": ids["dataset"], "suite_version_id": ids["suite"]}
    for i in range(2): assert post(client, "/evaluation-runs", body, key=f"extra-{i}").status_code == 202
    assert post(client, "/evaluation-runs", body, key="extra-0").status_code == 202
    denied = post(client, "/evaluation-runs", body, key="fourth")
    assert denied.status_code == 429 and denied.json()["detail"] == "CERTIFICATION_UNAVAILABLE"


def test_review_veto_cannot_be_bypassed_by_legacy_override(client, factory, version):
    candidate(client, factory, version)
    req = request(client, version, "UAT_READY")
    review(client, req, outcome="REJECTED"); review(client, req); assess(client, req)
    assert decide(client, req, override_reason="Try to bypass veto").status_code == 409


def test_soft_exception_is_scoped_expires_and_does_not_rewrite_failure(client, factory, version, monkeypatch):
    candidate(client, factory, version, failed=True, exceptions=True)
    req = request(client, version, "UAT_READY"); review(client, req); a = assess(client, req)
    assert a["status"] == "FAIL" and decide(client, req).status_code == 409
    expiry = promotion.utcnow() + timedelta(minutes=10)
    response = post(client, "/promotion-exceptions", {"assessment_id": a["id"], "gate_ids": ["quality:success"], "reason": "Time bounded risk", "expires_at": expiry.isoformat()})
    assert response.status_code == 201, response.text
    with factory() as db: assert db.get(PolicyEvaluation, a["id"]).outcome == "FAIL"
    monkeypatch.setattr(promotion, "utcnow", lambda: expiry + timedelta(seconds=1))
    assert decide(client, req).status_code == 409
    monkeypatch.undo()
    assert decide(client, req).status_code == 200


def test_hard_missing_evidence_cannot_receive_exception(client, factory, version):
    candidate(client, factory, version, missing=True, exceptions=True)
    req = request(client, version, "UAT_READY"); review(client, req); a = assess(client, req)
    assert a["status"] == "INCOMPLETE"
    assert post(client, "/promotion-exceptions", {"assessment_id": a["id"], "gate_ids": ["quality:evidence"], "reason": "No evidence", "expires_at": (promotion.utcnow()+timedelta(minutes=1)).isoformat()}).status_code == 409


def test_certificate_expiry_and_revocation_block_staging(client, factory, version, monkeypatch):
    candidate(client, factory, version); advance(client, version, ["UAT_READY", "CERTIFIED"])
    cert = client.get(f"/versions/{version['id']}/certificates").json()[0]
    monkeypatch.setattr(promotion, "utcnow", lambda: datetime.fromisoformat(cert["expires_at"]) + timedelta(seconds=1))
    assert client.get(f"/versions/{version['id']}/certificates").json()[0]["status"] == "EXPIRED"
    monkeypatch.undo()
    assert post(client, f"/certificates/{cert['id']}/revoke", {"reason": "Operational withdrawal"}).status_code == 200
    req = request(client, version, "STAGING"); review(client, req); assess(client, req)
    assert decide(client, req).json()["detail"] == "VALID_CERTIFICATE_REQUIRED"


def test_postgres_approvers_issue_one_certificate(client, factory, version):
    if factory.kw["bind"].dialect.name != "postgresql": pytest.skip("PostgreSQL row-lock proof")
    candidate(client, factory, version); advance(client, version, ["UAT_READY"])
    req = request(client, version, "CERTIFIED"); review(client, req); assess(client, req)
    barrier = Barrier(2)
    def approve(_):
        barrier.wait(10)
        try:
            with factory.begin() as db: domain.decide(db, req["id"], "APPROVED", "Independent approval", Principal("reviewer"))
            return "approved"
        except DomainError: return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool: assert sorted(pool.map(approve, range(2))) == ["approved", "conflict"]
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(CertificationRecord)) == 1
        assert db.get(AgentVersion, version["id"]).state == "CERTIFIED"


def test_postgres_repair_is_locked_against_final_approval(client, factory, version):
    if factory.kw["bind"].dialect.name != "postgresql": pytest.skip("PostgreSQL row-lock proof")
    ids = candidate(client, factory, version)
    req = request(client, version, "UAT_READY"); review(client, req); assess(client, req)
    entered, release = Event(), Event()
    def repair():
        with factory.begin() as db:
            run = domain.get(db, EvaluationRun, ids["run"])
            EvaluationWorker(factory)._aggregate(db, run)
            entered.set(); assert release.wait(10)
    def approve():
        with factory.begin() as db:
            try: domain.decide(db, req["id"], "APPROVED", "Race", Principal("reviewer"))
            except DomainError as exc: return exc.message
        return "approved"
    with ThreadPoolExecutor(max_workers=2) as pool:
        repairing = pool.submit(repair); assert entered.wait(10)
        approving = pool.submit(approve)
        release.set(); repairing.result(timeout=10)
        assert approving.result(timeout=10) == "ASSESSMENT_STALE"


def test_postgres_hidden_attempt_limits_are_atomic_across_identities(client, factory, version):
    if factory.kw["bind"].dialect.name != "postgresql": pytest.skip("PostgreSQL atomic reservation proof")
    ids = candidate(client, factory, version, hidden=True)
    post(client, "/role-assignments", {"subject": "other", "role": "SUPER_ADMIN"})
    barrier = Barrier(4)
    def launch(index):
        barrier.wait(10)
        try:
            with factory.begin() as db:
                evaluation_domain.submit_run(db, Principal("reviewer" if index % 2 else "other"), version["id"], ids["dataset"], ids["suite"], f"race-{index}")
            return "accepted"
        except DomainError as exc: return exc.message
    with ThreadPoolExecutor(max_workers=4) as pool: results = list(pool.map(launch, range(4)))
    assert results.count("accepted") == 2 and results.count("CERTIFICATION_UNAVAILABLE") == 2
    with factory() as db: assert db.scalar(select(func.count()).select_from(CertificationAttempt)) == 3


def test_explicit_demo_seed_is_repeatable_and_certifies_successful_examples(client, factory):
    from services.studio_api.seed_promotion import seed
    first = seed(factory)
    with factory() as db:
        counts = {model: db.scalar(select(func.count()).select_from(model))
                  for model in (AgentVersion, EvaluationRun, CertificationRecord, PolicyEvaluation)}
        for scenario in ("passing", "hidden"):
            assert db.get(AgentVersion, first[scenario]["version_id"]).state == "PRODUCTION"
        assert db.get(PolicyEvaluation, first["missing"]["assessment_id"]).outcome == "INCOMPLETE"
        assert db.get(PolicyEvaluation, first["failed"]["assessment_id"]).outcome == "FAIL"
    second = seed(factory)
    assert {key: value["version_id"] for key, value in first.items()} == {
        key: value["version_id"] for key, value in second.items()}
    with factory() as db:
        for model, count in counts.items():
            assert db.scalar(select(func.count()).select_from(model)) == count
