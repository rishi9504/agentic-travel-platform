"""PostgreSQL/local dispatcher and restart-safe deterministic evaluation worker."""
import argparse
import math
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol
from uuid import uuid4

from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError

from . import domain
from .authorization import Principal
from .database import session_factory
from .evaluation_adapters import AdapterFailure, EvaluationTargetRef, ExecutionResult, evaluator_adapter, target_invoker
from .evaluation_domain import transition_case, transition_run
from .models import (
    CaseExecution, EvaluationCase, EvaluationResult, EvaluationRun, EvaluationSuiteVersion,
    EvaluatorVersion, ExecutionAttempt, QualityObservation, RunMetric, SuiteEvaluator,
)


@dataclass(frozen=True)
class ClaimedWork:
    run_id: str
    case_execution_id: str
    case_id: str
    case_input: dict
    reference: dict | None
    target: EvaluationTargetRef
    evaluators: tuple[dict, ...]
    execution_policy: dict
    worker_id: str
    fencing_token: str
    attempt_id: str
    phase: str
    execution_snapshot: dict | None


class EvaluationJobDispatcher(Protocol):
    def claim(self, worker_id: str, lease_seconds: int = 60) -> ClaimedWork | None: ...


class DatabaseJobDispatcher:
    def __init__(self, factory, clock=lambda: datetime.now(timezone.utc)):
        self.factory, self.clock = factory, clock

    def claim(self, worker_id, lease_seconds=60):
        now = self.clock()
        with self.factory.begin() as db:
            eligible = or_(CaseExecution.state == "PENDING", CaseExecution.lease_expires_at < now)
            statement = (select(CaseExecution).join(EvaluationRun).where(
                eligible, EvaluationRun.state.in_(["QUEUED", "RUNNING"]), EvaluationRun.cancellation_requested.is_(False)
            ).order_by(EvaluationRun.created_at, CaseExecution.ordinal).limit(1))
            if db.bind.dialect.name == "postgresql":
                statement = statement.with_for_update(skip_locked=True, of=CaseExecution)
            candidates = db.scalars(statement).all()
            case = None
            for candidate in candidates:
                run = db.get(EvaluationRun, candidate.run_id, with_for_update=db.bind.dialect.name == "postgresql")
                active = db.scalar(select(func.count()).select_from(CaseExecution).where(
                    CaseExecution.run_id == run.id, CaseExecution.state.in_(["CLAIMED", "RUNNING"]),
                    or_(CaseExecution.lease_expires_at.is_(None), CaseExecution.lease_expires_at >= now),
                ))
                if active < run.execution_policy["max_concurrency"]:
                    case = candidate; break
            if case is None: return None
            run = db.get(EvaluationRun, case.run_id)
            if run.state == "QUEUED": transition_run(run, "RUNNING"); run.started_at = now
            if case.state in {"CLAIMED", "RUNNING"}:
                previous = db.scalar(select(ExecutionAttempt).where(ExecutionAttempt.case_execution_id == case.id,
                    ExecutionAttempt.fencing_token == case.fencing_token).order_by(ExecutionAttempt.number.desc()))
                if previous and previous.state == "RUNNING":
                    previous.state, previous.failure_category, previous.retryable, previous.error_message, previous.finished_at = "FAILED", "INFRASTRUCTURE_FAILURE", True, "Worker lease expired", now
                domain.audit(db, Principal("worker"), "evaluation.case.recovered", candidate,
                             agent_id=run.agent_id, classification=run.classification)
                case.state = "PENDING"
            transition_case(case, "CLAIMED")
            token = str(uuid4()); case.attempt_count += 1
            case.lease_owner, case.lease_expires_at, case.fencing_token = worker_id, now + timedelta(seconds=lease_seconds), token
            transition_case(case, "RUNNING")
            phase = "EVALUATOR" if case.execution_snapshot else "TARGET"
            attempt = ExecutionAttempt(case_execution_id=case.id, number=case.attempt_count, phase=phase, state="RUNNING", worker_id=worker_id, fencing_token=token)
            db.add(attempt); db.flush()
            source = db.get(EvaluationCase, case.case_id)
            links = db.scalars(select(SuiteEvaluator).where(SuiteEvaluator.suite_version_id == run.suite_version_id).order_by(SuiteEvaluator.ordinal)).all()
            completed = set(db.scalars(select(EvaluationResult.evaluator_version_id).where(
                EvaluationResult.case_execution_id == case.id
            )))
            evaluators = tuple(_evaluator_snapshot(db.get(EvaluatorVersion, link.evaluator_version_id))
                               for link in links if link.evaluator_version_id not in completed)
            target = EvaluationTargetRef(run.target_type, run.target_version_id, run.snapshot_hash,
                                         run.invocation_adapter_key, run.invocation_configuration)
            return ClaimedWork(run.id, case.id, source.id, source.input, source.reference, target, evaluators,
                               run.execution_policy, worker_id, token, attempt.id, phase, case.execution_snapshot)


