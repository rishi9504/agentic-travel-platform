from datetime import datetime, timedelta, timezone
from decimal import Decimal
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event, Lock
import time

import pytest

from sqlalchemy import event, func, select

from services.studio_api import evaluation_domain as evaluation
from services.studio_api.evaluation_adapters import AdapterFailure, ExecutionResult, evaluator_adapter
from services.studio_api.evaluation_runtime import (InMemoryRateLimitCoordinator, PostgresDatasetCaseSource,
                                                    Quota, RotatingFakeCredentialProvider, RunMaterializer)
from services.studio_api.evaluation_worker import DatabaseJobDispatcher, EvaluationWorker
from services.studio_api.models import CaseExecution, EvaluationResult, EvaluationRun
from .test_evaluation import assets, freeze, grant_evaluator, submit_run
from .test_rbac import headers


class ScopedQuotas:
    def __init__(self, values, fallback=None):
        self.values, self.fallback = values, fallback or Quota(rpm=1000, tpm=10000, concurrent=1000,
                                                               utilization=1, production_reserved_share=0)

    def quota(self, scope):
        return self.values.get(scope, self.values.get(scope[0], self.fallback))


def quota(rpm=1000, tpm=10000, concurrent=1000, reserved=0):
    return Quota(rpm=rpm, tpm=tpm, concurrent=concurrent, utilization=1,
                 production_reserved_share=reserved)


def scope(run_id, tenant="tenant", model="model"):
    return ("provider", "account", "region", model, tenant, run_id)


def test_two_runs_and_tenants_share_parent_quota_with_leaf_limits():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    parent = ("provider", "provider", "account", "region", "model")
    tenant_a = ("tenant", "provider", "account", "region", "model", "a")
    provider = ScopedQuotas({parent: quota(rpm=2), tenant_a: quota(rpm=1)})
    limiter = InMemoryRateLimitCoordinator(provider, lambda: now)

    first = limiter.reserve(limiter.hierarchy(scope("run-a", "a")), 1)
    assert first.admitted
    limiter.release(first.reservation_id, 1)
    assert limiter.reserve(limiter.hierarchy(scope("run-b", "a")), 1).reason == "RPM"
    second = limiter.reserve(limiter.hierarchy(scope("run-c", "b")), 1)
    assert second.admitted
    limiter.release(second.reservation_id, 1)
    assert limiter.reserve(limiter.hierarchy(scope("run-d", "b")), 1).reason == "RPM"


def test_token_reconciliation_and_failed_child_reservation_rollback():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    parent = ("provider", "provider", "account", "region", "model")
    tenant = ("tenant", "provider", "account", "region", "model", "tenant")
    limiter = InMemoryRateLimitCoordinator(ScopedQuotas({parent: quota(tpm=100), tenant: quota(tpm=10)}), lambda: now)
    rejected = limiter.reserve(limiter.hierarchy(scope("run")), 20)
    assert rejected.reason == "TPM"
    assert limiter.state[parent]["requests"] == limiter.state[parent]["tokens"] == limiter.state[parent]["inflight"] == 0

    limiter = InMemoryRateLimitCoordinator(ScopedQuotas({parent: quota(tpm=100)}), lambda: now)
    admitted = limiter.reserve(limiter.hierarchy(scope("run")), 40)
    limiter.release(admitted.reservation_id, 70)
    assert limiter.state[parent]["tokens"] == 70 and limiter.state[parent]["inflight"] == 0
    assert limiter.reserve(limiter.hierarchy(scope("other")), 31).reason == "TPM"


def test_throttle_changes_admission_recovers_gradually_and_is_model_scoped():
    clock = [datetime(2026, 1, 1, tzinfo=timezone.utc)]
    limiter = InMemoryRateLimitCoordinator(ScopedQuotas({"provider": quota(rpm=4)}), lambda: clock[0], stable_window_seconds=10)
    model_a = limiter.hierarchy(scope("a", model="a")); model_b = limiter.hierarchy(scope("b", model="b"))
    for _ in range(3):
        item = limiter.reserve(model_a, 1); assert item.admitted; limiter.release(item.reservation_id, 1)
    limiter.throttle(model_a[0], 2)
    assert limiter.reserve(model_a, 1).reason == "RPM"
    other = limiter.reserve(model_b, 1); assert other.admitted; limiter.release(other.reservation_id, 1)
    factor = limiter.state[model_a[0]]["factor"]
    clock[0] += timedelta(seconds=11); limiter.stable_success(model_a[0])
    assert factor < limiter.state[model_a[0]]["factor"] < 1


