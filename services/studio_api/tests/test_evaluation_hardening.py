from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from services.studio_api import evaluation_domain as evaluation
from services.studio_api.artifacts import LocalArtifactStore
from services.studio_api.evaluation_adapters import AdapterFailure, ExecutionResult
from services.studio_api.evaluation_runtime import (
    InMemoryRateLimitCoordinator, Quota, RotatingFakeCredentialProvider, RunMaterializer, StaticQuotaProvider,
)
from services.studio_api.evaluation_worker import DatabaseJobDispatcher, EvaluationReconciler, EvaluationWorker
from services.studio_api.models import CaseExecution, EvaluationArtifact, EvaluationCase, EvaluationExecutionGrant, EvaluationRun
from .test_evaluation import assets, freeze, submit_run
from .test_rbac import headers


def test_submission_fingerprint_rejects_key_reuse_for_different_behavior(client, version):
    _, first, _, suite = assets(client)
    _, second, _, _ = assets(client, suffix="-second")
    freeze(client, version)
    assert submit_run(client, version["id"], first, suite, key="same-key").status_code == 202
    response = submit_run(client, version["id"], second, suite, key="same-key")
    assert response.status_code == 409 and "Idempotency key" in response.json()["detail"]


def test_materialization_is_bounded_resumable_and_idempotent(client, factory, version):
    _, dataset, _, suite = assets(client); freeze(client, version)
    policy = {**evaluation.DEFAULT_POLICY, "materialization_batch_size": 1}
    run = submit_run(client, version["id"], dataset, suite, policy=policy, key="paged").json()
    materializer = RunMaterializer(factory)
    assert materializer.materialize_one()
    with factory() as db:
        current = db.get(EvaluationRun, run["id"])
        assert current.state == "MATERIALIZING" and current.materialized_cases == 1
        assert db.scalar(select(func.count()).select_from(CaseExecution).where(CaseExecution.run_id == run["id"])) == 1
    assert materializer.materialize_one()
    with factory() as db:
        current = db.get(EvaluationRun, run["id"])
        assert current.state == "QUEUED" and current.materialized_cases == 2
        assert db.scalar(select(func.count()).select_from(CaseExecution).where(CaseExecution.run_id == run["id"])) == 2


def test_heartbeat_is_fenced_and_renews_lease(client, factory, version):
    _, dataset, _, suite = assets(client); freeze(client, version)
    submit_run(client, version["id"], dataset, suite)
    with factory() as db:
        deadline = db.scalar(select(EvaluationExecutionGrant.deadline_at)).replace(tzinfo=timezone.utc)
    clock = [deadline - timedelta(minutes=10)]
    dispatcher = DatabaseJobDispatcher(factory, lambda: clock[0]); work = dispatcher.claim("worker", 5)
    worker = EvaluationWorker(factory, dispatcher=dispatcher, clock=lambda: clock[0])
    clock[0] += timedelta(seconds=3)
    assert worker.heartbeat(work, 5)
    with factory() as db: assert db.get(CaseExecution, work.case_execution_id).lease_expires_at.replace(tzinfo=timezone.utc) == clock[0] + timedelta(seconds=5)
    assert not worker.heartbeat(work.__class__(**{**work.__dict__, "fencing_token": "stale"}), 5)


def test_retry_backoff_releases_work_until_not_before(client, factory, version):
    _, dataset, _, suite = assets(client); freeze(client, version)
    policy = {**evaluation.DEFAULT_POLICY, "backoff_seconds": 10, "max_backoff_seconds": 10}
    run = submit_run(client, version["id"], dataset, suite, key="delayed", policy=policy).json()
    with factory() as db: deadline = db.get(EvaluationRun, run["id"]).deadline_at.replace(tzinfo=timezone.utc)
    clock = [deadline - timedelta(minutes=10)]
    dispatcher = DatabaseJobDispatcher(factory, lambda: clock[0]); work = dispatcher.claim("worker")
    worker = EvaluationWorker(factory, dispatcher=dispatcher, clock=lambda: clock[0])
    assert worker._finalize_failure(work, AdapterFailure("RATE_LIMIT", "slow", True))
    early = dispatcher.claim("too-early")
    assert early is not None and early.case_execution_id != work.case_execution_id
    clock[0] += timedelta(seconds=11)
    assert dispatcher.claim("eligible").case_execution_id == work.case_execution_id


