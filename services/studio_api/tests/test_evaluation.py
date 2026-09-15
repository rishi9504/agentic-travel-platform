from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from services.studio_api import evaluation_domain as evaluation
from services.studio_api.artifacts import LocalArtifactStore
from services.studio_api.evaluation_adapters import AdapterFailure, EvaluatorOutcome, ExecutionResult, evaluator_adapter
from services.studio_api.evaluation_worker import DatabaseJobDispatcher, EvaluationWorker
from services.studio_api.models import (
    AgentVersion, CaseExecution, EvaluationResult, EvaluationRun, QualityObservation, RunMetric,
)
from .test_api import submit
from .test_rbac import headers


def grant_evaluator(client):
    response = client.post("/role-assignments", headers=headers("admin"), json={"subject": "evaluator", "role": "EVALUATOR"})
    assert response.status_code in {201, 409}


def assets(client, *, hidden=False, suffix=""):
    grant_evaluator(client)
    token = headers("evaluator")
    visibility = "HIDDEN" if hidden else "VISIBLE"
    purpose = "CERTIFICATION" if hidden else "REGRESSION"
    dataset = client.post("/evaluation-datasets", headers=token, json={"name": f"travel-cases{suffix}", "description": "Deterministic cases", "purpose": purpose, "visibility": visibility}).json()
    dv = client.post(f"/evaluation-datasets/{dataset['id']}/versions", headers=token).json()
    cases = [
        {"case_key": "capital", "input": {"fixture_output": {"answer": "Paris"}, "latency_ms": 10, "input_tokens": 8, "output_tokens": 2, "estimated_cost": "0.01"}, "reference": {"expected": {"answer": "Paris"}}, "metadata": {"topic": "city"}},
        {"case_key": "route", "input": {"fixture_output": {"answer": "Rome"}, "latency_ms": 30, "input_tokens": 12, "output_tokens": 3, "estimated_cost": "0.02"}, "reference": {"expected": {"answer": "Rome"}}, "metadata": {"topic": "route"}},
    ]
    assert client.post(f"/dataset-versions/{dv['id']}/cases", headers=token, json={"cases": cases}).status_code == 201
    dv = client.post(f"/dataset-versions/{dv['id']}/publish", headers=token).json()
    definition = client.post("/evaluators", headers=token, json={"name": f"exact-output{suffix}", "description": "Exact fixture output"}).json()
    ev = client.post(f"/evaluators/{definition['id']}/versions", headers=token, json={"metric_key": "task_success", "family": "DETERMINISTIC", "configuration": {}, "requires_reference": True, "visibility": visibility, "severity": "CRITICAL", "adapter_key": "deterministic.exact_output.v1"}).json()
    suite = client.post("/evaluation-suites", headers=token, json={"name": f"travel-suite{suffix}", "description": "Deterministic suite"}).json()
    sv = client.post(f"/evaluation-suites/{suite['id']}/versions", headers=token, json={"evaluator_version_ids": [ev['id']], "aggregation": {"method": "mean", "missing": "exclude_and_report"}}).json()
    return dataset, dv, ev, sv


def freeze(client, version):
    assert submit(client, version).status_code == 201
    return client.get(f"/versions/{version['id']}").json()


def submit_run(client, version_id, dv, sv, key="experiment-1", token="owner", baseline=None, policy=None):
    body = {"target_version_id": version_id, "dataset_version_id": dv["id"], "suite_version_id": sv["id"]}
    if baseline: body["baseline_run_id"] = baseline
    if policy: body["execution_policy"] = policy
    return client.post("/evaluation-runs", headers={**headers(token), "Idempotency-Key": key}, json=body)


def test_dataset_hash_order_and_version_immutability(client):
    dataset, dv, ev, sv = assets(client)
    token = headers("evaluator")
    assert len(dv["content_hash"]) == 64 and dv["case_count"] == 2
    cases = client.get(f"/dataset-versions/{dv['id']}/cases", headers=token).json()
    expected = evaluation.canonical_hash([{"key": c["case_key"], "ordinal": c["ordinal"], "input": c["input"], "reference": c["reference"], "metadata": c["case_metadata"]} for c in cases])
    assert dv["content_hash"] == expected
    assert client.post(f"/dataset-versions/{dv['id']}/cases", headers=token, json={"cases": [{"case_key": "late", "input": {}}]}).status_code == 409
    assert len(ev["content_hash"]) == 64 and len(sv["content_hash"]) == 64
    newer = client.post(f"/evaluation-datasets/{dataset['id']}/versions", headers=token).json()
    assert newer["number"] == 2 and newer["status"] == "DRAFT"