def test_evaluation_cannot_consume_production_reserved_capacity():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    limiter = InMemoryRateLimitCoordinator(ScopedQuotas({"provider": quota(rpm=10, reserved=.2)}), lambda: now)
    paths = limiter.hierarchy(scope("run"))
    for _ in range(8):
        item = limiter.reserve(paths, 1); assert item.admitted; limiter.release(item.reservation_id, 1)
    assert limiter.reserve(paths, 1).reason == "RPM"
    for _ in range(2):
        item = limiter.reserve(paths, 1, priority="production"); assert item.admitted; limiter.release(item.reservation_id, 1)


@pytest.mark.parametrize("category", ["TIMEOUT", "AUTHENTICATION_FAILURE", "INVALID_OUTPUT", "INFRASTRUCTURE_FAILURE", "RATE_LIMIT"])
def test_every_failure_release_is_idempotent(category):
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    limiter = InMemoryRateLimitCoordinator(ScopedQuotas({"provider": quota(concurrent=1)}), lambda: now)
    paths = limiter.hierarchy(scope(category))
    reservation = limiter.reserve(paths, 1)
    assert reservation.admitted
    limiter.release(reservation.reservation_id)
    limiter.release(reservation.reservation_id)
    assert all(limiter.state[item]["inflight"] == 0 for item in paths)


def _large_assets(client, suffix, count):
    grant_evaluator(client); token = headers("evaluator")
    dataset = client.post("/evaluation-datasets", headers=token, json={
        "name": f"large-{suffix}", "purpose": "REGRESSION", "visibility": "VISIBLE"}).json()
    dv = client.post(f"/evaluation-datasets/{dataset['id']}/versions", headers=token).json()
    cases = [{"case_key": f"case-{i}", "input": {"fixture_output": i}, "reference": {"expected": i}}
             for i in range(count)]
    assert client.post(f"/dataset-versions/{dv['id']}/cases", headers=token, json={"cases": cases}).status_code == 201
    dv = client.post(f"/dataset-versions/{dv['id']}/publish", headers=token).json()
    definition = client.post("/evaluators", headers=token, json={"name": f"eval-{suffix}"}).json()
    ev = client.post(f"/evaluators/{definition['id']}/versions", headers=token, json={
        "metric_key": "quality", "family": "DETERMINISTIC", "requires_reference": True,
        "adapter_key": "deterministic.exact_output.v1"}).json()
    suite = client.post("/evaluation-suites", headers=token, json={"name": f"suite-{suffix}"}).json()
    sv = client.post(f"/evaluation-suites/{suite['id']}/versions", headers=token,
                     json={"evaluator_version_ids": [ev["id"]]}).json()
    return dv, sv


def test_run_first_scheduler_bypasses_more_than_old_scan_window(client, factory, version):
    large_dv, large_sv = _large_assets(client, "first", 125)
    _, small_dv, _, small_sv = assets(client, suffix="-second")
    freeze(client, version)
    policy = {**evaluation.DEFAULT_POLICY, "max_concurrency": 1, "materialization_batch_size": 1000}
    first = submit_run(client, version["id"], large_dv, large_sv, key="large", policy=policy).json()
    second = submit_run(client, version["id"], small_dv, small_sv, key="small", policy=policy).json()
    dispatcher = DatabaseJobDispatcher(factory)
    assert dispatcher.claim("one").run_id == first["id"]
    assert dispatcher.claim("two").run_id == second["id"]


