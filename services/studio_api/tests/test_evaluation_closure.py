from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from threading import Event, Lock
from types import SimpleNamespace
import time

import pytest
from sqlalchemy import func, select

from services.studio_api import evaluation_domain as evaluation
from services.studio_api.evaluation_adapters import AdapterFailure, EvaluatorOutcome, ExecutionResult
from services.studio_api.evaluation_runtime import (InMemoryRateLimitCoordinator, PostgresDatasetCaseSource,
                                                    Quota, RunMaterializer, StaticQuotaProvider)
from services.studio_api.evaluation_worker import DatabaseJobDispatcher, EvaluationReconciler, EvaluationWorker
from services.studio_api.models import (CaseExecution, EvaluationExecutionGrant, EvaluationResult, EvaluationRun,
                                        QualityObservation, RunMetric)
from .test_evaluation import assets, freeze, grant_evaluator, submit_run
from .test_rbac import headers


class RecordingLimiter(InMemoryRateLimitCoordinator):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.reserve_calls, self.release_calls = [], []

    def reserve(self, scopes, estimated_tokens, priority="evaluation"):
        result = super().reserve(scopes, estimated_tokens, priority)
        self.reserve_calls.append((tuple(scopes), result))
        return result

    def release(self, reservation_id, actual_tokens=None):
        self.release_calls.append((reservation_id, actual_tokens))
        super().release(reservation_id, actual_tokens)


@pytest.mark.parametrize("category", ["TIMEOUT", "AUTHENTICATION_FAILURE", "INVALID_OUTPUT",
                                      "INFRASTRUCTURE_FAILURE", "RATE_LIMIT", "UNEXPECTED", "MALFORMED_RESULT"])
def test_physical_boundary_releases_each_admission_on_failure(category):
    now = datetime.now(timezone.utc)
    work = SimpleNamespace(run_id="run", case_id="case", case_execution_id="execution",
                           run_deadline=now + timedelta(seconds=30),
                           grant_deadline=now + timedelta(seconds=30))
    limiter = RecordingLimiter()
    worker = EvaluationWorker(None, rate_limits=limiter)
    def fail(context):
        if category == "MALFORMED_RESULT": return object()
        if category == "UNEXPECTED": raise RuntimeError("unexpected adapter error")
        raise AdapterFailure(category, "provider failed", False, 1)
    try:
        with pytest.raises((AdapterFailure, RuntimeError)) as failure:
            worker._provider_call(work, {}, "judge", "EVALUATOR:test", 10, 5, 60,
                                  fail, lambda outcome: 0)
        if category == "MALFORMED_RESULT":
            assert failure.value.category == "INVALID_OUTPUT"
    finally:
        worker.call_pool.shutdown(wait=True)
    expected = 2 if category == "AUTHENTICATION_FAILURE" else 1
    assert len(limiter.reserve_calls) == len(limiter.release_calls) == expected
    assert len({reservation for reservation, usage in limiter.release_calls}) == expected
    assert all(state["inflight"] == 0 for state in limiter.state.values())


def _provider_suite(client, suffix, configuration=None):
    _, dataset, _, _ = assets(client, suffix=f"-{suffix}-dataset")
    token = headers("evaluator")
    definition = client.post("/evaluators", headers=token, json={"name": f"judge-{suffix}"}).json()
    evaluator = client.post(f"/evaluators/{definition['id']}/versions", headers=token, json={
        "metric_key": "judge_quality", "family": "LLM_JUDGE", "requires_reference": True,
        "adapter_key": "fake.provider_judge.v1", "configuration": configuration or {
            "provider": "judge-provider", "account": "judge-account", "region": "test",
            "model": f"judge-{suffix}", "tenant": "studio"}}).json()
    suite = client.post("/evaluation-suites", headers=token, json={"name": f"judge-suite-{suffix}"}).json()
    suite_version = client.post(f"/evaluation-suites/{suite['id']}/versions", headers=token,
                                json={"evaluator_version_ids": [evaluator["id"]]}).json()
    return dataset, suite_version, evaluator