def test_exact_immutable_run_executes_asynchronously_and_preserves_lifecycle(client, factory, version):
    _, dv, _, sv = assets(client)
    assert submit_run(client, version["id"], dv, sv).status_code == 409
    frozen = freeze(client, version)
    response = submit_run(client, version["id"], dv, sv)
    assert response.status_code == 202 and response.json()["state"] == "MATERIALIZING"
    run_id = response.json()["id"]
    assert submit_run(client, version["id"], dv, sv).json()["id"] == run_id
    assert EvaluationWorker(factory).drain() == 2
    run = client.get(f"/evaluation-runs/{run_id}").json()
    metrics = {m["metric_key"]: m for m in run["metrics"]}
    assert run["state"] == "COMPLETED" and run["completed_cases"] == 2
    assert metrics["task_success"]["value"] == 1 and metrics["task_success"]["sample_count"] == 2
    assert metrics["latency.avg_ms"]["value"] == 20 and metrics["latency.p95_ms"]["value"] == 30
    assert metrics["tokens.input"]["value"] == 20 and metrics["cost.estimated"]["value"] == .03
    cases = client.get(f"/evaluation-runs/{run_id}/cases").json()
    assert len(cases) == 2 and all(c["results"][0]["provenance"]["target_version_id"] == version["id"] for c in cases)
    assert client.get(f"/versions/{version['id']}").json()["state"] == frozen["state"]
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(QualityObservation).where(QualityObservation.run_id == run_id)) == len(run["metrics"])


def test_hidden_assets_and_case_evidence_never_cross_builder_boundary(client, factory, version):
    dataset, dv, _, sv = assets(client, hidden=True, suffix="-hidden")
    freeze(client, version)
    run = submit_run(client, version["id"], dv, sv, token="evaluator", key="cert-1").json()
    EvaluationWorker(factory).drain()
    visible_datasets = client.get("/evaluation-datasets").json()
    assert dataset["id"] not in {item["id"] for item in visible_datasets}
    assert all(item["name"] != "exact-output-hidden" for item in client.get("/evaluators").json())
    assert all(item["name"] != "travel-suite-hidden" for item in client.get("/evaluation-suites").json())
    assert client.get(f"/evaluation-datasets/{dataset['id']}").status_code == 404
    owner_summary = client.get(f"/evaluation-runs/{run['id']}").json()
    assert owner_summary["certification_summary"] == "RESTRICTED" and owner_summary["metrics"] == []
    assert "dataset_version_id" not in owner_summary and "total_cases" not in owner_summary
    assert client.get(f"/evaluation-runs/{run['id']}/cases").status_code == 403
    evaluator_detail = client.get(f"/evaluation-runs/{run['id']}/cases", headers=headers("evaluator"))
    assert evaluator_detail.status_code == 200 and evaluator_detail.json()[0]["reference"]


def test_local_artifact_store_uses_opaque_hash_verified_keys(tmp_path):
    store = LocalArtifactStore(tmp_path / "evidence")
    content = b'{"trace":"deterministic"}'
    stored = store.put(content)
    assert stored.key.endswith(".artifact") and stored.size_bytes == len(content)
    assert len(stored.content_hash) == 64 and store.get(stored.key) == content
    with pytest.raises(ValueError, match="Invalid artifact key"):
        store.get("../hidden-case.json")


def test_baseline_compatibility_and_metric_deltas(client, factory, version):
    _, dv, _, sv = assets(client)
    _, other_dv, _, other_sv = assets(client, suffix="-other")
    freeze(client, version)
    baseline = submit_run(client, version["id"], dv, sv, key="base").json(); EvaluationWorker(factory).drain()
    candidate = submit_run(client, version["id"], dv, sv, key="candidate", baseline=baseline["id"]).json(); EvaluationWorker(factory).drain()
    detail = client.get(f"/evaluation-runs/{candidate['id']}").json()
    assert any(item["metric_key"] == "task_success" and item["delta"] == 0 for item in detail["comparison"])
    assert submit_run(client, version["id"], other_dv, other_sv, key="bad-base", baseline=baseline["id"]).status_code == 409


def test_target_failure_retries_are_bounded_and_partial_denominator_is_explicit(client, factory, version):
    grant_evaluator(client); token = headers("evaluator")
    dataset = client.post("/evaluation-datasets", headers=token, json={"name": "failures", "purpose": "REGRESSION", "visibility": "VISIBLE"}).json()
    dv = client.post(f"/evaluation-datasets/{dataset['id']}/versions", headers=token).json()
    cases = [{"case_key": "ok", "input": {"fixture_output": "ok"}, "reference": {"expected": "ok"}}, {"case_key": "broken", "input": {"simulate_failure": {"category": "RATE_LIMIT", "retryable": True}}, "reference": {"expected": "never"}}]
    client.post(f"/dataset-versions/{dv['id']}/cases", headers=token, json={"cases": cases}); dv = client.post(f"/dataset-versions/{dv['id']}/publish", headers=token).json()
    definition = client.post("/evaluators", headers=token, json={"name": "failure-eval"}).json()
    ev = client.post(f"/evaluators/{definition['id']}/versions", headers=token, json={"metric_key": "task_success", "family": "DETERMINISTIC", "requires_reference": True, "adapter_key": "deterministic.exact_output.v1"}).json()
    suite = client.post("/evaluation-suites", headers=token, json={"name": "failure-suite"}).json()
    sv = client.post(f"/evaluation-suites/{suite['id']}/versions", headers=token, json={"evaluator_version_ids": [ev['id']]}).json()
    freeze(client, version)
    policy = {**evaluation.DEFAULT_POLICY, "max_target_retries": 1}
    run = submit_run(client, version["id"], dv, sv, policy=policy).json()
    EvaluationWorker(factory).drain()
    detail = client.get(f"/evaluation-runs/{run['id']}").json(); metric = next(m for m in detail["metrics"] if m["metric_key"] == "task_success")
    assert detail["state"] == "PARTIAL" and detail["completed_cases"] == 1 and detail["failed_cases"] == 1
    assert metric["value"] == 1 and metric["sample_count"] == 1
    cases = client.get(f"/evaluation-runs/{run['id']}/cases").json(); broken = next(c for c in cases if c["case_key"] == "broken")
    assert broken["error_category"] == "RATE_LIMIT" and len(broken["attempts"]) == 2
    with factory() as db: assert db.scalar(select(func.count()).select_from(QualityObservation).where(QualityObservation.run_id == run["id"])) == 0