def test_incremental_accounting_matches_terminal_cases(client, factory, version):
    _, dv, _, sv = assets(client, suffix="-accounting"); freeze(client, version)
    run = submit_run(client, version["id"], dv, sv, key="accounting").json()
    assert EvaluationWorker(factory).drain() == 2
    with factory() as db:
        stored = db.get(EvaluationRun, run["id"])
        assert (stored.completed_cases, stored.failed_cases, stored.cancelled_cases) == (2, 0, 0)
        assert (stored.input_tokens, stored.output_tokens, stored.estimated_cost) == (20, 5, Decimal("0.03000000"))
        assert db.scalar(select(func.count()).select_from(CaseExecution).where(
            CaseExecution.run_id == run["id"], CaseExecution.accounting_applied.is_(True))) == 2


@pytest.mark.parametrize("size", [20, 180, 500])
def test_substantial_run_completion_has_bounded_statement_count(client, factory, version, size):
    dv, sv = _large_assets(client, "bounded-accounting", size); freeze(client, version)
    policy = {**evaluation.DEFAULT_POLICY, "materialization_batch_size": 500}
    run = submit_run(client, version["id"], dv, sv, key="bounded-accounting", policy=policy).json()
    assert RunMaterializer(factory).materialize_one()
    work = DatabaseJobDispatcher(factory).claim("bounded")
    execution = ExecutionResult(output=work.case_input["fixture_output"])
    outcomes = [(item, evaluator_adapter(item["adapter_key"]).evaluate(
        execution, work.reference, item["configuration"])) for item in work.evaluators]
    statements = []
    bind = factory.kw["bind"]
    def record(_connection, _cursor, statement, _parameters, _context, _many):
        statements.append(statement)
    event.listen(bind, "before_cursor_execute", record)
    try:
        assert EvaluationWorker(factory)._finalize_success(work, execution, outcomes)
    finally:
        event.remove(bind, "before_cursor_execute", record)
    with factory() as db:
        stored = db.get(EvaluationRun, run["id"])
        assert stored.completed_cases == 1 and stored.state == "RUNNING"
    # A non-final completion uses only transactional counters. It does not count or
    # scan the remaining case rows at any of the tested dataset sizes.
    normalized = [statement.lower().replace("\n", " ") for statement in statements]
    assert not any("count(" in statement and "case_executions" in statement for statement in normalized)
    # Reject any broad read, not just COUNT: normal completion may access a case
    # only through its primary key, independently of the materialized run size.
    case_reads = [sql for sql in normalized if sql.lstrip().startswith("select") and
                  "from case_executions" in sql]
    assert case_reads and all("where case_executions.id =" in sql for sql in case_reads)
    assert len(statements) < 20


def test_effective_run_deadline_cancels_active_call_and_fences_evidence(client, factory, version):
    _, dv, _, sv = assets(client, suffix="-deadline"); freeze(client, version)
    run = submit_run(client, version["id"], dv, sv, key="deadline").json()
    clock = [datetime.now(timezone.utc)]
    with factory.begin() as db:
        stored = db.get(EvaluationRun, run["id"])
        stored.deadline_at = clock[0] + timedelta(milliseconds=500)
    class DeadlineTarget:
        def invoke(self, target, case_input, context):
            clock[0] += timedelta(seconds=1)
            assert context["cancellation_event"].wait(5)
            raise AdapterFailure("CANCELLED", "transport stopped at deadline", False)
    worker = EvaluationWorker(factory, clock=lambda: clock[0],
                              invokers={"fake.agent_version.v1": DeadlineTarget()})
    assert worker.process_one("deadline-worker")
    with factory() as db:
        case = db.scalar(select(CaseExecution).where(CaseExecution.run_id == run["id"]).order_by(CaseExecution.ordinal))
        assert case.state == "TERMINAL_FAILURE" and case.error_category == "DEADLINE_EXCEEDED"
        assert case.execution_snapshot is None


