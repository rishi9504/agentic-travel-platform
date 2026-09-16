"""Leased materialization, short-lived credentials, and hierarchical admission."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from threading import RLock
from typing import Protocol
from uuid import uuid4

from sqlalchemy import or_, select

from .evaluation_domain import transition_run
from .evaluation_observability import telemetry
from .models import CaseExecution, EvaluationCase, EvaluationExecutionGrant, EvaluationRun


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


@dataclass(frozen=True)
class DatasetPage:
    cases: tuple[EvaluationCase, ...]
    continuation_token: str | None


class DatasetCaseSource(Protocol):
    """Pages an immutable snapshot using an opaque, stable continuation token."""
    def page(self, dataset_version_id: str, continuation_token: str | None, limit: int) -> DatasetPage: ...


class PostgresDatasetCaseSource:
    def __init__(self, factory): self.factory = factory

    def page(self, dataset_version_id, continuation_token, limit):
        ordinal, case_id = (0, "")
        if continuation_token:
            ordinal_text, case_id = continuation_token.split(":", 1)
            ordinal = int(ordinal_text)
        with self.factory() as db:
            statement = select(EvaluationCase).where(
                EvaluationCase.dataset_version_id == dataset_version_id,
                or_(EvaluationCase.ordinal > ordinal,
                    (EvaluationCase.ordinal == ordinal) & (EvaluationCase.id > case_id)),
            ).order_by(EvaluationCase.ordinal, EvaluationCase.id).limit(limit)
            cases = tuple(db.scalars(statement))
        token = f"{cases[-1].ordinal}:{cases[-1].id}" if cases else continuation_token
        return DatasetPage(cases, token)


class RunMaterializer:
    """Single-owner, fenced materialization with external reads outside DB locks."""
    def __init__(self, factory, source=None, clock=lambda: datetime.now(timezone.utc), lease_seconds=30):
        self.factory, self.source, self.clock = factory, source or PostgresDatasetCaseSource(factory), clock
        self.lease_seconds = lease_seconds

    def _claim(self, owner):
        now = self.clock()
        with self.factory.begin() as db:
            statement = select(EvaluationRun).where(
                EvaluationRun.state == "MATERIALIZING",
                or_(EvaluationRun.materialization_owner.is_(None),
                    EvaluationRun.materialization_lease_expires_at < now),
            ).order_by(EvaluationRun.created_at).limit(1)
            if db.bind.dialect.name == "postgresql": statement = statement.with_for_update(skip_locked=True)
            run = db.scalar(statement)
            if not run: return None
            grant = db.scalar(select(EvaluationExecutionGrant).where(EvaluationExecutionGrant.run_id == run.id))
            expired = bool((run.deadline_at and now >= _utc(run.deadline_at)) or
                           (grant and now >= _utc(grant.deadline_at)))
            revoked = not grant or grant.revoked_at is not None
            if run.cancellation_requested or expired or revoked:
                transition_run(run, "CANCELLED" if run.cancellation_requested or revoked else "FAILED")
                run.materialization_error = None if run.cancellation_requested else "Execution authority expired during materialization"
                run.finished_at = now
                return False
            run.materialization_fence += 1
            run.materialization_owner = owner
            run.materialization_lease_expires_at = now + timedelta(seconds=self.lease_seconds)
            return (run.id, run.dataset_version_id, run.materialization_token,
                    run.execution_policy["materialization_batch_size"], run.materialization_fence)

    def materialize_one(self):
        owner = f"materializer-{uuid4()}"
        claim = self._claim(owner)
        if claim is None: return False
        if claim is False: return True
        run_id, dataset_id, token, batch_size, fence = claim
        try:
            page = self.source.page(dataset_id, token, batch_size)
        except Exception:
            with self.factory.begin() as db:
                run = db.get(EvaluationRun, run_id, with_for_update=db.bind.dialect.name == "postgresql")
                if run and run.materialization_owner == owner and run.materialization_fence == fence:
                    run.materialization_owner = None
                    run.materialization_lease_expires_at = None
                    run.materialization_error = "Dataset page read failed"
            raise

        now = self.clock()
        with self.factory.begin() as db:
            run = db.get(EvaluationRun, run_id, with_for_update=db.bind.dialect.name == "postgresql")
            if not run or run.state != "MATERIALIZING": return True
            if (run.materialization_owner != owner or run.materialization_fence != fence or
                    not run.materialization_lease_expires_at or now >= _utc(run.materialization_lease_expires_at)):
                telemetry.increment("evaluation_materialization_fence_rejections")
                return True
            grant = db.scalar(select(EvaluationExecutionGrant).where(EvaluationExecutionGrant.run_id == run.id))
            revoked = not grant or grant.revoked_at is not None
            expired = bool((grant and now >= _utc(grant.deadline_at)) or
                           (run.deadline_at and now >= _utc(run.deadline_at)))
            invalid = run.cancellation_requested or revoked or expired
            if invalid:
                transition_run(run, "CANCELLED" if run.cancellation_requested or revoked else "FAILED")
                run.finished_at = now
                run.materialization_owner = None
                run.materialization_lease_expires_at = None
                return True
            case_ids = [case.id for case in page.cases]
            existing = set(db.scalars(select(CaseExecution.case_id).where(
                CaseExecution.run_id == run.id, CaseExecution.case_id.in_(case_ids)))) if case_ids else set()
            inserted = 0
            for case in page.cases:
                if case.id not in existing:
                    db.add(CaseExecution(run_id=run.id, case_id=case.id, ordinal=case.ordinal,
                        logical_invocation_id=sha256(f"{run.id}:{case.id}:TARGET".encode()).hexdigest()))
                    existing.add(case.id); inserted += 1
            db.flush()
            run.materialized_cases += inserted
            committed = run.materialized_cases
            run.materialization_token = page.continuation_token
            run.materialization_cursor = page.cases[-1].ordinal if page.cases else run.materialization_cursor
            run.materialization_owner = None
            run.materialization_lease_expires_at = None
            run.materialization_error = None
            if committed == run.total_cases:
                transition_run(run, "QUEUED")
                run.next_reconcile_at = now
            elif not page.cases:
                transition_run(run, "FAILED")
                run.materialization_error = f"Dataset ended after {committed} of {run.total_cases} cases"
                run.finished_at = now
            telemetry.increment("evaluation_materialization_batches", state=run.state)
            return True


@dataclass(frozen=True)
class Credential:
    secret: str
    source: str
    version: str
    expires_at: datetime


class CredentialProvider(Protocol):
    def get(self, target_id: str, force_refresh: bool = False) -> Credential: ...
    def invalidate(self, target_id: str) -> None: ...


class RotatingFakeCredentialProvider:
    """Process-local deterministic broker; raw credentials are never persisted."""
    def __init__(self, clock=lambda: datetime.now(timezone.utc), lifetime_seconds=60, skew_seconds=5):
        self.clock, self.lifetime, self.skew = clock, lifetime_seconds, skew_seconds
        self.cache, self.issue_count = {}, 0

    def get(self, target_id, force_refresh=False):
        item = self.cache.get(target_id); now = self.clock()
        if force_refresh or not item or item.expires_at <= now + timedelta(seconds=self.skew):
            self.issue_count += 1
            item = Credential(f"ephemeral-{self.issue_count}", "fake-workload-identity", str(self.issue_count), now + timedelta(seconds=self.lifetime))
            self.cache[target_id] = item
        return item

    def invalidate(self, target_id): self.cache.pop(target_id, None)


@dataclass(frozen=True)
class Quota:
    rpm: int = 1000000
    tpm: int = 1000000000
    concurrent: int = 1000
    utilization: float = .65
    production_reserved_share: float = .20


class ProviderQuotaProvider(Protocol):
    def quota(self, scope: tuple[str, ...]) -> Quota: ...


class StaticQuotaProvider:
    def __init__(self, value=Quota()): self.value = value
    def quota(self, scope): return self.value


@dataclass(frozen=True)
class Admission:
    admitted: bool
    not_before: datetime | None = None
    reason: str | None = None
    reservation_id: str | None = None


@dataclass
class _Reservation:
    scopes: tuple[tuple[str, ...], ...]
    estimated_tokens: int
    active: bool = True


class RateLimitCoordinator(Protocol):
    """Atomic multi-scope contract; shared adapters may implement it later."""
    def reserve(self, scopes, estimated_tokens: int, priority: str = "evaluation") -> Admission: ...
    def release(self, reservation_id: str, actual_tokens: int | None = None) -> None: ...
    def throttle(self, scope, retry_after_seconds: float) -> datetime: ...
    def stable_success(self, scope) -> None: ...


class InMemoryRateLimitCoordinator:
    """Thread-safe deterministic adapter. It does not enforce quotas cluster-wide."""
    def __init__(self, provider=None, clock=lambda: datetime.now(timezone.utc), stable_window_seconds=30):
        self.provider, self.clock = provider or StaticQuotaProvider(), clock
        self.stable_window = timedelta(seconds=stable_window_seconds)
        self.state, self.reservations, self._lock = {}, {}, RLock()

    @staticmethod
    def hierarchy(scope, worker="process"):
        provider, account, region, model, tenant, run_id = scope
        parent = ("provider", provider, account, region, model)
        return (parent, ("tenant", *parent[1:], tenant), ("run", *parent[1:], tenant, run_id), ("worker", worker))

    def _state(self, scope, now):
        state = self.state.setdefault(tuple(scope), {"window": now, "requests": 0, "tokens": 0,
            "inflight": 0, "factor": 1.0, "last_throttle": None})
        if now >= state["window"] + timedelta(minutes=1):
            state.update(window=now, requests=0, tokens=0)
        return state

    def reserve(self, scopes, estimated_tokens, priority="evaluation"):
        if scopes and isinstance(scopes[0], str):
            scopes = self.hierarchy(tuple(scopes)) if len(scopes) == 6 else (tuple(scopes),)
        scopes = tuple(tuple(scope) for scope in scopes)
        now, touched = self.clock(), []
        with self._lock:
            try:
                for scope in scopes:
                    quota, state = self.provider.quota(scope), self._state(scope, now)
                    reserve_share = (1 - quota.production_reserved_share) if priority == "evaluation" and scope[0] == "provider" else 1
                    capacity = quota.utilization * reserve_share * state["factor"]
                    reason = None
                    if state["inflight"] + 1 > quota.concurrent * capacity: reason = "CONCURRENCY"
                    elif state["requests"] + 1 > quota.rpm * capacity: reason = "RPM"
                    elif state["tokens"] + estimated_tokens > quota.tpm * capacity: reason = "TPM"
                    if reason:
                        for prior in touched:
                            prior["requests"] -= 1; prior["tokens"] -= estimated_tokens; prior["inflight"] -= 1
                        retry = now + timedelta(seconds=1) if reason == "CONCURRENCY" else state["window"] + timedelta(minutes=1)
                        return Admission(False, retry, reason)
                    state["requests"] += 1; state["tokens"] += estimated_tokens; state["inflight"] += 1
                    touched.append(state)
            except Exception:
                for prior in touched:
                    prior["requests"] -= 1; prior["tokens"] -= estimated_tokens; prior["inflight"] -= 1
                raise
            reservation_id = str(uuid4())
            self.reservations[reservation_id] = _Reservation(scopes, estimated_tokens)
            return Admission(True, reservation_id=reservation_id)

    def release(self, reservation_id, actual_tokens=None):
        with self._lock:
            reservation = self.reservations.get(reservation_id)
            if not reservation or not reservation.active: return
            for scope in reservation.scopes:
                state = self.state[scope]
                if actual_tokens is not None:
                    state["tokens"] = max(0, state["tokens"] + actual_tokens - reservation.estimated_tokens)
                state["inflight"] = max(0, state["inflight"] - 1)
            reservation.active = False

    def reconcile(self, scope, estimated_tokens, actual_tokens):
        """Compatibility helper for callers using the original one-scope API."""
        scopes = self.hierarchy(tuple(scope)) if len(scope) == 6 else (tuple(scope),)
        with self._lock:
            match = next((key for key, item in reversed(tuple(self.reservations.items()))
                          if item.active and item.scopes == scopes and item.estimated_tokens == estimated_tokens), None)
        if match: self.release(match, actual_tokens)

    def throttle(self, scope, retry_after_seconds):
        scope, now = tuple(scope), self.clock()
        with self._lock:
            state = self._state(scope, now)
            state["factor"] = max(.25, state["factor"] * .8)
            state["last_throttle"] = now
        return now + timedelta(seconds=max(0, retry_after_seconds))

    def stable_success(self, scope):
        scope, now = tuple(scope), self.clock()
        with self._lock:
            state = self._state(scope, now)
            if state["last_throttle"] and now - state["last_throttle"] >= self.stable_window:
                state["factor"] = min(1.0, state["factor"] + .05)
                state["last_throttle"] = now