def _evaluator_snapshot(obj):
    return {"id": obj.id, "metric_key": obj.metric_key, "configuration": obj.configuration,
            "visibility": obj.visibility, "adapter_key": obj.adapter_key, "content_hash": obj.content_hash}


class EvaluationWorker:
    def __init__(self, factory, dispatcher=None, invokers=None, evaluators=None, clock=lambda: datetime.now(timezone.utc)):
        self.factory, self.clock = factory, clock
        self.dispatcher = dispatcher or DatabaseJobDispatcher(factory, clock)
        self.invokers, self.evaluators = invokers or {}, evaluators or {}

    def process_one(self, worker_id="local-worker", lease_seconds=60):
        work = self.dispatcher.claim(worker_id, lease_seconds)
        if work is None: return False
        try:
            if work.execution_snapshot:
                execution = ExecutionResult(**work.execution_snapshot)
            else:
                invoker = self.invokers.get(work.target.invocation_adapter_key) or target_invoker(work.target.invocation_adapter_key)
                pool = ThreadPoolExecutor(max_workers=1)
                future = pool.submit(invoker.invoke, work.target, work.case_input, {"run_id": work.run_id, "case_execution_id": work.case_execution_id, "correlation_id": str(uuid4())})
                try:
                    execution = future.result(timeout=work.execution_policy["case_timeout_seconds"])
                except FutureTimeout as exc:
                    future.cancel()
                    raise AdapterFailure("TIMEOUT", "Target invocation exceeded the per-case timeout", True) from exc
                finally:
                    pool.shutdown(wait=False, cancel_futures=True)
                if not isinstance(execution, ExecutionResult): raise AdapterFailure("INVALID_OUTPUT", "Target adapter returned an invalid execution result")
                if not self._checkpoint_execution(work, execution): return False
        except AdapterFailure as exc:
            return self._finalize_failure(work, exc)
        except Exception:
            return self._finalize_failure(work, AdapterFailure("INFRASTRUCTURE_FAILURE", "Unexpected worker failure", True))
        try:
            for evaluator in work.evaluators:
                adapter = self.evaluators.get(evaluator["adapter_key"]) or evaluator_adapter(evaluator["adapter_key"])
                outcome = adapter.evaluate(execution, work.reference, evaluator["configuration"])
                if not self._checkpoint_result(work, evaluator, outcome, execution): return False
            return self._finalize_success(work, execution, [])
        except AdapterFailure as exc:
            return self._finalize_failure(work, exc, "EVALUATOR", execution)
        except Exception:
            return self._finalize_failure(work, AdapterFailure("EVALUATOR_FAILURE", "Unexpected evaluator failure", True), "EVALUATOR", execution)

    def _owned(self, db, work):
        return db.scalar(select(CaseExecution).where(CaseExecution.id == work.case_execution_id).with_for_update())

    def _checkpoint_execution(self, work, execution):
        with self.factory.begin() as db:
            case = self._owned(db, work)
            if not self._still_owned(case, work): return False
            case.execution_snapshot = execution.as_dict()
            return True

    def _checkpoint_result(self, work, evaluator, outcome, execution):
        with self.factory.begin() as db:
            case = self._owned(db, work)
            if not self._still_owned(case, work): return False
            if db.scalar(select(EvaluationResult.id).where(
                EvaluationResult.case_execution_id == case.id,
                EvaluationResult.evaluator_version_id == evaluator["id"],
            )):
                return True
            run = db.get(EvaluationRun, work.run_id)
            self._add_result(db, run, case, evaluator, outcome, execution)
            return True

    @staticmethod
    def _still_owned(case, work):
        return bool(case and case.fencing_token == work.fencing_token and
                    case.lease_owner == work.worker_id and case.state == "RUNNING")

    @staticmethod
    def _add_result(db, run, case, evaluator, outcome, execution):
        provenance = {"run_id": run.id, "target_version_id": run.target_version_id,
            "dataset_version_id": run.dataset_version_id, "suite_version_id": run.suite_version_id,
            "execution_policy_hash": run.snapshot_hash, "trace_id": execution.trace_id,
            "correlation_id": execution.correlation_id, "evaluator_version_id": evaluator["id"],
            "evaluator_content_hash": evaluator["content_hash"]}
        db.add(EvaluationResult(case_execution_id=case.id, evaluator_version_id=evaluator["id"],
            metric_key=evaluator["metric_key"], score=outcome.score, passed=outcome.passed,
            details=outcome.details, visibility=evaluator["visibility"], provenance=provenance))

    def _finalize_success(self, work, execution, outcomes):
        now = self.clock()
        with self.factory.begin() as db:
            case = self._owned(db, work); run = db.get(EvaluationRun, work.run_id)
            if not self._still_owned(case, work): return False
            attempt = db.get(ExecutionAttempt, work.attempt_id)
            if run.state == "CANCELLING":
                transition_case(case, "CANCELLED"); attempt.state, attempt.failure_category, attempt.finished_at = "CANCELLED", "CANCELLED", now
                self._finish_if_ready(db, run, now); return False
            case.execution_snapshot = execution.as_dict()
            for evaluator, outcome in outcomes:
                if db.scalar(select(EvaluationResult.id).where(EvaluationResult.case_execution_id == case.id,
                                                               EvaluationResult.evaluator_version_id == evaluator["id"])): continue
                self._add_result(db, run, case, evaluator, outcome, execution)
            transition_case(case, "COMPLETED"); case.completed_at = now
            case.lease_owner = case.lease_expires_at = case.fencing_token = None
            attempt.state, attempt.finished_at = "COMPLETED", now
            self._finish_if_ready(db, run, now)
            return True

    def _finalize_failure(self, work, failure, phase=None, execution=None):
        now = self.clock()
        with self.factory.begin() as db:
            case = self._owned(db, work); run = db.get(EvaluationRun, work.run_id)
            if not self._still_owned(case, work): return False
            attempt = db.get(ExecutionAttempt, work.attempt_id)
            phase = phase or work.phase
            attempt.phase = phase
            attempt.state, attempt.failure_category, attempt.retryable, attempt.error_message, attempt.finished_at = "FAILED", failure.category, failure.retryable, str(failure), now
            case.error_category, case.error_message = failure.category, str(failure)
            retry_kind = "target" if phase == "TARGET" else "evaluator"
            attempts = db.scalar(select(func.count()).select_from(ExecutionAttempt).where(ExecutionAttempt.case_execution_id == case.id, ExecutionAttempt.phase == phase))
            if failure.retryable and attempts <= work.execution_policy[f"max_{retry_kind}_retries"] and run.state != "CANCELLING":
                if execution is not None: case.execution_snapshot = execution.as_dict()
                transition_case(case, "RETRYABLE_FAILURE"); transition_case(case, "PENDING")
            else:
                transition_case(case, "TERMINAL_FAILURE"); case.completed_at = now
            case.lease_owner = case.lease_expires_at = case.fencing_token = None
            self._finish_if_ready(db, run, now)
            return True

    def _finish_if_ready(self, db, run, now):
        cases = db.scalars(select(CaseExecution).where(CaseExecution.run_id == run.id)).all()
        if any(case.state in {"PENDING", "CLAIMED", "RUNNING", "RETRYABLE_FAILURE"} for case in cases): return
        if run.state == "CANCELLING": transition_run(run, "CANCELLED")
        else:
            completed = sum(case.state == "COMPLETED" for case in cases)
            failed = sum(case.state == "TERMINAL_FAILURE" for case in cases)
            target = "COMPLETED" if completed == len(cases) else "PARTIAL" if completed else "FAILED"
            transition_run(run, target)
            run.completed_cases, run.failed_cases = completed, failed
            self._aggregate(db, run, cases)
        run.finished_at = now
        domain.audit(db, Principal("worker"), "evaluation.run.finished", run, agent_id=run.agent_id,
                     classification=run.classification, state=run.state)

    def _aggregate(self, db, run, cases):
        db.execute(delete(RunMetric).where(RunMetric.run_id == run.id))
        results = db.scalars(select(EvaluationResult).where(EvaluationResult.case_execution_id.in_([c.id for c in cases]))).all()
        grouped = {}
        for result in results: grouped.setdefault(result.metric_key, []).append(result.score)
        snapshots = [c.execution_snapshot for c in cases if c.execution_snapshot]
        for key, values in grouped.items(): self._metric(db, run, key, sum(values) / len(values), len(values), "MEAN")
        if snapshots:
            latencies = sorted(float(item["latency_ms"]) for item in snapshots)
            self._metric(db, run, "latency.avg_ms", sum(latencies) / len(latencies), len(latencies), "MEAN", "ms")
            self._metric(db, run, "latency.p95_ms", latencies[max(0, math.ceil(.95 * len(latencies)) - 1)], len(latencies), "P95", "ms")
            for key, field, unit in [("tokens.input", "input_tokens", "tokens"), ("tokens.output", "output_tokens", "tokens"), ("calls.model", "model_calls", "calls"), ("calls.tool", "tool_calls", "calls")]:
                self._metric(db, run, key, sum(float(item[field]) for item in snapshots), len(snapshots), "SUM", unit)
            currencies = {item["currency"] for item in snapshots}
            if len(currencies) == 1: self._metric(db, run, "cost.estimated", sum(float(item["estimated_cost"]) for item in snapshots), len(snapshots), "SUM", currencies.pop())
        attempts = db.scalars(select(ExecutionAttempt).join(CaseExecution).where(CaseExecution.run_id == run.id)).all()
        self._metric(db, run, "attempts.retry", float(max(0, len(attempts) - len(cases))), len(cases), "SUM", "attempts")

    def _metric(self, db, run, key, value, samples, aggregation, unit=None):
        provenance = {"run_id": run.id, "target_version_id": run.target_version_id, "dataset_version_id": run.dataset_version_id,
                      "suite_version_id": run.suite_version_id, "snapshot_hash": run.snapshot_hash}
        db.add(RunMetric(run_id=run.id, metric_key=key, value=value, sample_count=samples, aggregation=aggregation, unit=unit, provenance=provenance))
        if run.state == "COMPLETED":
            db.add(QualityObservation(run_id=run.id, target_version_id=run.target_version_id,
                dataset_version_id=run.dataset_version_id, suite_version_id=run.suite_version_id,
                metric_key=key, value=value, sample_count=samples, provenance=provenance))

    def drain(self, worker_id="local-worker", limit=None, concurrency=1):
        if not 1 <= concurrency <= 32: raise ValueError("concurrency must be between 1 and 32")
        if concurrency > 1:
            processed = 0
            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                while limit is None or processed < limit:
                    count = min(concurrency, (limit - processed) if limit is not None else concurrency)
                    completed = sum(pool.map(lambda i: self.process_one(f"{worker_id}-{i}"), range(count)))
                    processed += completed
                    if completed == 0: break
            return processed
        processed = 0
        while limit is None or processed < limit:
            if not self.process_one(worker_id): break
            processed += 1
        return processed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker-id", default=f"local-{uuid4()}")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--poll-seconds", type=float, default=1.0)
    parser.add_argument("--concurrency", type=int, default=4)
    args = parser.parse_args(); worker = EvaluationWorker(session_factory())
    while True:
        processed = worker.drain(args.worker_id, concurrency=args.concurrency)
        if args.once: print(f"Processed {processed} evaluation cases."); return
        if processed == 0: time.sleep(max(.1, args.poll_seconds))


if __name__ == "__main__": main()