def test_revocation_during_call_cooperatively_stops_and_cancels_run(client, factory, version):
    _, dv, _, sv = assets(client, suffix="-active-revoke"); freeze(client, version)
    run = submit_run(client, version["id"], dv, sv, key="active-revoke").json()
    entered = Event()

    class BlockingTarget:
        def invoke(self, target, case_input, context):
            entered.set()
            context["cancellation_event"].wait(5)
            raise AdapterFailure("CANCELLED", "transport stopped", False)

    worker = EvaluationWorker(factory, invokers={"fake.agent_version.v1": BlockingTarget()})
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(worker.process_one, "revoked-worker", 1)
        assert entered.wait(5)
        assert client.post(f"/evaluation-runs/{run['id']}/execution-grant/revoke",
                           headers=headers("admin"), json={"name": "stop"}).status_code == 200
        future.result(timeout=5)
    with factory() as db:
        stored = db.get(EvaluationRun, run["id"])
        assert stored.state == "CANCELLED"
        assert db.scalar(select(func.count()).select_from(EvaluationResult).join(CaseExecution).where(
            CaseExecution.run_id == run["id"])) == 0


def test_noncooperative_transport_is_bounded_and_late_result_is_discarded(client, factory, version):
    _, dv, _, sv = assets(client, suffix="-late-call"); freeze(client, version)
    run = submit_run(client, version["id"], dv, sv, key="late-call").json()
    clock = [datetime.now(timezone.utc)]
    with factory.begin() as db:
        db.get(EvaluationRun, run["id"]).deadline_at = clock[0] + timedelta(milliseconds=500)

    class NonCooperativeTarget:
        def invoke(self, target, case_input, context):
            clock[0] += timedelta(seconds=1)
            time.sleep(1)
            return ExecutionResult(output=case_input["fixture_output"])

    worker = EvaluationWorker(factory, clock=lambda: clock[0],
                              invokers={"fake.agent_version.v1": NonCooperativeTarget()})
    assert worker.call_pool._max_workers == 32
    assert worker.process_one("late-worker")
    time.sleep(.4)
    with factory() as db:
        case = db.scalar(select(CaseExecution).where(CaseExecution.run_id == run["id"]).order_by(CaseExecution.ordinal))
        assert case.state == "TERMINAL_FAILURE" and case.execution_snapshot is None
        assert db.scalar(select(func.count()).select_from(EvaluationResult).where(
            EvaluationResult.case_execution_id == case.id)) == 0


def test_due_reconciliation_does_not_let_old_healthy_run_starve_repairs(client, factory, version):
    _, dv, _, sv = assets(client, suffix="-reconcile"); freeze(client, version)
    runs = [submit_run(client, version["id"], dv, sv, key=f"reconcile-{i}").json() for i in range(3)]
    materializer = RunMaterializer(factory)
    for _ in runs: assert materializer.materialize_one()
    dispatcher = DatabaseJobDispatcher(factory); assert dispatcher.claim("healthy", 60).run_id == runs[0]["id"]
    with factory.begin() as db:
        for item in runs[1:]:
            run = db.get(EvaluationRun, item["id"])
            run.state = "CANCELLING"; run.cancellation_requested = True
            run.next_reconcile_at = datetime.now(timezone.utc)
    from services.studio_api.evaluation_worker import EvaluationReconciler
    reconciler = EvaluationReconciler(factory)
    for _ in range(3): reconciler.reconcile_one()
    with factory() as db:
        assert all(db.get(EvaluationRun, item["id"]).state == "CANCELLED" for item in runs[1:])