def _large_suite(client, suffix, count):
    grant_evaluator(client); token = headers("evaluator")
    dataset = client.post("/evaluation-datasets", headers=token, json={
        "name": f"closure-{suffix}", "purpose": "REGRESSION", "visibility": "VISIBLE"}).json()
    dataset_version = client.post(f"/evaluation-datasets/{dataset['id']}/versions", headers=token).json()
    cases = [{"case_key": f"case-{i}", "input": {"fixture_output": i}, "reference": {"expected": i}}
             for i in range(count)]
    assert client.post(f"/dataset-versions/{dataset_version['id']}/cases", headers=token,
                       json={"cases": cases}).status_code == 201
    dataset_version = client.post(f"/dataset-versions/{dataset_version['id']}/publish", headers=token).json()
    definition = client.post("/evaluators", headers=token, json={"name": f"closure-eval-{suffix}"}).json()
    evaluator = client.post(f"/evaluators/{definition['id']}/versions", headers=token, json={
        "metric_key": "quality", "family": "DETERMINISTIC", "requires_reference": True,
        "adapter_key": "deterministic.exact_output.v1"}).json()
    suite = client.post("/evaluation-suites", headers=token, json={"name": f"closure-suite-{suffix}"}).json()
    suite_version = client.post(f"/evaluation-suites/{suite['id']}/versions", headers=token,
                                json={"evaluator_version_ids": [evaluator["id"]]}).json()
    return dataset_version, suite_version, evaluator


def test_authentication_refresh_has_distinct_physical_admissions(client, factory, version):
    _, dataset, _, suite = assets(client, suffix="-physical-auth"); freeze(client, version)
    run = submit_run(client, version["id"], dataset, suite, key="physical-auth").json()
    seen = []

    class RefreshingTarget:
        failed = False
        def invoke(self, target, case_input, context):
            seen.append(context)
            if not self.failed:
                self.failed = True
                raise AdapterFailure("AUTHENTICATION_FAILURE", "expired", True)
            return ExecutionResult(output=case_input["fixture_output"], correlation_id=context["correlation_id"])

    limiter = RecordingLimiter()
    assert EvaluationWorker(factory, invokers={"fake.agent_version.v1": RefreshingTarget()},
                            rate_limits=limiter).process_one("physical-auth")
    assert len(limiter.reserve_calls) == len(limiter.release_calls) == 2
    assert len({item[0] for item in limiter.release_calls}) == 2
    assert seen[0]["logical_invocation_id"] == seen[1]["logical_invocation_id"]
    assert seen[0]["physical_attempt_id"] != seen[1]["physical_attempt_id"]
    parent = limiter.reserve_calls[0][0][0]
    assert limiter.state[parent]["requests"] == 2 and limiter.state[parent]["inflight"] == 0
    with factory() as db: assert db.get(EvaluationRun, run["id"]).completed_cases == 1


def test_denied_auth_refresh_admission_delays_without_second_call(client, factory, version):
    _, dataset, _, suite = assets(client, suffix="-denied-refresh"); freeze(client, version)
    run = submit_run(client, version["id"], dataset, suite, key="denied-refresh").json()
    calls = []

    class ExpiredTarget:
        def invoke(self, target, case_input, context):
            calls.append(context)
            raise AdapterFailure("AUTHENTICATION_FAILURE", "expired", True)

    quota = StaticQuotaProvider(Quota(rpm=1, tpm=1000, concurrent=10, utilization=1,
                                      production_reserved_share=0))
    limiter = RecordingLimiter(quota)
    assert EvaluationWorker(factory, invokers={"fake.agent_version.v1": ExpiredTarget()},
                            rate_limits=limiter).process_one("denied-refresh")
    assert len(limiter.reserve_calls) == 2 and len(limiter.release_calls) == 1 and len(calls) == 1
    assert all(state["inflight"] == 0 for state in limiter.state.values())
    with factory() as db:
        case = db.scalar(select(CaseExecution).where(CaseExecution.run_id == run["id"]).order_by(CaseExecution.ordinal))
        assert case.state == "PENDING" and case.not_before is not None