def test_revoked_durable_grant_cancels_without_browser_session(client, factory, version):
    _, dataset, _, suite = assets(client); freeze(client, version)
    run = submit_run(client, version["id"], dataset, suite, key="logout-survives").json()
    with factory() as db:
        grant = db.scalar(select(EvaluationExecutionGrant).where(EvaluationExecutionGrant.run_id == run["id"]))
        assert grant.issuer == "builder" and grant.service_principal == "evaluation-worker"
    response = client.post(f"/evaluation-runs/{run['id']}/execution-grant/revoke", headers=headers("admin"), json={"name": "incident", "description": "operator stop"})
    assert response.status_code == 200
    EvaluationReconciler(factory).reconcile_one()
    assert client.get(f"/evaluation-runs/{run['id']}").json()["state"] == "CANCELLED"


def test_missing_required_reference_is_input_failure(client, factory, version):
    _, dataset, _, suite = assets(client); freeze(client, version)
    with factory.begin() as db:
        case = db.scalar(select(EvaluationCase).where(EvaluationCase.dataset_version_id == dataset["id"]))
        case.reference = None
    run = submit_run(client, version["id"], dataset, suite, key="missing-reference").json()
    EvaluationWorker(factory).drain()
    detail = client.get(f"/evaluation-runs/{run['id']}/cases").json()
    assert any(item["error_category"] == "INVALID_OUTPUT" for item in detail)


def test_unsupported_aggregation_and_run_evaluator_are_rejected(client):
    token = headers("evaluator")
    # Establish evaluator authority through the existing helper.
    assets(client)
    evaluator = client.post("/evaluators", headers=token, json={"name": "unsupported-run-evaluator"}).json()
    bad = client.post(f"/evaluators/{evaluator['id']}/versions", headers=token, json={
        "metric_key": "aggregate", "family": "RUN_AGGREGATE", "adapter_key": "deterministic.exact_output.v1"})
    assert bad.status_code == 422


def test_short_lived_credentials_rotate_without_persistence():
    clock = [datetime(2026, 1, 1, tzinfo=timezone.utc)]
    provider = RotatingFakeCredentialProvider(lambda: clock[0], lifetime_seconds=10, skew_seconds=2)
    first = provider.get("target"); clock[0] += timedelta(seconds=9); second = provider.get("target")
    assert first.secret != second.secret and second.version == "2"


def test_quota_admission_covers_rpm_tpm_concurrency_and_reconciliation():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    quota = StaticQuotaProvider(Quota(rpm=4, tpm=100, concurrent=1, utilization=1, production_reserved_share=0))
    limiter = InMemoryRateLimitCoordinator(quota, lambda: now); scope = ("fake", "account", "region", "model", "tenant", "run")
    assert limiter.reserve(scope, 40).admitted
    assert limiter.reserve(scope, 1).reason == "CONCURRENCY"
    limiter.reconcile(scope, 40, 90)
    assert limiter.reserve(scope, 20).reason == "TPM"


def test_execution_artifacts_are_stored_with_verified_metadata(client, factory, version, tmp_path):
    _, dataset, _, suite = assets(client); freeze(client, version)
    run = submit_run(client, version["id"], dataset, suite, key="artifact").json()
    class ArtifactTarget:
        def invoke(self, target, case_input, context):
            return ExecutionResult(output=case_input["fixture_output"], artifacts=[{"kind": "TRACE", "media_type": "application/json", "content": "{}"}])
    store = LocalArtifactStore(tmp_path / "artifacts")
    EvaluationWorker(factory, invokers={"fake.agent_version.v1": ArtifactTarget()}, artifact_store=store).drain()
    with factory() as db:
        items = db.scalars(select(EvaluationArtifact).where(EvaluationArtifact.run_id == run["id"])).all()
        assert len(items) == 2 and all(store.get(item.store_key) == b"{}" for item in items)