def test_cancellation_and_stale_worker_fencing(client, factory, version):
    _, dv, _, sv = assets(client); freeze(client, version)
    run = submit_run(client, version["id"], dv, sv).json()
    claim = DatabaseJobDispatcher(factory).claim("slow", 60)
    assert claim
    assert client.post(f"/evaluation-runs/{run['id']}/cancel", headers=headers("admin")).status_code == 200
    execution = ExecutionResult(output={"answer": "Paris"})
    worker = EvaluationWorker(factory)
    assert worker._finalize_success(claim, execution, []) is False
    final = client.get(f"/evaluation-runs/{run['id']}").json()
    assert final["state"] == "CANCELLED"
    with factory() as db: assert db.scalar(select(func.count()).select_from(EvaluationResult)) == 0


def test_state_machines_refuse_terminal_mutation():
    run = EvaluationRun(state="COMPLETED")
    case = CaseExecution(state="COMPLETED")
    with pytest.raises(Exception, match="Invalid evaluation run transition"): evaluation.transition_run(run, "RUNNING")
    with pytest.raises(Exception, match="Invalid case execution transition"): evaluation.transition_case(case, "PENDING")


def test_evaluator_retry_reuses_target_output_and_delivery_is_idempotent(client, factory, version):
    _, dv, _, sv = assets(client); freeze(client, version)
    run = submit_run(client, version["id"], dv, sv).json()
    class CountingTarget:
        calls = 0
        def invoke(self, target, case_input, context):
            self.calls += 1
            return ExecutionResult(output=case_input["fixture_output"], correlation_id=context["correlation_id"])
    class FailsOnce:
        calls = 0
        def evaluate(self, execution, reference, configuration):
            self.calls += 1
            if self.calls == 1: raise AdapterFailure("EVALUATOR_FAILURE", "judge unavailable", True)
            passed = execution.output == reference["expected"]
            return EvaluatorOutcome(float(passed), passed, {})
    target, judge = CountingTarget(), FailsOnce()
    worker = EvaluationWorker(factory, invokers={"fake.agent_version.v1": target}, evaluators={"deterministic.exact_output.v1": judge})
    assert worker.drain() == 3
    assert target.calls == 2  # two cases; the evaluator retry did not reinvoke the first target
    detail = client.get(f"/evaluation-runs/{run['id']}/cases").json()
    assert sum(len(case["results"]) for case in detail) == 2
    assert sum(len(case["attempts"]) for case in detail) == 3


def test_concurrency_limit_lease_recovery_and_stale_fencing(client, factory, version):
    _, dv, _, sv = assets(client); freeze(client, version)
    policy = {**evaluation.DEFAULT_POLICY, "max_concurrency": 1}
    run = submit_run(client, version["id"], dv, sv, policy=policy).json()
    clock = [datetime(2026, 1, 1, tzinfo=timezone.utc)]
    dispatcher = DatabaseJobDispatcher(factory, lambda: clock[0])
    old = dispatcher.claim("old", lease_seconds=5)
    assert old and dispatcher.claim("blocked", lease_seconds=5) is None
    clock[0] += timedelta(seconds=6)
    new = dispatcher.claim("new", lease_seconds=5)
    assert new and new.case_execution_id == old.case_execution_id and new.fencing_token != old.fencing_token
    execution = ExecutionResult(output=new.case_input["fixture_output"])
    outcomes = [(item, evaluator_adapter(item["adapter_key"]).evaluate(execution, new.reference, item["configuration"])) for item in new.evaluators]
    worker = EvaluationWorker(factory, clock=lambda: clock[0])
    assert worker._finalize_success(old, execution, outcomes) is False
    assert worker._finalize_success(new, execution, outcomes) is True
    assert worker._finalize_success(new, execution, outcomes) is False
    assert dispatcher.claim("next", lease_seconds=5).case_execution_id != new.case_execution_id
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(EvaluationResult)) == 1