def test_provider_evaluator_gets_full_envelope_and_own_admission(client, factory, version):
    dataset, suite, evaluator = _provider_suite(client, "envelope"); freeze(client, version)
    run = submit_run(client, version["id"], dataset, suite, key="judge-envelope").json()
    contexts = []

    class Judge:
        provider_backed = True
        def evaluate(self, execution, reference, configuration, context=None):
            contexts.append(context)
            return EvaluatorOutcome(1, True, {}, 4, 1)

    limiter = RecordingLimiter()
    worker = EvaluationWorker(factory, evaluators={"fake.provider_judge.v1": Judge()}, rate_limits=limiter)
    assert worker.process_one("judge-envelope")
    assert len(limiter.reserve_calls) == len(limiter.release_calls) == 2  # target + judge
    context = contexts[0]
    assert context["absolute_deadline"] and context["cancellation_event"]
    assert context["logical_invocation_id"] and context["physical_attempt_id"] == context["correlation_id"]
    assert context["credential"] and set(context["credential_metadata"]) == {"source", "version", "expires_at"}
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(EvaluationResult).join(CaseExecution).where(
            CaseExecution.run_id == run["id"], EvaluationResult.evaluator_version_id == evaluator["id"])) == 1


def test_empty_judge_configuration_and_zero_usage_keep_separate_accounting(client, factory, version):
    dataset, suite, _ = _provider_suite(client, "zero-usage"); freeze(client, version)
    submit_run(client, version["id"], dataset, suite, key="zero-usage")
    worker = EvaluationWorker(factory)
    work = worker.dispatcher.claim("zero-usage")
    assert worker._quota_scope(work, {}, "judge-resource")[3] == "judge-resource"
    limiter = RecordingLimiter(); worker.rate_limits = limiter
    result = worker._provider_call(work, {}, "judge-resource", "EVALUATOR:test", 10, 5, 60,
                                  lambda context: EvaluatorOutcome(1, True, {}, 0, 0),
                                  lambda outcome: outcome.input_tokens + outcome.output_tokens)
    assert result.passed
    assert limiter.release_calls[0][1] == 0
    assert all(state["tokens"] == 0 and state["inflight"] == 0 for state in limiter.state.values())


def test_noncooperative_pool_bounds_calls_and_fences_queued_work(client, factory, version):
    _, dataset, _, suite = assets(client, suffix="-pool-closure"); freeze(client, version)
    submit_run(client, version["id"], dataset, suite, key="pool-closure")
    worker = EvaluationWorker(factory)
    work = worker.dispatcher.claim("pool-closure")
    worker.call_pool.shutdown()
    worker.call_pool = ThreadPoolExecutor(max_workers=2)
    release, entered = Event(), Event()
    lock, calls = Lock(), []
    def ignores_cancellation(cancel_event, deadline):
        with lock:
            calls.append(deadline)
            if len(calls) == 2: entered.set()
        release.wait(10)
        return EvaluatorOutcome(1, True, {})
    try:
        with ThreadPoolExecutor(max_workers=3) as callers:
            first = [callers.submit(worker._bounded_call, work, ignores_cancellation, 1, 60)
                     for _ in range(2)]
            assert entered.wait(5)
            queued = callers.submit(worker._bounded_call, work, ignores_cancellation, .1, 60)
            for future in [queued, *first]:
                with pytest.raises(AdapterFailure) as failure: future.result(timeout=5)
                assert failure.value.category == "TIMEOUT" and not failure.value.retryable
    finally:
        release.set(); worker.call_pool.shutdown(wait=True)
    assert len(calls) == 2


def test_judge_revocation_just_before_return_does_not_publish_result(client, factory, version):
    dataset, suite, _ = _provider_suite(client, "return-revocation"); freeze(client, version)
    run = submit_run(client, version["id"], dataset, suite, key="return-revocation").json()
    class RevokingJudge:
        provider_backed = True
        def evaluate(self, execution, reference, configuration, context=None):
            assert client.post(f"/evaluation-runs/{run['id']}/execution-grant/revoke",
                               headers=headers("admin"), json={"name": "stop"}).status_code == 200
            return EvaluatorOutcome(1, True, {})
    limiter = RecordingLimiter()
    assert EvaluationWorker(factory, evaluators={"fake.provider_judge.v1": RevokingJudge()},
                            rate_limits=limiter).process_one("return-revocation")
    assert len(limiter.release_calls) == 2
    with factory() as db:
        assert not db.scalar(select(EvaluationResult.id).join(CaseExecution).where(
            CaseExecution.run_id == run["id"]))