def test_auth_refresh_reuses_logical_id_and_never_persists_secret(client, factory, version):
    _, dv, _, sv = assets(client, suffix="-rotation"); freeze(client, version)
    policy = {**evaluation.DEFAULT_POLICY, "materialization_batch_size": 1}
    run = submit_run(client, version["id"], dv, sv, key="rotation", policy=policy).json()
    seen = []
    clock = [datetime.now(timezone.utc)]
    credentials = RotatingFakeCredentialProvider(lambda: clock[0], lifetime_seconds=10, skew_seconds=2)

    class RotatingTarget:
        failed = False
        def invoke(self, target, case_input, context):
            seen.append((context["logical_invocation_id"], context["credential"]))
            if not self.failed:
                self.failed = True
                raise AdapterFailure("AUTHENTICATION_FAILURE", "credential expired", True)
            clock[0] += timedelta(seconds=9)
            return ExecutionResult(output=case_input["fixture_output"], correlation_id=context["correlation_id"])

    target = RotatingTarget()
    first_worker = EvaluationWorker(factory, invokers={"fake.agent_version.v1": target}, credentials=credentials)
    assert first_worker.process_one("before-restart") is False  # first materialization batch only
    second_worker = EvaluationWorker(factory, invokers={"fake.agent_version.v1": target}, credentials=credentials)
    assert second_worker.process_one("after-restart")
    third_worker = EvaluationWorker(factory, invokers={"fake.agent_version.v1": target}, credentials=credentials)
    assert third_worker.drain("second-restart") == 1
    assert seen[0][0] == seen[1][0] and seen[0][1] != seen[1][1]
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(EvaluationResult).join(CaseExecution).where(
            CaseExecution.run_id == run["id"])) == 2
        rows = db.execute(select(CaseExecution.execution_snapshot).where(CaseExecution.run_id == run["id"])).all()
        rendered = str(rows)
        assert all(secret not in rendered for _, secret in seen)
    assert all(secret not in str(client.get(f"/evaluation-runs/{run['id']}/cases").json()) for _, secret in seen)


def test_postgres_materialization_claim_is_single_owner_and_exact(client, factory, version):
    if factory.kw["bind"].dialect.name != "postgresql": pytest.skip("Requires PostgreSQL")
    dv, sv = _large_assets(client, "materialize-race", 7); freeze(client, version)
    policy = {**evaluation.DEFAULT_POLICY, "materialization_batch_size": 2}
    run = submit_run(client, version["id"], dv, sv, key="materialize-race", policy=policy).json()
    entered, release, lock, observed = Event(), Event(), Lock(), []
    delegate = PostgresDatasetCaseSource(factory)

    class BlockingSource:
        def page(self, dataset_version_id, token, limit):
            with lock: observed.append(token)
            if len(observed) == 1:
                entered.set(); release.wait(10)
            return delegate.page(dataset_version_id, token, limit)

    first = RunMaterializer(factory, BlockingSource())
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = pool.submit(first.materialize_one)
        assert entered.wait(10)
        contender = pool.submit(RunMaterializer(factory, BlockingSource()).materialize_one)
        time.sleep(.05); release.set()
        assert pending.result(timeout=10)
        assert contender.result(timeout=10) is False
    materializer = RunMaterializer(factory)
    while materializer.materialize_one():
        with factory() as db:
            if db.get(EvaluationRun, run["id"]).state == "QUEUED": break
    with factory() as db:
        stored = db.get(EvaluationRun, run["id"])
        assert stored.state == "QUEUED" and stored.materialized_cases == 7
        assert db.scalar(select(func.count()).select_from(CaseExecution).where(CaseExecution.run_id == run["id"])) == 7
        assert stored.materialization_token and stored.materialization_cursor == 7
    assert observed == [None]


def test_postgres_concurrent_run_first_dispatchers_claim_distinct_work(client, factory, version):
    if factory.kw["bind"].dialect.name != "postgresql": pytest.skip("Requires PostgreSQL")
    first_dv, first_sv = _large_assets(client, "dispatch-a", 105)
    _, second_dv, _, second_sv = assets(client, suffix="-dispatch-b"); freeze(client, version)
    policy = {**evaluation.DEFAULT_POLICY, "max_concurrency": 1, "materialization_batch_size": 1000}
    runs = [submit_run(client, version["id"], first_dv, first_sv, key="dispatch-a", policy=policy).json(),
            submit_run(client, version["id"], second_dv, second_sv, key="dispatch-b", policy=policy).json()]
    RunMaterializer(factory).materialize_one(); RunMaterializer(factory).materialize_one()
    barrier = Barrier(2)
    def claim(name):
        barrier.wait(10)
        return DatabaseJobDispatcher(factory).claim(name)
    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = list(pool.map(claim, ["dispatcher-a", "dispatcher-b"]))
    assert all(claims) and {item.run_id for item in claims} == {item["id"] for item in runs}
