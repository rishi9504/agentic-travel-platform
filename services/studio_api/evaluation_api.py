"""Authorization-safe REST surface for evaluation assets, runs, and evidence."""
from datetime import datetime, timezone
import os
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import exists, select, or_, and_

from . import authorization as auth, domain, evaluation_domain as evaluation
from .errors import DomainError
from .artifacts import LocalArtifactStore
from .evaluation_observability import telemetry
from .models import (
    AgentVersion, CaseExecution, DatasetVersion, EvaluationCase, EvaluationDataset,
    EvaluationArtifact, EvaluationExecutionGrant, EvaluationResult, EvaluationRun, EvaluationSuite, EvaluationSuiteVersion,
    EvaluatorDefinition, EvaluatorVersion, ExecutionAttempt, RunMetric, SuiteEvaluator, QualityObservation,
)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DatasetInput(Input):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    purpose: Literal["DEVELOPMENT", "REGRESSION", "HOLDOUT", "CERTIFICATION"]
    visibility: Literal["VISIBLE", "HIDDEN"]


class CaseInput(Input):
    case_key: str = Field(min_length=1, max_length=200)
    input: dict
    reference: dict | None = None
    metadata: dict = Field(default_factory=dict)


class CasesInput(Input):
    cases: list[CaseInput] = Field(min_length=1, max_length=1000)


class NamedInput(Input):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""


class EvaluatorVersionInput(Input):
    metric_key: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,99}$")
    family: Literal["DETERMINISTIC", "LLM_JUDGE", "TRAJECTORY", "SAFETY", "RUN_AGGREGATE"]
    configuration: dict = Field(default_factory=dict)
    requires_reference: bool = False
    visibility: Literal["VISIBLE", "HIDDEN"] = "VISIBLE"
    severity: Literal["INFO", "WARNING", "CRITICAL"] = "WARNING"
    adapter_key: str = Field(min_length=1, max_length=100)


class SuiteVersionInput(Input):
    evaluator_version_ids: list[str] = Field(min_length=1, max_length=100)
    aggregation: dict = Field(default_factory=lambda: {"method": "mean", "missing": "exclude_and_report"})


class RunInput(Input):
    context_revision_id: str | None = None
    target_version_id: str
    dataset_version_id: str
    suite_version_id: str
    baseline_run_id: str | None = None
    execution_policy: dict | None = None
    invocation_adapter_key: str = "fake.agent_version.v1"
    invocation_configuration: dict = Field(default_factory=lambda: {"fixture": "deterministic-v1"})


class MetricOutput(BaseModel):
    id: str
    metric_key: str
    value: float
    decimal_value: float | None = None
    sample_count: int
    aggregation: str
    unit: str | None = None
    provenance: dict
    created_at: datetime


class RunOutput(BaseModel):
    id: str
    target_type: str
    target_version_id: str
    agent_id: str
    state: str
    classification: str
    submitted_by: str
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    certification_summary: str | None = None
    dataset_version_id: str | None = None
    suite_version_id: str | None = None
    baseline_run_id: str | None = None
    snapshot_hash: str | None = None
    execution_policy: dict | None = None
    invocation_adapter_key: str | None = None
    context_revision_id: str | None = None
    cancellation_requested: bool | None = None
    evidence_eligibility: str | None = None
    quality_observations_published: bool | None = None
    total_cases: int | None = None
    materialized_cases: int | None = None
    materialization_cursor: int | None = None
    completed_cases: int | None = None
    failed_cases: int | None = None
    metrics: list[MetricOutput] = Field(default_factory=list)
    comparison: list[dict] | None = None


def values(obj, exclude=()):
    result = {column.name: getattr(obj, column.name) for column in obj.__table__.columns if column.name not in exclude}
    return {key: value.replace(tzinfo=timezone.utc) if isinstance(value, datetime) and value.tzinfo is None else value for key, value in result.items()}