def test_evaluator_throttle_is_scoped_to_its_provider_model(client, factory, version):
    config = {"provider": "judge-provider", "account": "judge-account", "region": "test",
              "model": "throttled-judge", "tenant": "studio", "simulate_failure": {
                  "category": "RATE_LIMIT", "retryable": True, "retry_after_seconds": 1}}
    dataset, suite, _ = _provider_suite(client, "throttle", config); freeze(client, version)
    run = submit_run(client, version["id"], dataset, suite, key="judge-throttle").json()
    limiter = RecordingLimiter()
    assert EvaluationWorker(factory, rate_limits=limiter).process_one("judge-throttle")
    target_parent = limiter.reserve_calls[0][0][0]
    judge_parent = limiter.reserve_calls[1][0][0]
    assert target_parent != judge_parent
    assert limiter.state[target_parent]["factor"] == 1
    assert limiter.state[judge_parent]["factor"] < 1
    assert all(state["inflight"] == 0 for state in limiter.state.values())
    with factory() as db: assert db.get(EvaluationRun, run["id"]).state == "RUNNING"


def test_cooperative_fake_judge_timeout_is_fenced(client, factory, version):
    config = {"provider": "judge", "model": "slow", "cooperative_delay_seconds": 2}
    dataset, suite, _ = _provider_suite(client, "timeout", config); freeze(client, version)
    policy = {**evaluation.DEFAULT_POLICY, "evaluator_timeout_seconds": 1, "max_evaluator_retries": 0}
    run = submit_run(client, version["id"], dataset, suite, key="judge-timeout", policy=policy).json()
    assert EvaluationWorker(factory).process_one("judge-timeout")
    with factory() as db:
        case = db.scalar(select(CaseExecution).where(CaseExecution.run_id == run["id"]).order_by(CaseExecution.ordinal))
        assert case.state == "TERMINAL_FAILURE" and case.error_category in {"TIMEOUT", "CANCELLED"}
        assert not db.scalar(select(EvaluationResult.id).where(EvaluationResult.case_execution_id == case.id))


def test_provider_judge_revocation_and_noncooperative_late_result_are_fenced(client, factory, version):
    dataset, suite, _ = _provider_suite(client, "revoked"); freeze(client, version)
    revoked_run = submit_run(client, version["id"], dataset, suite, key="judge-revoked").json()
    entered = Event()

    class BlockingJudge:
        provider_backed = True
        def evaluate(self, execution, reference, configuration, context=None):
            entered.set(); context["cancellation_event"].wait(5)
            raise AdapterFailure("CANCELLED", "judge stopped", False)

    worker = EvaluationWorker(factory, evaluators={"fake.provider_judge.v1": BlockingJudge()})
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(worker.process_one, "judge-revoked", 1)
        assert entered.wait(5)
        assert client.post(f"/evaluation-runs/{revoked_run['id']}/execution-grant/revoke",
                           headers=headers("admin"), json={"name": "stop"}).status_code == 200
        future.result(timeout=5)
    with factory() as db:
        assert db.get(EvaluationRun, revoked_run["id"]).state == "CANCELLED"
        assert not db.scalar(select(EvaluationResult.id).join(CaseExecution).where(
            CaseExecution.run_id == revoked_run["id"]))

    late_run = submit_run(client, version["id"], dataset, suite, key="judge-late",
                          policy={**evaluation.DEFAULT_POLICY, "evaluator_timeout_seconds": 1,
                                  "max_evaluator_retries": 0}).json()
    class LateJudge:
        provider_backed = True
        def evaluate(self, execution, reference, configuration, context=None):
            time.sleep(2)
            return EvaluatorOutcome(1, True, {})
    late_worker = EvaluationWorker(factory, evaluators={"fake.provider_judge.v1": LateJudge()})
    assert late_worker.call_pool._max_workers == 32
    assert late_worker.process_one("judge-late")
    time.sleep(1)
    with factory() as db:
        case = db.scalar(select(CaseExecution).where(CaseExecution.run_id == late_run["id"]).order_by(CaseExecution.ordinal))
        assert case.state == "TERMINAL_FAILURE"
        assert not db.scalar(select(EvaluationResult.id).where(EvaluationResult.case_execution_id == case.id))


