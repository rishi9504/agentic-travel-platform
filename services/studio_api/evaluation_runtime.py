"""Durable materialization, short-lived credentials, and provider-neutral admission."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .evaluation_domain import transition_run
from .evaluation_observability import telemetry
from .models import CaseExecution, EvaluationCase, EvaluationRun


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


class DatasetCaseSource(Protocol):
    def page(self, dataset_version_id: str, after_ordinal: int, limit: int) -> list[EvaluationCase]: ...


class PostgresDatasetCaseSource:
    def __init__(self, factory): self.factory = factory

    def page(self, dataset_version_id, after_ordinal, limit):
        with self.factory() as db:
            return list(db.scalars(select(EvaluationCase).where(
                EvaluationCase.dataset_version_id == dataset_version_id,
                EvaluationCase.ordinal > after_ordinal,
            ).order_by(EvaluationCase.ordinal).limit(limit)))


class RunMaterializer:
    """Pages immutable cases and commits one replay-safe bounded batch at a time."""
    def __init__(self, factory, source=None, clock=lambda: datetime.now(timezone.utc)):
        self.factory, self.source, self.clock = factory, source or PostgresDatasetCaseSource(factory), clock

    def materialize_one(self):
        with self.factory.begin() as db:
            statement = select(EvaluationRun).where(EvaluationRun.state == "MATERIALIZING").order_by(EvaluationRun.created_at).limit(1)
            if db.bind.dialect.name == "postgresql": statement = statement.with_for_update(skip_locked=True)
            run = db.scalar(statement)
            if not run: return False
            if run.cancellation_requested or (run.deadline_at and self.clock() >= _utc(run.deadline_at)):
                transition_run(run, "CANCELLED" if run.cancellation_requested else "FAILED")
                run.materialization_error = None if run.cancellation_requested else "Run deadline exceeded during materialization"
                run.finished_at = self.clock(); return True
            batch_size = run.execution_policy["materialization_batch_size"]
            run_id, dataset_id, cursor = run.id, run.dataset_version_id, run.materialization_cursor
        cases = self.source.page(dataset_id, cursor, batch_size)
        with self.factory.begin() as db:
            run = db.get(EvaluationRun, run_id, with_for_update=db.bind.dialect.name == "postgresql")
            if not run or run.state != "MATERIALIZING": return True
            for case in cases:
                if not db.scalar(select(CaseExecution.id).where(CaseExecution.run_id == run.id, CaseExecution.case_id == case.id)):
                    db.add(CaseExecution(run_id=run.id, case_id=case.id, ordinal=case.ordinal,
                        logical_invocation_id=sha256(f"{run.id}:{case.id}:TARGET".encode()).hexdigest()))
            if cases:
                run.materialization_cursor = cases[-1].ordinal
                run.materialized_cases = min(run.total_cases, run.materialized_cases + len(cases))
            if not cases or run.materialized_cases >= run.total_cases:
                transition_run(run, "QUEUED")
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
    """In-memory deterministic token broker; only metadata belongs in evidence."""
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


class InMemoryRateLimitCoordinator:
    """Deterministic request/token buckets plus in-flight accounting per exact scope."""
    def __init__(self, provider=None, clock=lambda: datetime.now(timezone.utc)):
        self.provider, self.clock, self.state = provider or StaticQuotaProvider(), clock, {}

    def reserve(self, scope, estimated_tokens, priority="evaluation"):
        now, quota = self.clock(), self.provider.quota(scope)
        state = self.state.setdefault(scope, {"window": now, "requests": 0, "tokens": 0, "inflight": 0, "factor": 1.0})
        if now >= state["window"] + timedelta(minutes=1): state.update(window=now, requests=0, tokens=0)
        share = quota.utilization * (1 - quota.production_reserved_share if priority == "evaluation" else 1)
        if state["inflight"] >= quota.concurrent: return Admission(False, now + timedelta(seconds=1), "CONCURRENCY")
        if state["requests"] + 1 > quota.rpm * share: return Admission(False, state["window"] + timedelta(minutes=1), "RPM")
        if state["tokens"] + estimated_tokens > quota.tpm * share: return Admission(False, state["window"] + timedelta(minutes=1), "TPM")
        state["requests"] += 1; state["tokens"] += estimated_tokens; state["inflight"] += 1
        return Admission(True)

    def reconcile(self, scope, estimated_tokens, actual_tokens):
        state = self.state[scope]; state["tokens"] += actual_tokens - estimated_tokens; state["inflight"] = max(0, state["inflight"] - 1)

    def throttle(self, scope, retry_after_seconds):
        state = self.state.setdefault(scope, {"window": self.clock(), "requests": 0, "tokens": 0, "inflight": 0, "factor": 1.0})
        state["factor"] = max(.25, state["factor"] * .8)
        return self.clock() + timedelta(seconds=retry_after_seconds)

    def stable_success(self, scope):
        if scope in self.state: self.state[scope]["factor"] = min(1.0, self.state[scope]["factor"] + .05)