def create_router(session, principal):
    router = APIRouter(tags=["Evaluation"])
    artifact_store = LocalArtifactStore(os.getenv("STUDIO_ARTIFACT_DIR", ".evaluation-artifacts"))

    def hidden_allowed(db, actor): return evaluation.can_read_hidden(db, actor)
    def dataset_or_404(db, actor, id):
        obj = db.get(EvaluationDataset, id)
        if obj is None or (obj.visibility == "HIDDEN" and not hidden_allowed(db, actor)): raise DomainError("Resource not found", 404)
        return obj
    def dataset_version_or_404(db, actor, id):
        obj = db.get(DatasetVersion, id)
        if obj is None: raise DomainError("Resource not found", 404)
        dataset_or_404(db, actor, obj.dataset_id)
        auth.require_any_scope(db, actor, "evaluation.summary.read"); return obj
    def evaluator_version_or_404(db, actor, id):
        obj = db.get(EvaluatorVersion, id)
        if obj is None or (obj.visibility == "HIDDEN" and not hidden_allowed(db, actor)): raise DomainError("Resource not found", 404)
        auth.require_any_scope(db, actor, "evaluation.summary.read")
        return obj
    def suite_version_or_404(db, actor, id):
        obj = db.get(EvaluationSuiteVersion, id)
        if obj is None or (obj.visibility == "HIDDEN" and not hidden_allowed(db, actor)): raise DomainError("Resource not found", 404)
        auth.require_any_scope(db, actor, "evaluation.summary.read"); return obj

    @router.post("/evaluation-datasets", status_code=201)
    def create_dataset(body: DatasetInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return values(evaluation.create_dataset(db, actor, body.name, body.description, body.purpose, body.visibility))

    @router.get("/evaluation-datasets")
    def datasets(offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require_any_scope(db, actor, "evaluation.summary.read")
        query = select(EvaluationDataset)
        if not hidden_allowed(db, actor): query = query.where(EvaluationDataset.visibility == "VISIBLE")
        return [values(x) for x in db.scalars(query.order_by(EvaluationDataset.created_at, EvaluationDataset.id).offset(offset).limit(limit))]

    @router.get("/evaluation-datasets/{id}")
    def dataset(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require_any_scope(db, actor, "evaluation.summary.read")
        obj = dataset_or_404(db, actor, id)
        versions = db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id == id).order_by(DatasetVersion.number)).all()
        return {**values(obj), "versions": [values(v) for v in versions]}

    @router.post("/evaluation-datasets/{id}/versions", status_code=201)
    def create_dataset_version(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return values(evaluation.create_dataset_version(db, actor, id))

    @router.post("/dataset-versions/{id}/cases", status_code=201)
    def add_cases(id: str, body: CasesInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return [values(evaluation.add_case(db, actor, id, c.case_key, c.input, c.reference, c.metadata)) for c in body.cases]

    @router.get("/dataset-versions")
    def dataset_versions(status: Literal["PUBLISHED","DRAFT","ALL"] = "PUBLISHED", dataset_id: str | None = None, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require_any_scope(db, actor, "evaluation.summary.read")
        statement = select(DatasetVersion, EvaluationDataset).join(EvaluationDataset)
        if status != "ALL": statement = statement.where(DatasetVersion.status == status)
        if dataset_id: statement = statement.where(DatasetVersion.dataset_id == dataset_id)
        if not hidden_allowed(db, actor): statement = statement.where(EvaluationDataset.visibility == "VISIBLE")
        rows = db.execute(statement.order_by(EvaluationDataset.name, DatasetVersion.number, DatasetVersion.id).offset(offset).limit(limit)).all()
        return [{**values(version), "dataset_name": dataset.name, "purpose": dataset.purpose, "visibility": dataset.visibility} for version, dataset in rows]

    @router.get("/dataset-versions/{id}/cases")
    def cases(id: str, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        dataset_version_or_404(db, actor, id)
        rows = db.scalars(select(EvaluationCase).where(EvaluationCase.dataset_version_id == id).order_by(EvaluationCase.ordinal).offset(offset).limit(limit)).all()
        return [values(x) for x in rows]

    @router.post("/dataset-versions/{id}/publish")
    def publish_dataset(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return values(evaluation.publish_dataset_version(db, actor, id))

    @router.post("/evaluators", status_code=201)
    def create_evaluator(body: NamedInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return values(evaluation.create_evaluator(db, actor, body.name, body.description))

    @router.get("/evaluators")
    def evaluators(offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require_any_scope(db, actor, "evaluation.summary.read")
        query = select(EvaluatorDefinition)
        if not hidden_allowed(db, actor):
            query = query.where(or_(exists(select(EvaluatorVersion.id).where(
                EvaluatorVersion.evaluator_id == EvaluatorDefinition.id,
                EvaluatorVersion.visibility == "VISIBLE")),
                and_(EvaluatorDefinition.created_by==actor.name,
                     ~exists(select(EvaluatorVersion.id).where(EvaluatorVersion.evaluator_id==EvaluatorDefinition.id)))))
        return [values(x) for x in db.scalars(query.order_by(EvaluatorDefinition.created_at,EvaluatorDefinition.id).offset(offset).limit(limit))]

    @router.post("/evaluators/{id}/versions", status_code=201)
    def create_evaluator_version(id: str, body: EvaluatorVersionInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return values(evaluation.create_evaluator_version(db, actor, id, **body.model_dump()))

    @router.get("/evaluator-versions")
    def evaluator_versions(evaluator_id: str | None = None, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require_any_scope(db, actor, "evaluation.summary.read")
        query = select(EvaluatorVersion)
        if evaluator_id: query = query.where(EvaluatorVersion.evaluator_id == evaluator_id)
        if not hidden_allowed(db, actor): query = query.where(EvaluatorVersion.visibility == "VISIBLE")
        return [values(x) for x in db.scalars(query.order_by(EvaluatorVersion.created_at,EvaluatorVersion.id).offset(offset).limit(limit))]

    @router.get("/evaluator-versions/{id}")
    def evaluator_version(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return values(evaluator_version_or_404(db, actor, id))

    @router.post("/evaluation-suites", status_code=201)
    def create_suite(body: NamedInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return values(evaluation.create_suite(db, actor, body.name, body.description))

    @router.get("/evaluation-suites")
    def suites(offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require_any_scope(db, actor, "evaluation.summary.read")
        query = select(EvaluationSuite)
        if not hidden_allowed(db, actor):
            query = query.where(or_(exists(select(EvaluationSuiteVersion.id).where(
                EvaluationSuiteVersion.suite_id == EvaluationSuite.id,
                EvaluationSuiteVersion.visibility == "VISIBLE")),
                and_(EvaluationSuite.created_by==actor.name,
                     ~exists(select(EvaluationSuiteVersion.id).where(EvaluationSuiteVersion.suite_id==EvaluationSuite.id)))))
        return [values(x) for x in db.scalars(query.order_by(EvaluationSuite.created_at,EvaluationSuite.id).offset(offset).limit(limit))]

    @router.post("/evaluation-suites/{id}/versions", status_code=201)
    def create_suite_version(id: str, body: SuiteVersionInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return values(evaluation.create_suite_version(db, actor, id, body.evaluator_version_ids, body.aggregation))

    @router.get("/evaluation-suite-versions")
    def suite_versions(suite_id: str | None = None, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require_any_scope(db, actor, "evaluation.summary.read")
        query = select(EvaluationSuiteVersion)
        if suite_id: query = query.where(EvaluationSuiteVersion.suite_id == suite_id)
        if not hidden_allowed(db, actor): query = query.where(EvaluationSuiteVersion.visibility == "VISIBLE")
        return [suite_view(db, x) for x in db.scalars(query.order_by(EvaluationSuiteVersion.created_at,EvaluationSuiteVersion.id).offset(offset).limit(limit))]

    @router.get("/evaluation-suite-versions/{id}")
    def suite_version(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return suite_view(db, suite_version_or_404(db, actor, id))

    @router.post("/evaluation-runs", status_code=202, response_model=RunOutput, response_model_exclude_none=True)
    def submit(body: RunInput, idempotency_key: str = Header(min_length=1, max_length=200, alias="Idempotency-Key"), db=Depends(session, scope="function"), actor=Depends(principal)):
        run = evaluation.submit_run(db, actor, idempotency_key=idempotency_key, **body.model_dump())
        return run_summary(db, actor, run)

    @router.get("/versions/{id}/evaluation-runs", response_model=list[RunOutput], response_model_exclude_none=True)
    def runs(id: str, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100), db=Depends(session, scope="function"), actor=Depends(principal)):
        version = domain.get(db, AgentVersion, id); auth.require(db, actor, "evaluation.summary.read", version.agent_id)
        rows = db.scalars(select(EvaluationRun).where(EvaluationRun.target_version_id == id).order_by(EvaluationRun.created_at.desc(),EvaluationRun.id.desc()).offset(offset).limit(limit)).all()
        return [run_summary(db, actor, row) for row in rows]

    @router.get("/evaluator-plugins")
    def plugins(db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require_any_scope(db, actor, "evaluation.summary.read")
        from .evaluator_metadata import metadata
        return metadata()

    @router.get("/evaluation-runs", response_model=list[RunOutput], response_model_exclude_none=True)
    def workspace_runs(offset:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100),
                       db=Depends(session, scope="function"),actor=Depends(principal)):
        ids=auth.readable_agent_ids(db,actor,"evaluation.summary.read")
        query=select(EvaluationRun)
        if ids is not None:query=query.where(EvaluationRun.agent_id.in_(ids))
        rows=db.scalars(query.order_by(EvaluationRun.created_at.desc(),EvaluationRun.id.desc()).offset(offset).limit(limit))
        return [run_summary(db,actor,row) for row in rows]

    @router.get("/evaluation-runs/{id}/artifacts")
    def artifacts(id:str,offset:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100),
                  db=Depends(session, scope="function"),actor=Depends(principal)):
        run=domain.get(db,EvaluationRun,id)
        permission="evaluation.hidden.detail.read" if run.classification=="HIDDEN" else "evaluation.visible.detail.read"
        auth.require(db,actor,permission,run.agent_id)
        query=select(EvaluationArtifact).where(EvaluationArtifact.run_id==id)
        if "evaluation.hidden.detail.read" not in auth.permissions(db,actor,run.agent_id):query=query.where(EvaluationArtifact.visibility=="VISIBLE")
        return [values(item,exclude=("store_key",)) for item in db.scalars(
            query.order_by(EvaluationArtifact.created_at,EvaluationArtifact.id).offset(offset).limit(limit))]

    @router.get("/evaluation-runs/{id}", response_model=RunOutput, response_model_exclude_none=True)
    def run(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        obj = domain.get(db, EvaluationRun, id); auth.require(db, actor, "evaluation.summary.read", obj.agent_id)
        return run_summary(db, actor, obj, include_comparison=True)

    @router.get("/evaluation-runs/{id}/cases")
    def run_cases(id: str, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        run = domain.get(db, EvaluationRun, id)
        permission = "evaluation.hidden.detail.read" if run.classification == "HIDDEN" else "evaluation.visible.detail.read"
        auth.require(db, actor, permission, run.agent_id)
        rows = db.scalars(select(CaseExecution).where(CaseExecution.run_id == id).order_by(CaseExecution.ordinal).offset(offset).limit(limit)).all()
        return [case_view(db, row) for row in rows]

    @router.post("/evaluation-runs/{id}/cancel", response_model=RunOutput, response_model_exclude_none=True)
    def cancel(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return run_summary(db, actor, evaluation.cancel_run(db, actor, id))

    @router.post("/evaluation-runs/{id}/execution-grant/revoke")
    def revoke_execution_grant(id: str, body: NamedInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        run = domain.get(db, EvaluationRun, id); auth.require(db, actor, "policy.override", run.agent_id)
        grant = db.scalar(select(EvaluationExecutionGrant).where(EvaluationExecutionGrant.run_id == run.id))
        if grant is None: raise DomainError("Resource not found", 404)
        if grant.revoked_at is None:
            grant.revoked_at, grant.revoked_by, grant.revocation_reason = datetime.now(timezone.utc), actor.name, body.description or body.name
            if run.state not in {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED", "CANCELLING"}:
                evaluation.transition_run(run, "CANCELLING"); run.cancellation_requested = True
            run.next_reconcile_at = datetime.now(timezone.utc)
            domain.audit(db, actor, "evaluation.execution_grant.revoked", run, agent_id=run.agent_id, classification=run.classification)
        return {"run_id": run.id, "revoked": True, "revoked_at": grant.revoked_at}

    @router.get("/evaluation-artifacts/{id}")
    def artifact(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        item = domain.get(db, EvaluationArtifact, id); run = domain.get(db, EvaluationRun, item.run_id)
        permission = "evaluation.hidden.detail.read" if item.visibility == "HIDDEN" or run.classification == "HIDDEN" else "evaluation.visible.detail.read"
        auth.require(db, actor, permission, run.agent_id)
        content = artifact_store.get(item.store_key)
        import hashlib
        if len(content) != item.size_bytes or hashlib.sha256(content).hexdigest() != item.content_hash:
            raise DomainError("Artifact integrity verification failed", 409)
        return Response(content, media_type=item.media_type, headers={"ETag": item.content_hash})

    @router.get("/evaluation-operations/metrics")
    def operational_metrics(db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require_any_scope(db, actor, "evaluation.run.recover")
        return telemetry.snapshot()

    return router


def suite_view(db, obj):
    result = values(obj)
    result["suite_name"] = db.get(EvaluationSuite, obj.suite_id).name
    links = db.scalars(select(SuiteEvaluator).where(SuiteEvaluator.suite_version_id == obj.id).order_by(SuiteEvaluator.ordinal)).all()
    result["evaluator_version_ids"] = [link.evaluator_version_id for link in links]
    return result


def run_summary(db, actor, run, include_comparison=False):
    hidden_reveal = run.classification != "HIDDEN" or "evaluation.certification.read" in auth.permissions(db, actor, run.agent_id)
    base = {"id": run.id, "target_type": run.target_type, "target_version_id": run.target_version_id, "agent_id": run.agent_id,
            "state": run.state, "classification": run.classification, "submitted_by": run.submitted_by,
            "created_at": run.created_at, "started_at": run.started_at, "finished_at": run.finished_at}
    if not hidden_reveal:
        return {**base, "certification_summary": "RESTRICTED", "metrics": [], "comparison": None}
    if include_comparison and run.baseline_run_id:
        baseline = domain.get(db, EvaluationRun, run.baseline_run_id)
        auth.require(db, actor, "evaluation.summary.read", baseline.agent_id)
    metrics = [values(x) for x in db.scalars(select(RunMetric).where(RunMetric.run_id == run.id).order_by(RunMetric.metric_key))]
    detail = {"context_revision_id":run.context_revision_id,"cancellation_requested":run.cancellation_requested,
              "evidence_eligibility":"POLICY_ASSESSMENT_REQUIRED",
              "quality_observations_published":bool(db.scalar(select(QualityObservation.id).where(QualityObservation.run_id==run.id).limit(1))),
              "dataset_version_id": run.dataset_version_id, "suite_version_id": run.suite_version_id,
              "baseline_run_id": run.baseline_run_id, "snapshot_hash": run.snapshot_hash,
              "execution_policy": run.execution_policy, "invocation_adapter_key": run.invocation_adapter_key,
              "total_cases": run.total_cases, "materialized_cases": run.materialized_cases,
              "materialization_cursor": run.materialization_cursor, "completed_cases": run.completed_cases, "failed_cases": run.failed_cases,
              "metrics": metrics, "comparison": evaluation.metric_comparison(db, run) if include_comparison else None}
    return {**base, **detail}


def case_view(db, case):
    source = db.get(EvaluationCase, case.case_id)
    results = db.scalars(select(EvaluationResult).where(EvaluationResult.case_execution_id == case.id).order_by(EvaluationResult.metric_key)).all()
    attempts = db.scalars(select(ExecutionAttempt).where(ExecutionAttempt.case_execution_id == case.id).order_by(ExecutionAttempt.number)).all()
    execution = case.execution_snapshot or {}
    return {"id": case.id, "case_key": source.case_key, "ordinal": case.ordinal, "state": case.state,
            "input": source.input, "reference": source.reference, "metadata": source.case_metadata,
            "output": execution.get("output"), "trajectory": execution.get("trajectory"),
            "latency_ms": execution.get("latency_ms"), "trace_id": execution.get("trace_id"), "correlation_id": execution.get("correlation_id"),
            "error_category": case.error_category, "error_message": case.error_message,
            "results": [values(x) for x in results], "attempts": [values(x) for x in attempts]}