def test_scheduler_skips_saturated_and_revoked_older_runs(client, factory, version):
    if factory.kw["bind"].dialect.name != "postgresql": pytest.skip("Requires PostgreSQL")
    _, dataset, _, suite = assets(client, suffix="-runnable-runs"); freeze(client, version)
    policy = {**evaluation.DEFAULT_POLICY, "max_concurrency": 1, "materialization_batch_size": 100}
    runs = [submit_run(client, version["id"], dataset, suite, key=f"runnable-{i}", policy=policy).json()
            for i in range(3)]
    materializer = RunMaterializer(factory)
    for _ in runs: assert materializer.materialize_one()
    now = datetime.now(timezone.utc)
    with factory.begin() as db:
        for offset, item in enumerate(runs):
            db.get(EvaluationRun, item["id"]).last_dispatched_at = now + timedelta(seconds=offset)
    # The oldest run is now saturated by a live claim.
    first = DatabaseJobDispatcher(factory).claim("saturate", 60)
    assert first.run_id == runs[0]["id"]
    # The next-oldest run has lost execution authority.
    with factory.begin() as db:
        # Keep the saturated run oldest even though its claim advanced fairness.
        db.get(EvaluationRun, runs[0]["id"]).last_dispatched_at = now - timedelta(minutes=2)
        grant = db.scalar(select(EvaluationExecutionGrant).where(
            EvaluationExecutionGrant.run_id == runs[1]["id"]))
        grant.revoked_at = now; grant.revoked_by = "test"; grant.revocation_reason = "adversarial"
    class CountingDispatcher(DatabaseJobDispatcher):
        attempts = 0
        def _claim_once(self, worker_id, lease_seconds):
            self.attempts += 1
            return super()._claim_once(worker_id, lease_seconds)
    dispatcher = CountingDispatcher(factory)
    claim = dispatcher.claim("runnable", 60)
    assert dispatcher.attempts == 1
    assert claim.run_id == runs[2]["id"]


def test_reconciliation_finds_expired_lease_beyond_healthy_front_page(client, factory, version):
    dataset, suite, _ = _large_suite(client, "repair-tail", 250); freeze(client, version)
    run = submit_run(client, version["id"], dataset, suite, key="repair-tail",
                     policy={**evaluation.DEFAULT_POLICY, "materialization_batch_size": 500}).json()
    assert RunMaterializer(factory).materialize_one()
    now = datetime.now(timezone.utc)
    with factory.begin() as db:
        stored = db.get(EvaluationRun, run["id"]); stored.state = "RUNNING"; stored.next_reconcile_at = now
        tail = db.scalar(select(CaseExecution).where(CaseExecution.run_id == run["id"]).order_by(
            CaseExecution.ordinal.desc()).limit(1))
        tail.state = "RUNNING"; tail.lease_owner = "lost-worker"; tail.fencing_token = "lost-fence"
        tail.lease_expires_at = now - timedelta(seconds=1)
    assert EvaluationReconciler(factory).reconcile_one()
    with factory() as db:
        cases = db.scalars(select(CaseExecution).where(CaseExecution.run_id == run["id"]).order_by(
            CaseExecution.ordinal)).all()
        assert all(case.state == "PENDING" for case in cases)
        assert cases[-1].lease_owner is None and cases[-1].fencing_token is None


