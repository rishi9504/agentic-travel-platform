"""PostgreSQL/local dispatcher and restart-safe deterministic evaluation worker."""
import argparse
import math
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol
from uuid import uuid4
from hashlib import sha256
from decimal import Decimal
from threading import Event

from sqlalchemy import delete, func, or_, select, update

from . import domain
from .authorization import Principal
from .database import session_factory
from .artifacts import LocalArtifactStore
from .evaluation_adapters import AdapterFailure, EvaluationTargetRef, EvaluatorOutcome, ExecutionResult, evaluator_adapter, target_invoker
from .evaluation_domain import transition_case, transition_run
from .evaluation_runtime import InMemoryRateLimitCoordinator, RotatingFakeCredentialProvider, RunMaterializer
from .evaluation_observability import telemetry
from .models import (
    CaseExecution, EvaluationArtifact, EvaluationCase, EvaluationExecutionGrant, EvaluationResult, EvaluationRun,
    EvaluationSuiteVersion, EvaluatorVersion, ExecutionAttempt, QualityObservation, RunMetric, SuiteEvaluator,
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
    run_deadline: datetime
    grant_deadline: datetime


class AdmissionDeferred(Exception):
    def __init__(self, not_before, reason):
        self.not_before, self.reason = not_before, reason
        super().__init__(reason)


def canonical_invocation_id(run_id, case_id, stage):
    return sha256(f"{run_id}:{case_id}:{stage}".encode()).hexdigest()


def _aware(value):
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


class EvaluationJobDispatcher(Protocol):
    def claim(self, worker_id: str, lease_seconds: int = 60) -> ClaimedWork | None: ...


class DatabaseJobDispatcher:
    def __init__(self, factory, clock=lambda: datetime.now(timezone.utc)):
        self.factory, self.clock, self.materializer = factory, clock, RunMaterializer(factory, clock=clock)

    def claim(self, worker_id, lease_seconds=60):
        self.materializer.materialize_one()
        for attempt in range(20):
            work = self._claim_once(worker_id, lease_seconds)
            if work is not None: return work
            with self.factory() as db:
                work_remains = db.scalar(select(or_(
                    self._runnable_run_query(self.clock()).exists(),
                    select(EvaluationRun.id).where(EvaluationRun.state == "MATERIALIZING").exists(),
                )))
            # Read both states in one snapshot: a peer may move MATERIALIZING to
            # QUEUED between statements, or may not have committed its owner yet.
            if not work_remains: return None
            if attempt < 19: time.sleep(.02)
        return None

    @staticmethod
    def _runnable_run_query(now):
        eligible_case = or_(
            CaseExecution.state == "PENDING",
            (CaseExecution.state.in_(["CLAIMED", "RUNNING"])) & (CaseExecution.lease_expires_at < now),
        )
        runnable_case = select(CaseExecution.id).where(
            CaseExecution.run_id == EvaluationRun.id, eligible_case,
            or_(CaseExecution.not_before.is_(None), CaseExecution.not_before <= now),
        ).exists()
        active_count = select(func.count()).select_from(CaseExecution).where(
            CaseExecution.run_id == EvaluationRun.id,
            CaseExecution.state.in_(["CLAIMED", "RUNNING"]),
            or_(CaseExecution.lease_expires_at.is_(None), CaseExecution.lease_expires_at >= now),
        ).correlate(EvaluationRun).scalar_subquery()
        valid_grant = select(EvaluationExecutionGrant.id).where(
            EvaluationExecutionGrant.run_id == EvaluationRun.id,
            EvaluationExecutionGrant.revoked_at.is_(None),
            EvaluationExecutionGrant.deadline_at > now,
        ).exists()
        return select(EvaluationRun).where(
            EvaluationRun.state.in_(["QUEUED", "RUNNING"]),
            EvaluationRun.cancellation_requested.is_(False),
            or_(EvaluationRun.deadline_at.is_(None), EvaluationRun.deadline_at > now),
            active_count < EvaluationRun.max_concurrency,
            valid_grant, runnable_case,
        ).order_by(EvaluationRun.last_dispatched_at.is_(None).desc(),
                   EvaluationRun.last_dispatched_at, EvaluationRun.created_at).limit(1)

    def _claim_once(self, worker_id, lease_seconds):
        now = self.clock()
        with self.factory.begin() as db:
            eligible = or_(CaseExecution.state == "PENDING",
                           (CaseExecution.state.in_(["CLAIMED", "RUNNING"])) & (CaseExecution.lease_expires_at < now))
            run_query = self._runnable_run_query(now)
            if db.bind.dialect.name == "postgresql": run_query = run_query.with_for_update(skip_locked=True)
            run = db.scalar(run_query)
            case = None
            if run:
                grant = db.scalar(select(EvaluationExecutionGrant).where(EvaluationExecutionGrant.run_id == run.id))
                grant_deadline = grant.deadline_at.replace(tzinfo=timezone.utc) if grant and grant.deadline_at.tzinfo is None else (grant.deadline_at if grant else None)
                run_deadline = run.deadline_at.replace(tzinfo=timezone.utc) if run.deadline_at and run.deadline_at.tzinfo is None else run.deadline_at
                # Recheck under the run lock using a fresh statement snapshot: a
                # peer may have committed between candidate selection and locking.
                active = db.scalar(select(func.count()).select_from(CaseExecution).where(
                    CaseExecution.run_id == run.id, CaseExecution.state.in_(["CLAIMED", "RUNNING"]),
                    or_(CaseExecution.lease_expires_at.is_(None), CaseExecution.lease_expires_at >= now)))
                if (active >= run.max_concurrency or not grant or grant.revoked_at or
                        now >= grant_deadline or (run_deadline and now >= run_deadline)):
                    return None
                case_query = select(CaseExecution).where(
                    CaseExecution.run_id == run.id, eligible,
                    or_(CaseExecution.not_before.is_(None), CaseExecution.not_before <= now),
                ).order_by(CaseExecution.ordinal).limit(1)
                if db.bind.dialect.name == "postgresql": case_query = case_query.with_for_update(skip_locked=True)
                case = db.scalar(case_query)
            if case is None: return None
            if run.state == "QUEUED": transition_run(run, "RUNNING"); run.started_at = now
            if case.state in {"CLAIMED", "RUNNING"}:
                previous = db.scalar(select(ExecutionAttempt).where(ExecutionAttempt.case_execution_id == case.id,
                    ExecutionAttempt.fencing_token == case.fencing_token).order_by(ExecutionAttempt.number.desc()))
                if previous and previous.state == "RUNNING":
                    previous.state, previous.failure_category, previous.retryable, previous.error_message, previous.finished_at = "FAILED", "INFRASTRUCTURE_FAILURE", True, "Worker lease expired", now
                domain.audit(db, Principal("worker"), "evaluation.case.recovered", case,
                             agent_id=run.agent_id, classification=run.classification)
                telemetry.increment("evaluation_lease_reclaims", category="INFRASTRUCTURE_FAILURE")
                case.state = "PENDING"
            transition_case(case, "CLAIMED")
            token = str(uuid4()); case.attempt_count += 1
            case.lease_owner, case.lease_expires_at, case.heartbeat_at, case.fencing_token, case.not_before = worker_id, now + timedelta(seconds=lease_seconds), now, token, None
            run.last_dispatched_at = now
            run.next_reconcile_at = case.lease_expires_at
            transition_case(case, "RUNNING")
            phase = "EVALUATOR" if case.execution_snapshot else "TARGET"
            attempt = ExecutionAttempt(case_execution_id=case.id, number=case.attempt_count, phase=phase, state="RUNNING", worker_id=worker_id, fencing_token=token, heartbeat_at=now)
            db.add(attempt); db.flush()
            source = db.get(EvaluationCase, case.case_id)
            links = db.scalars(select(SuiteEvaluator).where(SuiteEvaluator.suite_version_id == run.suite_version_id).order_by(SuiteEvaluator.ordinal)).all()
            completed = set(db.scalars(select(EvaluationResult.evaluator_version_id).where(
                EvaluationResult.case_execution_id == case.id
            )))
            evaluators = tuple(_evaluator_snapshot(db.get(EvaluatorVersion, link.evaluator_version_id))
                               for link in links if link.evaluator_version_id not in completed)
            target = EvaluationTargetRef(run.target_type, run.target_version_id, run.snapshot_hash,
                                         run.invocation_adapter_key, run.invocation_configuration, run.binding_context)
            return ClaimedWork(run.id, case.id, source.id, source.input, source.reference, target, evaluators,
                               run.execution_policy, worker_id, token, attempt.id, phase, case.execution_snapshot,
                               run_deadline, grant_deadline)


def _evaluator_snapshot(obj):
    return {"id": obj.id, "metric_key": obj.metric_key, "configuration": obj.configuration,
            "visibility": obj.visibility, "adapter_key": obj.adapter_key, "content_hash": obj.content_hash,
            "requires_reference": obj.requires_reference}


class EvaluationWorker:
    def __init__(self, factory, dispatcher=None, invokers=None, evaluators=None, clock=lambda: datetime.now(timezone.utc),
                 credentials=None, artifact_store=None, rate_limits=None):
        self.factory, self.clock = factory, clock
        self.dispatcher = dispatcher or DatabaseJobDispatcher(factory, clock)
        self.invokers, self.evaluators = invokers or {}, evaluators or {}
        self.credentials = credentials or RotatingFakeCredentialProvider(clock)
        self.artifact_store = artifact_store or LocalArtifactStore(os.getenv("STUDIO_ARTIFACT_DIR", ".evaluation-artifacts"))
        self.rate_limits = rate_limits or InMemoryRateLimitCoordinator(clock=clock)
        self.call_pool = ThreadPoolExecutor(max_workers=32, thread_name_prefix="evaluation-call")
        self._sensitive_values = set()

    def process_one(self, worker_id="local-worker", lease_seconds=60):
        work = self.dispatcher.claim(worker_id, lease_seconds)
        if work is None: return False
        try:
            if work.execution_snapshot:
                execution = ExecutionResult(**work.execution_snapshot)
            else:
                invoker = self.invokers.get(work.target.invocation_adapter_key) or target_invoker(work.target.invocation_adapter_key)
                estimated = int(work.case_input.get("estimated_tokens", work.case_input.get("input_tokens", 10) + work.case_input.get("output_tokens", 5)))
                execution = self._provider_call(
                    work, work.target.invocation_configuration, work.target.version_id, "TARGET", estimated,
                    work.execution_policy["case_timeout_seconds"], lease_seconds,
                    lambda context: invoker.invoke(work.target, work.case_input, context),
                    lambda result: result.input_tokens + result.output_tokens)
                if not isinstance(execution, ExecutionResult):
                    raise AdapterFailure("INVALID_OUTPUT", "Target adapter returned an invalid execution result")
                if not self._checkpoint_execution(work, execution): return False
        except AdmissionDeferred as exc:
            return self._delay_for_quota(work, exc.not_before, exc.reason)
        except AdapterFailure as exc:
            return self._finalize_failure(work, exc)
        except Exception:
            return self._finalize_failure(work, AdapterFailure("INFRASTRUCTURE_FAILURE", "Unexpected worker failure", True))
        try:
            for evaluator in work.evaluators:
                if evaluator["requires_reference"] and work.reference is None:
                    raise AdapterFailure("INVALID_OUTPUT", "Evaluator requires reference material", False)
                adapter = self.evaluators.get(evaluator["adapter_key"]) or evaluator_adapter(evaluator["adapter_key"])
                try:
                    if getattr(adapter, "provider_backed", False):
                        config = evaluator["configuration"]
                        estimated = int(config.get("estimated_tokens", config.get("input_tokens", 5) + config.get("output_tokens", 1)))
                        outcome = self._provider_call(
                            work, config, evaluator["id"], f"EVALUATOR:{evaluator['id']}", estimated,
                            work.execution_policy["evaluator_timeout_seconds"], lease_seconds,
                            lambda context: adapter.evaluate(execution, work.reference, config, context),
                            lambda result: result.input_tokens + result.output_tokens)
                    else:
                        outcome = self._bounded_call(
                            work,
                            lambda _cancel, _deadline: adapter.evaluate(
                                execution, work.reference, evaluator["configuration"]),
                            work.execution_policy["evaluator_timeout_seconds"], lease_seconds)
                except FutureTimeout as exc: raise AdapterFailure("TIMEOUT", "Evaluator exceeded its timeout", True) from exc
                if not self._checkpoint_result(work, evaluator, outcome, execution): return False
            return self._finalize_success(work, execution, [])
        except AdmissionDeferred as exc:
            return self._delay_for_quota(work, exc.not_before, exc.reason, "EVALUATOR")
        except AdapterFailure as exc:
            return self._finalize_failure(work, exc, "EVALUATOR", execution)
        except Exception:
            return self._finalize_failure(work, AdapterFailure("EVALUATOR_FAILURE", "Unexpected evaluator failure", True), "EVALUATOR", execution)

    def _owned(self, db, work):
        run = db.get(EvaluationRun, work.run_id, with_for_update=db.bind.dialect.name == "postgresql")
        case = db.scalar(select(CaseExecution).where(CaseExecution.id == work.case_execution_id).with_for_update())
        return run, case

    @staticmethod
    def _quota_scope(work, config=None, resource_id=None):
        config = work.target.invocation_configuration if config is None else config
        return (str(config.get("provider", "fake")), str(config.get("account", "local")),
                str(config.get("region", "local")), str(config.get("model", resource_id or work.target.version_id)),
                str(config.get("tenant", "studio")), work.run_id)

    def _provider_call(self, work, config, credential_target, stage, estimated_tokens,
                       timeout_seconds, lease_seconds, invoke, actual_usage):
        scope = self._quota_scope(work, config, credential_target)
        scopes, logical_id = self.rate_limits.hierarchy(scope), canonical_invocation_id(work.run_id, work.case_id, stage)
        provider_scope = scopes[0]
        stage_deadline = min(self.clock() + timedelta(seconds=timeout_seconds),
                             work.run_deadline, work.grant_deadline)
        for refresh in (False, True):
            admission = self.rate_limits.reserve(scopes, estimated_tokens)
            if not admission.admitted:
                raise AdmissionDeferred(admission.not_before, admission.reason)
            actual_tokens = None
            try:
                credential = self.credentials.get(credential_target, force_refresh=refresh)
                self._sensitive_values.add(credential.secret)
                correlation_id = str(uuid4())
                def physical_call(cancel_event, deadline):
                    context = {"run_id": work.run_id, "case_execution_id": work.case_execution_id,
                        "logical_invocation_id": logical_id, "correlation_id": correlation_id,
                        "physical_attempt_id": correlation_id, "credential": credential.secret,
                        "absolute_deadline": deadline, "cancellation_event": cancel_event,
                        "credential_metadata": {"source": credential.source, "version": credential.version,
                                                "expires_at": credential.expires_at.isoformat()}}
                    result = invoke(context)
                    expected = ExecutionResult if stage == "TARGET" else EvaluatorOutcome
                    if not isinstance(result, expected):
                        raise AdapterFailure("INVALID_OUTPUT", "Provider adapter returned an invalid result", False)
                    return result
                result = self._bounded_call(work, physical_call,
                                            (stage_deadline - self.clock()).total_seconds(), lease_seconds)
                actual_tokens = actual_usage(result)
                self.rate_limits.stable_success(provider_scope)
                return result
            except AdapterFailure as exc:
                if exc.category == "AUTHENTICATION_FAILURE" and not refresh:
                    self.credentials.invalidate(credential_target)
                    continue
                if exc.category == "RATE_LIMIT":
                    retry = exc.retry_after_seconds
                    if retry is None:
                        attempt = max(1, self._attempt_number(work))
                        ceiling = min(work.execution_policy["max_backoff_seconds"],
                                      work.execution_policy["backoff_seconds"] * (2 ** (attempt - 1)))
                        retry = random.Random(f"throttle:{work.case_execution_id}:{stage}:{attempt}").uniform(0, ceiling)
                    self.rate_limits.throttle(provider_scope, retry)
                    exc.retry_after_seconds = retry
                raise
            finally:
                self.rate_limits.release(admission.reservation_id, actual_tokens)

    def _attempt_number(self, work):
        with self.factory() as db:
            attempt = db.get(ExecutionAttempt, work.attempt_id)
            return attempt.number if attempt else 1

    def _delay_for_quota(self, work, not_before, reason, phase=None):
        with self.factory.begin() as db:
            _, case = self._owned(db, work)
            if not self._still_owned(case, work): return False
            attempt = db.get(ExecutionAttempt, work.attempt_id)
            if phase: attempt.phase = phase
            attempt.state, attempt.error_message, attempt.finished_at = "DELAYED", f"Provider admission delayed: {reason}", self.clock()
            telemetry.increment("evaluation_provider_admission_delays", reason=reason)
            transition_case(case, "RETRYABLE_FAILURE"); transition_case(case, "PENDING")
            case.not_before = not_before; case.lease_owner = case.lease_expires_at = case.fencing_token = None
            return True

    def _bounded_call(self, work, call, timeout_seconds, lease_seconds):
        cancel_event = Event()
        call_deadline = self.clock() + timedelta(seconds=timeout_seconds)
        authority_deadline = min(work.run_deadline, work.grant_deadline)
        absolute_deadline = min(authority_deadline, call_deadline)
        deadline_category = "DEADLINE_EXCEEDED" if authority_deadline <= call_deadline else "TIMEOUT"
        def guarded_call():
            # A queued invocation must not start after its waiter has abandoned it.
            if cancel_event.is_set() or self.clock() >= absolute_deadline:
                raise AdapterFailure(deadline_category, "Invocation expired before dispatch", False)
            return call(cancel_event, absolute_deadline)
        future = self.call_pool.submit(guarded_call)
        heartbeat_interval = max(.1, min(lease_seconds / 3, 1.0))
        try:
            while True:
                remaining = (absolute_deadline - self.clock()).total_seconds()
                if remaining <= 0:
                    cancel_event.set()
                    try: future.result(timeout=.25)
                    except FutureTimeout as exc:
                        raise AdapterFailure("TIMEOUT", "Adapter did not stop after cooperative cancellation", False) from exc
                    except Exception:
                        pass
                    raise AdapterFailure(deadline_category, "Effective invocation deadline reached", deadline_category == "TIMEOUT")
                try:
                    result = future.result(timeout=min(remaining, heartbeat_interval))
                    if self.clock() >= absolute_deadline:
                        raise AdapterFailure(deadline_category, "Effective invocation deadline reached", False)
                    if not self.heartbeat(work, lease_seconds, absolute_deadline):
                        raise AdapterFailure("CANCELLED", "Execution authority ended during the active call", False)
                    return result
                except FutureTimeout:
                    if self.clock() >= absolute_deadline:
                        cancel_event.set()
                        try: future.result(timeout=.25)
                        except FutureTimeout as exc:
                            raise AdapterFailure("TIMEOUT", "Adapter did not stop after cooperative cancellation", False) from exc
                        except Exception:
                            pass
                        raise AdapterFailure(deadline_category, "Effective invocation deadline reached", deadline_category == "TIMEOUT")
                    if not self.heartbeat(work, lease_seconds, absolute_deadline):
                        raise AdapterFailure("CANCELLED", "Execution authority ended during the active call", False)
        finally:
            cancel_event.set()
            future.cancel()

    def heartbeat(self, work, lease_seconds=60, effective_deadline=None):
        now = self.clock()
        with self.factory.begin() as db:
            run, case = self._owned(db, work)
            if not self._still_owned(case, work): telemetry.increment("evaluation_heartbeat_failures"); return False
            grant = db.scalar(select(EvaluationExecutionGrant).where(EvaluationExecutionGrant.run_id == run.id))
            deadlines = [item for item in (effective_deadline, _aware(run.deadline_at),
                         _aware(grant.deadline_at) if grant else None) if item]
            deadline = min(deadlines)
            if run.cancellation_requested or not grant or grant.revoked_at or now >= deadline:
                telemetry.increment("evaluation_heartbeat_failures"); return False
            case.heartbeat_at, case.lease_expires_at = now, min(now + timedelta(seconds=lease_seconds), deadline)
            run.next_reconcile_at = case.lease_expires_at
            attempt = db.get(ExecutionAttempt, work.attempt_id); attempt.heartbeat_at = now
            return True

    def _checkpoint_execution(self, work, execution):
        with self.factory.begin() as db:
            _, case = self._owned(db, work)
            if not self._still_owned(case, work): return False
            case.execution_snapshot = execution.as_dict()
            return True

    def _checkpoint_result(self, work, evaluator, outcome, execution):
        with self.factory.begin() as db:
            run, case = self._owned(db, work)
            if not self._still_owned(case, work): return False
            if db.scalar(select(EvaluationResult.id).where(
                EvaluationResult.case_execution_id == case.id,
                EvaluationResult.evaluator_version_id == evaluator["id"],
            )):
                return True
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
            run, case = self._owned(db, work)
            if not self._still_owned(case, work): return False
            attempt = db.get(ExecutionAttempt, work.attempt_id)
            if run.state == "CANCELLING":
                transition_case(case, "CANCELLED"); attempt.state, attempt.failure_category, attempt.finished_at = "CANCELLED", "CANCELLED", now
                self._apply_accounting(run, case, execution, "CANCELLED")
                self._finish_if_ready(db, run, now); return False
            case.execution_snapshot = execution.as_dict()
            self._store_artifacts(db, run, case, execution)
            for evaluator, outcome in outcomes:
                if db.scalar(select(EvaluationResult.id).where(EvaluationResult.case_execution_id == case.id,
                                                               EvaluationResult.evaluator_version_id == evaluator["id"])): continue
                self._add_result(db, run, case, evaluator, outcome, execution)
            transition_case(case, "COMPLETED"); case.completed_at = now
            self._apply_accounting(run, case, execution, "COMPLETED")
            case.lease_owner = case.lease_expires_at = case.fencing_token = None
            attempt.state, attempt.finished_at = "COMPLETED", now
            self._enforce_budgets(db, run, now)
            self._finish_if_ready(db, run, now)
            return True

    def _finalize_failure(self, work, failure, phase=None, execution=None):
        now = self.clock()
        if now >= min(work.run_deadline, work.grant_deadline) and failure.category in {"TIMEOUT", "CANCELLED"}:
            failure = AdapterFailure("DEADLINE_EXCEEDED", "Execution authority deadline reached", False)
        safe_message = str(failure)
        for secret in self._sensitive_values:
            safe_message = safe_message.replace(secret, "[REDACTED]")
        with self.factory.begin() as db:
            run, case = self._owned(db, work)
            if not self._still_owned(case, work): return False
            attempt = db.get(ExecutionAttempt, work.attempt_id)
            phase = phase or work.phase
            attempt.phase = phase
            attempt.state, attempt.failure_category, attempt.retryable, attempt.error_message, attempt.finished_at = "FAILED", failure.category, failure.retryable, safe_message, now
            case.error_category, case.error_message = failure.category, safe_message
            if run.state == "CANCELLING":
                transition_case(case, "CANCELLED"); case.completed_at = now
                self._apply_accounting(run, case, execution, "CANCELLED")
                cancelled = db.execute(update(CaseExecution).where(
                    CaseExecution.run_id == run.id, CaseExecution.state == "PENDING").values(
                        state="CANCELLED", completed_at=now, accounting_applied=True,
                        error_category="CANCELLED", error_message="Execution authority revoked"))
                run.cancelled_cases += cancelled.rowcount
                case.lease_owner = case.lease_expires_at = case.fencing_token = None
                self._finish_if_ready(db, run, now)
                return True
            retry_kind = "target" if phase == "TARGET" else "evaluator"
            attempts = db.scalar(select(func.count()).select_from(ExecutionAttempt).where(ExecutionAttempt.case_execution_id == case.id, ExecutionAttempt.phase == phase))
            if (failure.retryable and attempts <= work.execution_policy[f"max_{retry_kind}_retries"] and
                    run.state != "CANCELLING" and now < min(work.run_deadline, work.grant_deadline)):
                if execution is not None: case.execution_snapshot = execution.as_dict()
                transition_case(case, "RETRYABLE_FAILURE"); transition_case(case, "PENDING")
                exponent = max(0, attempts - 1)
                ceiling = min(work.execution_policy["max_backoff_seconds"], work.execution_policy["backoff_seconds"] * (2 ** exponent))
                delay = failure.retry_after_seconds if failure.retry_after_seconds is not None else random.Random(f"{case.logical_invocation_id}:{attempts}").uniform(0, ceiling)
                case.not_before = now + timedelta(seconds=delay)
            else:
                transition_case(case, "TERMINAL_FAILURE"); case.completed_at = now
                self._apply_accounting(run, case, execution, "TERMINAL_FAILURE")
            case.lease_owner = case.lease_expires_at = case.fencing_token = None
            self._finish_if_ready(db, run, now)
            return True

    @staticmethod
    def _apply_accounting(run, case, execution, terminal_state):
        if case.accounting_applied: return
        if execution:
            case.latency_ms = float(execution.latency_ms)
            case.input_tokens, case.output_tokens = int(execution.input_tokens), int(execution.output_tokens)
            case.model_calls, case.tool_calls = int(execution.model_calls), int(execution.tool_calls)
            case.estimated_cost, case.currency = Decimal(str(execution.estimated_cost)), execution.currency
            run.input_tokens += case.input_tokens; run.output_tokens += case.output_tokens
            run.model_calls += case.model_calls; run.tool_calls += case.tool_calls
            run.estimated_cost += case.estimated_cost
        if terminal_state == "COMPLETED": run.completed_cases += 1
        elif terminal_state == "TERMINAL_FAILURE": run.failed_cases += 1
        else: run.cancelled_cases += 1
        case.accounting_applied = True

    def _enforce_budgets(self, db, run, now):
        exceeded = ((run.input_tokens + run.output_tokens) >= run.execution_policy["max_tokens"] or
                    run.estimated_cost * 1_000_000 >= run.execution_policy["max_cost_microunits"])
        if exceeded:
            result = db.execute(update(CaseExecution).where(
                CaseExecution.run_id == run.id, CaseExecution.state == "PENDING").values(
                    state="CANCELLED", error_category="BUDGET_EXCEEDED",
                    error_message="Run safety budget exhausted", completed_at=now,
                    accounting_applied=True))
            run.cancelled_cases += result.rowcount

    def _finish_if_ready(self, db, run, now):
        terminal = run.completed_cases + run.failed_cases + run.cancelled_cases
        if terminal != run.total_cases: return
        # One final integrity query is allowed when counters first declare readiness.
        accounted_terminal = db.scalar(select(func.count()).select_from(CaseExecution).where(
            CaseExecution.run_id == run.id, CaseExecution.accounting_applied.is_(True),
            CaseExecution.state.in_(["COMPLETED", "TERMINAL_FAILURE", "CANCELLED"])))
        if accounted_terminal != run.total_cases: return
        if run.state == "CANCELLING": transition_run(run, "CANCELLED")
        else:
            target = "COMPLETED" if run.completed_cases == terminal else "PARTIAL" if run.completed_cases else "FAILED"
            transition_run(run, target)
            self._aggregate(db, run)
        run.finished_at = now
        domain.audit(db, Principal("worker"), "evaluation.run.finished", run, agent_id=run.agent_id,
                     classification=run.classification, state=run.state)
        telemetry.increment("evaluation_runs_terminal", state=run.state)

    def _store_artifacts(self, db, run, case, execution):
        for item in execution.artifacts:
            content = item.get("content", "")
            if isinstance(content, str): content = content.encode()
            stored = self.artifact_store.put(content)
            db.add(EvaluationArtifact(run_id=run.id, case_execution_id=case.id, kind=item.get("kind", "TRACE"),
                store_key=stored.key, content_hash=stored.content_hash, size_bytes=stored.size_bytes,
                media_type=item.get("media_type", "application/octet-stream"), visibility=run.classification))

    def _aggregate(self, db, run, cases=None):
        run.evidence_revision += 1
        db.execute(delete(RunMetric).where(RunMetric.run_id == run.id))
        db.execute(delete(QualityObservation).where(QualityObservation.run_id == run.id))
        result_rows = db.execute(select(EvaluationResult.metric_key, func.avg(EvaluationResult.score), func.count()).join(
            CaseExecution, EvaluationResult.case_execution_id == CaseExecution.id).where(
            CaseExecution.run_id == run.id).group_by(EvaluationResult.metric_key)).all()
        for key, average, count in result_rows: self._metric(db, run, key, float(average), count, "MEAN")
        sample_count = db.scalar(select(func.count()).select_from(CaseExecution).where(
            CaseExecution.run_id == run.id, CaseExecution.latency_ms.is_not(None)))
        if sample_count:
            average = db.scalar(select(func.avg(CaseExecution.latency_ms)).where(CaseExecution.run_id == run.id))
            offset = max(0, math.ceil(.95 * sample_count) - 1)
            p95 = db.scalar(select(CaseExecution.latency_ms).where(
                CaseExecution.run_id == run.id, CaseExecution.latency_ms.is_not(None)
            ).order_by(CaseExecution.latency_ms).offset(offset).limit(1))
            self._metric(db, run, "latency.avg_ms", float(average), sample_count, "MEAN", "ms")
            self._metric(db, run, "latency.p95_ms", float(p95), sample_count, "P95", "ms")
            for key, value, unit in (("tokens.input", run.input_tokens, "tokens"),
                    ("tokens.output", run.output_tokens, "tokens"), ("calls.model", run.model_calls, "calls"),
                    ("calls.tool", run.tool_calls, "calls")):
                self._metric(db, run, key, float(value), sample_count, "SUM", unit)
            currencies = db.scalars(select(CaseExecution.currency).where(
                CaseExecution.run_id == run.id, CaseExecution.currency.is_not(None)).distinct()).all()
            if len(currencies) == 1:
                self._metric(db, run, "cost.estimated", run.estimated_cost, sample_count, "SUM", currencies[0])
        attempts = db.scalar(select(func.count()).select_from(ExecutionAttempt).join(CaseExecution).where(CaseExecution.run_id == run.id))
        self._metric(db, run, "attempts.retry", float(max(0, attempts - run.total_cases)),
                     run.total_cases, "SUM", "attempts")

    def _metric(self, db, run, key, value, samples, aggregation, unit=None):
        provenance = {"run_id": run.id, "target_version_id": run.target_version_id, "dataset_version_id": run.dataset_version_id,
                      "suite_version_id": run.suite_version_id, "snapshot_hash": run.snapshot_hash}
        exact = Decimal(str(value)) if key == "cost.estimated" else None
        db.add(RunMetric(run_id=run.id, metric_key=key, value=value, decimal_value=exact,
                         sample_count=samples, aggregation=aggregation, unit=unit, provenance=provenance))
        if run.state == "COMPLETED":
            db.add(QualityObservation(run_id=run.id, target_version_id=run.target_version_id,
                dataset_version_id=run.dataset_version_id, suite_version_id=run.suite_version_id,
                metric_key=key, value=value, decimal_value=exact, sample_count=samples, provenance=provenance))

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


class EvaluationReconciler:
    """Concurrent-safe repair path. Lock order is always run, then its cases."""
    def __init__(self, factory, clock=lambda: datetime.now(timezone.utc)):
        self.factory, self.clock = factory, clock

    def reconcile_one(self):
        now = self.clock()
        with self.factory.begin() as db:
            missing_metrics = ~select(RunMetric.id).where(RunMetric.run_id == EvaluationRun.id).exists()
            due = or_(EvaluationRun.next_reconcile_at.is_(None), EvaluationRun.next_reconcile_at <= now,
                      EvaluationRun.cancellation_requested.is_(True), EvaluationRun.deadline_at <= now,
                      EvaluationRun.state.in_(["COMPLETED", "PARTIAL", "FAILED"]) & missing_metrics)
            statement = select(EvaluationRun).where(
                EvaluationRun.state.in_(["MATERIALIZING", "RUNNING", "QUEUED", "CANCELLING",
                                         "COMPLETED", "PARTIAL", "FAILED"]), due
            ).order_by(EvaluationRun.next_reconcile_at.is_(None).desc(),
                       EvaluationRun.next_reconcile_at, EvaluationRun.created_at).limit(1)
            if db.bind.dialect.name == "postgresql": statement = statement.with_for_update(skip_locked=True)
            run = db.scalar(statement)
            if not run: return False
            grant = db.scalar(select(EvaluationExecutionGrant).where(EvaluationExecutionGrant.run_id == run.id))
            grant_deadline = grant.deadline_at.replace(tzinfo=timezone.utc) if grant and grant.deadline_at.tzinfo is None else (grant.deadline_at if grant else None)
            run_deadline = run.deadline_at.replace(tzinfo=timezone.utc) if run.deadline_at and run.deadline_at.tzinfo is None else run.deadline_at
            revoked = not grant or grant.revoked_at is not None
            deadline_exceeded = bool(grant and (now >= grant_deadline or (run_deadline and now >= run_deadline)))
            reasons = []
            if run.state == "MATERIALIZING":
                if run.materialization_owner and run.materialization_lease_expires_at and _aware(run.materialization_lease_expires_at) <= now:
                    run.materialization_owner = None; run.materialization_lease_expires_at = None
                    reasons.append("STALE_MATERIALIZATION_CLAIM")
                if revoked or deadline_exceeded or run.cancellation_requested:
                    transition_run(run, "CANCELLED" if revoked or run.cancellation_requested else "FAILED")
                    run.finished_at = now; reasons.append("MATERIALIZATION_AUTHORITY_ENDED")
                run.last_reconciled_at = now; run.next_reconcile_at = now + timedelta(seconds=30)
                domain.audit(db, Principal("worker"), "evaluation.run.reconciled", run,
                             agent_id=run.agent_id, classification=run.classification,
                             reasons=reasons or ["NO_REPAIR"], outcome="REPAIRED" if reasons else "DEFERRED")
                return True
            if revoked and run.state not in {"CANCELLING", "COMPLETED", "PARTIAL", "FAILED"}:
                transition_run(run, "CANCELLING"); run.cancellation_requested = True; reasons.append("GRANT_REVOKED")
            cancellation_due = run.state == "CANCELLING" or run.cancellation_requested or revoked

            def locked_page(*criteria):
                query = select(CaseExecution).where(CaseExecution.run_id == run.id, *criteria).order_by(
                    CaseExecution.ordinal).limit(200)
                if db.bind.dialect.name == "postgresql": query = query.with_for_update(skip_locked=True)
                return db.scalars(query).all()

            if cancellation_due or deadline_exceeded:
                for case in locked_page(CaseExecution.state == "PENDING"):
                    if cancellation_due:
                        transition_case(case, "CANCELLED"); case.error_category = "CANCELLED"
                        case.error_message = "Execution authority revoked or cancellation requested"
                        terminal_state, reason = "CANCELLED", "CANCELLATION_PENDING"
                    else:
                        transition_case(case, "TERMINAL_FAILURE"); case.error_category = "DEADLINE_EXCEEDED"
                        case.error_message = "Run deadline exceeded"
                        terminal_state, reason = "TERMINAL_FAILURE", "DEADLINE_PENDING"
                    case.completed_at = now
                    EvaluationWorker._apply_accounting(run, case, None, terminal_state); reasons.append(reason)

            for case in locked_page(CaseExecution.state.in_(["CLAIMED", "RUNNING"]),
                                    CaseExecution.lease_expires_at <= now):
                attempt = db.scalar(select(ExecutionAttempt).where(
                    ExecutionAttempt.case_execution_id == case.id,
                    ExecutionAttempt.fencing_token == case.fencing_token))
                if cancellation_due:
                    if attempt and attempt.state == "RUNNING":
                        attempt.state, attempt.failure_category, attempt.finished_at = "CANCELLED", "CANCELLED", now
                    transition_case(case, "CANCELLED"); case.error_category = "CANCELLED"
                    case.error_message = "Execution authority revoked or cancellation requested"; case.completed_at = now
                    EvaluationWorker._apply_accounting(run, case, None, "CANCELLED")
                    reasons.append("EXPIRED_CANCELLED_LEASE")
                elif deadline_exceeded:
                    if attempt and attempt.state == "RUNNING":
                        attempt.state, attempt.failure_category, attempt.finished_at = "FAILED", "DEADLINE_EXCEEDED", now
                    if case.state == "CLAIMED": transition_case(case, "PENDING")
                    transition_case(case, "TERMINAL_FAILURE"); case.error_category = "DEADLINE_EXCEEDED"
                    case.error_message = "Run deadline exceeded"; case.completed_at = now
                    EvaluationWorker._apply_accounting(run, case, None, "TERMINAL_FAILURE")
                    reasons.append("DEADLINE_EXPIRED_LEASE")
                else:
                    if attempt and attempt.state == "RUNNING":
                        attempt.state, attempt.failure_category, attempt.retryable = "FAILED", "INFRASTRUCTURE_FAILURE", True
                        attempt.error_message, attempt.finished_at = "Worker lease expired", now
                    if case.state == "RUNNING": transition_case(case, "RETRYABLE_FAILURE")
                    transition_case(case, "PENDING")
                    case.not_before = now; reasons.append("EXPIRED_LEASE_RECOVERED")
                case.lease_owner = case.lease_expires_at = case.fencing_token = None

            accounting_repaired = False
            for case in locked_page(CaseExecution.state.in_(["COMPLETED", "TERMINAL_FAILURE", "CANCELLED"]),
                                    CaseExecution.accounting_applied.is_(False)):
                snapshot = ExecutionResult(**case.execution_snapshot) if case.execution_snapshot else None
                EvaluationWorker._apply_accounting(run, case, snapshot, case.state)
                accounting_repaired = True; reasons.append("COUNTER_BACKFILL")

            # Withdraw obsolete evidence immediately, including between repair pages.
            # Missing metrics also persist the need to rebuild after a restart.
            if accounting_repaired:
                run.evidence_revision += 1
                db.execute(delete(RunMetric).where(RunMetric.run_id == run.id))
                db.execute(delete(QualityObservation).where(QualityObservation.run_id == run.id))

            pending_repair = False
            if cancellation_due or deadline_exceeded:
                pending_repair = bool(db.scalar(select(CaseExecution.id).where(
                    CaseExecution.run_id == run.id, CaseExecution.state == "PENDING").limit(1)))
            expired_repair = bool(db.scalar(select(CaseExecution.id).where(
                CaseExecution.run_id == run.id, CaseExecution.state.in_(["CLAIMED", "RUNNING"]),
                CaseExecution.lease_expires_at <= now).limit(1)))
            accounting_repair = bool(db.scalar(select(CaseExecution.id).where(
                CaseExecution.run_id == run.id,
                CaseExecution.state.in_(["COMPLETED", "TERMINAL_FAILURE", "CANCELLED"]),
                CaseExecution.accounting_applied.is_(False)).limit(1)))
            repairs_remain = pending_repair or expired_repair or accounting_repair

            helper = EvaluationWorker(self.factory, clock=self.clock)
            if not repairs_remain and run.state in {"RUNNING", "QUEUED", "CANCELLING"}:
                # Revocation may move a run to CANCELLING before all source rows were
                # materialized. Once every materialized case is repaired there is no
                # remaining work to own, and the absent tail is cancelled logically.
                if (run.state == "CANCELLING" and run.materialized_cases < run.total_cases and
                        run.completed_cases + run.failed_cases + run.cancelled_cases == run.materialized_cases):
                    run.cancelled_cases += run.total_cases - run.materialized_cases
                    transition_run(run, "CANCELLED"); run.finished_at = now
                    reasons.append("UNMATERIALIZED_CASES_CANCELLED")
                else:
                    helper._finish_if_ready(db, run, now)
            has_metrics = db.scalar(select(RunMetric.id).where(RunMetric.run_id == run.id).limit(1))
            if not repairs_remain and run.state in {"COMPLETED", "PARTIAL", "FAILED"} and (accounting_repaired or not has_metrics):
                repaired_state = "COMPLETED" if run.completed_cases == run.total_cases else "PARTIAL" if run.completed_cases else "FAILED"
                if run.state != repaired_state:
                    run.state = repaired_state; reasons.append("TERMINAL_STATE_REPAIRED")
                helper._aggregate(db, run); reasons.append("AGGREGATES_REBUILT" if accounting_repaired else "MISSING_AGGREGATES")
            run.last_reconciled_at = now
            next_lease = db.scalar(select(func.min(CaseExecution.lease_expires_at)).where(
                CaseExecution.run_id == run.id, CaseExecution.state.in_(["CLAIMED", "RUNNING"])))
            run.next_reconcile_at = now if repairs_remain else min([item for item in (next_lease, run.deadline_at,
                                        now + timedelta(seconds=30)) if item], key=_aware)
            domain.audit(db, Principal("worker"), "evaluation.run.reconciled", run,
                         agent_id=run.agent_id, classification=run.classification,
                         reasons=sorted(set(reasons)) or ["NO_REPAIR"], outcome="REPAIRED" if reasons else "DEFERRED")
            return True

    def drain(self, limit=100):
        count = 0
        while count < limit and self.reconcile_one(): count += 1
        return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker-id", default=f"local-{uuid4()}")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--poll-seconds", type=float, default=1.0)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--reconcile-once", action="store_true")
    args = parser.parse_args(); factory = session_factory(); worker = EvaluationWorker(factory); reconciler = EvaluationReconciler(factory)
    if args.reconcile_once:
        print(f"Reconciled {int(reconciler.reconcile_one())} evaluation run."); return
    while True:
        processed = worker.drain(args.worker_id, concurrency=args.concurrency)
        if args.once: print(f"Processed {processed} evaluation cases."); return
        if processed == 0:
            reconciler.reconcile_one(); time.sleep(max(.1, args.poll_seconds))


if __name__ == "__main__": main()