@pytest.mark.parametrize("prior_state", ["RUNNING", "COMPLETED"])
def test_reconciliation_backfills_multiple_batches_before_exact_aggregation(client, factory, version, prior_state):
    dataset, suite, evaluator = _large_suite(client, "accounting-backfill", 250); freeze(client, version)
    run = submit_run(client, version["id"], dataset, suite, key="accounting-backfill",
                     policy={**evaluation.DEFAULT_POLICY, "materialization_batch_size": 500}).json()
    assert RunMaterializer(factory).materialize_one()
    now = datetime.now(timezone.utc)
    with factory.begin() as db:
        stored = db.get(EvaluationRun, run["id"]); stored.state = prior_state; stored.next_reconcile_at = now
        cases = db.scalars(select(CaseExecution).where(CaseExecution.run_id == run["id"])).all()
        for case in cases:
            case.state = "COMPLETED"; case.completed_at = now
            case.execution_snapshot = {"output": case.ordinal, "latency_ms": 2,
                "input_tokens": 3, "output_tokens": 1, "model_calls": 1, "tool_calls": 0,
                "estimated_cost": "0.01", "currency": "USD", "correlation_id": None, "artifacts": []}
            db.add(EvaluationResult(case_execution_id=case.id, evaluator_version_id=evaluator["id"],
                metric_key="quality", score=1, passed=True, details={}, visibility="VISIBLE",
                provenance={"run_id": run["id"]}))
        # Stale evidence must be removed, rather than combined with repaired evidence.
        db.add(RunMetric(run_id=run["id"], metric_key="stale", value=-1, sample_count=1,
                         aggregation="MEAN", provenance={}))
        db.add(QualityObservation(run_id=run["id"], target_version_id=stored.target_version_id,
            dataset_version_id=stored.dataset_version_id, suite_version_id=stored.suite_version_id,
            metric_key="stale", value=-1, sample_count=1, provenance={}))
    assert EvaluationReconciler(factory, clock=lambda: now).reconcile_one()
    with factory() as db:
        stored = db.get(EvaluationRun, run["id"])
        assert stored.state == prior_state and stored.completed_cases == 200
        assert not db.scalar(select(RunMetric.id).where(RunMetric.run_id == run["id"]))
        assert not db.scalar(select(QualityObservation.id).where(QualityObservation.run_id == run["id"]))
    assert EvaluationReconciler(factory, clock=lambda: now).reconcile_one()
    with factory() as db:
        stored = db.get(EvaluationRun, run["id"])
        assert stored.state == "COMPLETED"
        assert (stored.completed_cases, stored.input_tokens, stored.output_tokens) == (250, 750, 250)
        metrics = {item.metric_key: item for item in db.scalars(select(RunMetric).where(
            RunMetric.run_id == run["id"]))}
        observations = {item.metric_key: item for item in db.scalars(select(QualityObservation).where(
            QualityObservation.run_id == run["id"]))}
        assert "stale" not in metrics and "stale" not in observations
        assert metrics["quality"].sample_count == observations["quality"].sample_count == 250
        assert metrics["tokens.input"].value == 750 and metrics["cost.estimated"].decimal_value == Decimal("2.50000000")
    # A later repair pass must preserve exact counters and unique observations.
    assert EvaluationReconciler(factory, clock=lambda: now + timedelta(seconds=31)).reconcile_one()
    with factory() as db:
        assert db.get(EvaluationRun, run["id"]).completed_cases == 250
        assert db.scalar(select(func.count()).select_from(QualityObservation).where(
            QualityObservation.run_id == run["id"])) == len(observations)


def test_closure_migration_matches_metadata(factory):
    from alembic import command
    from alembic.config import Config
    config = Config("alembic.ini")
    with factory.kw["bind"].begin() as connection:
        config.attributes["connection"] = connection
        command.check(config)


def test_postgres_materializer_lease_takeover_fences_stale_owner(client, factory, version):
    if factory.kw["bind"].dialect.name != "postgresql": pytest.skip("Requires PostgreSQL")
    dataset, suite, _ = _large_suite(client, "lease-takeover", 7); freeze(client, version)
    run = submit_run(client, version["id"], dataset, suite, key="lease-takeover",
                     policy={**evaluation.DEFAULT_POLICY, "materialization_batch_size": 2}).json()
    clock = [datetime.now(timezone.utc)]
    entered, release = Event(), Event()
    delegate = PostgresDatasetCaseSource(factory)

    class BlockingSource:
        def page(self, dataset_version_id, token, limit):
            entered.set(); release.wait(10)
            return delegate.page(dataset_version_id, token, limit)

    owner_a = RunMaterializer(factory, BlockingSource(), clock=lambda: clock[0], lease_seconds=1)
    owner_b = RunMaterializer(factory, delegate, clock=lambda: clock[0], lease_seconds=1)
    with ThreadPoolExecutor(max_workers=1) as pool:
        stale = pool.submit(owner_a.materialize_one)
        assert entered.wait(10)
        clock[0] += timedelta(seconds=2)
        assert owner_b.materialize_one()
        with factory() as db:
            stored = db.get(EvaluationRun, run["id"])
            assert stored.state == "MATERIALIZING" and stored.materialized_cases == 2
            assert stored.materialization_fence == 2
        release.set(); assert stale.result(timeout=10)
    # Continue with fresh materializers to cover takeover, paging and restart.
    while RunMaterializer(factory, delegate, clock=lambda: clock[0], lease_seconds=1).materialize_one():
        with factory() as db:
            if db.get(EvaluationRun, run["id"]).state == "QUEUED": break
    with factory() as db:
        stored = db.get(EvaluationRun, run["id"])
        assert stored.state == "QUEUED" and stored.materialized_cases == stored.total_cases == 7
        assert db.scalar(select(func.count()).select_from(CaseExecution).where(
            CaseExecution.run_id == run["id"])) == 7
