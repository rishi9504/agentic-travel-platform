"""Separate coarse summaries and privileged detail contracts for hidden evidence."""
from datetime import datetime
from typing import Literal
from fastapi import APIRouter, Depends, Header, Query
from pydantic import Field
from sqlalchemy import select
from . import authorization as auth, domain, promotion_domain as promotion, evaluation_domain
from .evaluation_api import values
from .models import Agent, AgentVersion, PromotionRequest
from .promotion_models import (PromotionPolicyVersion, PolicyEvaluation, CertificationRecord, CertificationEvent,
    PromotionException, CertificationLimit, PolicyEvaluationEvent)
from .promotion_policy import Strict, PolicyDocument


class PolicyInput(Strict):
    name: str = Field(min_length=1, max_length=200)
    document: PolicyDocument


class ActivationInput(Strict):
    invalidate_previous: bool = False


class RiskInput(Strict):
    risk: Literal["LOW", "MEDIUM", "HIGH"]


class ReasonInput(Strict):
    reason: str = Field(min_length=1, max_length=4000)


class ExceptionInput(ReasonInput):
    assessment_id: str
    gate_ids: list[str] = Field(min_length=1, max_length=100)
    expires_at: datetime


class CertificationLaunchInput(Strict):
    dataset_version_id: str
    suite_version_id: str


class LimitInput(Strict):
    attempts: int = Field(ge=1, le=100)
    window_seconds: int = Field(default=86400, ge=3600, le=31536000)


class PolicySummary(Strict):
    id: str
    number: int
    status: str


class AssessmentSummary(Strict):
    id: str
    request_id: str
    status: str
    restricted: bool


class AssessmentDetail(AssessmentSummary):
    policy_version_id: str | None
    fingerprint: str
    evidence: dict
    gates: list[dict]
    valid_until: datetime
    original_outcome: str
    events: list[dict]


class ApprovalReadiness(Strict):
    can_approve: bool
    blocker: str | None
    required_reviews: list[str]


class CertificateSummary(Strict):
    id: str
    version_id: str
    status: str
    expires_at: datetime


def create_router(session, principal):
    router = APIRouter(tags=["Promotion policy and certification"])

    def version_read(db, actor, id, permission="promotion.read"):
        version = db.get(AgentVersion, id)
        if not version: raise domain.DomainError("Resource not found", 404)
        auth.require(db, actor, permission, version.agent_id)
        return version

    def assessment_read(db, actor, id):
        row = db.get(PolicyEvaluation, id)
        if not row: raise domain.DomainError("Resource not found", 404)
        request = db.get(PromotionRequest, row.request_id)
        version = version_read(db, actor, request.version_id)
        return row, request, version

    def summary(db, actor, row, request, version):
        restricted = row.hidden and "evaluation.hidden.detail.read" not in auth.permissions(db, actor, version.agent_id)
        policy = db.get(PromotionPolicyVersion, row.policy_version_id) if row.policy_version_id else None
        if policy:
            promotion._lock_runs(db, promotion._run_ids(PolicyDocument.model_validate(policy.document), promotion._selection(row.evidence)))
        status = promotion.observe_assessment(db, row, request, version)
        return {"id": row.id, "request_id": row.request_id, "status": status, "restricted": restricted}

    @router.get("/promotions/{id}/readiness", response_model=ApprovalReadiness)
    def readiness(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        request = db.get(PromotionRequest, id)
        if not request: raise domain.DomainError("Resource not found", 404)
        version = version_read(db, actor, request.version_id)
        required = []
        # Required review stages are only expanded for privileged readers.
        if "evaluation.hidden.detail.read" in auth.permissions(db, actor, version.agent_id):
            policy = promotion._policy(db, request, version)
            if policy: required = policy.document["required_reviews"]
        try:
            domain.decide(db, id, "APPROVED", "Readiness preview", actor, preview=True)
        except domain.DomainError as exc:
            return {"can_approve": False, "blocker": exc.message, "required_reviews": required}
        return {"can_approve": True, "blocker": None, "required_reviews": required}

    @router.post("/promotion-policies", response_model=PolicySummary, status_code=201)
    def publish(body: PolicyInput, idempotency_key: str = Header(min_length=1, max_length=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        row = promotion.create_once(db, actor, "policy.publish", idempotency_key, body.model_dump(mode="json"), PromotionPolicyVersion,
            "promotion.policy.manage", lambda: promotion.publish_policy(db, actor, body.name, body.document.model_dump(mode="json")))
        return {"id": row.id, "number": row.number, "status": "PUBLISHED"}

    @router.get("/promotion-policies", response_model=list[PolicySummary])
    def policies(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100), db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require_any_scope(db, actor, "promotion.policy.read")
        return [{"id": row.id, "number": row.number, "status": "REVOKED" if row.revoked_at else "PUBLISHED"}
                for row in db.scalars(select(PromotionPolicyVersion).order_by(PromotionPolicyVersion.created_at, PromotionPolicyVersion.id).offset(offset).limit(limit))]

    @router.get("/promotion-policies/{id}/detail")
    def policy_detail(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require(db, actor, "evaluation.hidden.detail.read")
        row = db.get(PromotionPolicyVersion, id)
        if not row: raise domain.DomainError("Resource not found", 404)
        return values(row)

    @router.post("/promotion-policies/{id}/activate", response_model=PolicySummary)
    def activate(id: str, body: ActivationInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        row = promotion.activate_policy(db, actor, id, body.invalidate_previous)
        return {"id": row.id, "number": row.number, "status": "ACTIVE"}

    @router.post("/promotion-policies/{id}/revoke", response_model=PolicySummary)
    def revoke_policy(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        row = promotion.revoke_policy(db, actor, id)
        return {"id": row.id, "number": row.number, "status": "REVOKED"}

    @router.post("/versions/{id}/governed-risk")
    def risk(id: str, body: RiskInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        row = promotion.approve_risk(db, actor, id, body.risk)
        return {"version_id": row.version_id, "risk": row.risk}

    @router.post("/promotions/{id}/assess", response_model=AssessmentSummary, status_code=201)
    def assess(id: str, idempotency_key: str = Header(min_length=1, max_length=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        request = db.get(PromotionRequest, id)
        if not request: raise domain.DomainError("Resource not found", 404)
        version = version_read(db, actor, request.version_id, "promotion.assess")
        row = promotion.create_once(db, actor, "policy.assess", idempotency_key, {"request_id": id}, PolicyEvaluation,
            "promotion.assess", lambda: promotion.assess(db, actor, id), version.agent_id)
        row, request, version = assessment_read(db, actor, row.id)
        return summary(db, actor, row, request, version)

    @router.get("/promotions/{id}/assessments", response_model=list[AssessmentSummary])
    def assessments(id: str, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        request = db.get(PromotionRequest, id)
        if not request: raise domain.DomainError("Resource not found", 404)
        version = version_read(db, actor, request.version_id)
        rows = db.scalars(select(PolicyEvaluation).where(PolicyEvaluation.request_id == id).order_by(PolicyEvaluation.created_at.desc(), PolicyEvaluation.id.desc()).offset(offset).limit(limit)).all()
        # Acquire the union in canonical order before shaping several historical assessments.
        ids = []
        for row in rows:
            if row.policy_version_id:
                p = db.get(PromotionPolicyVersion, row.policy_version_id)
                ids += promotion._run_ids(PolicyDocument.model_validate(p.document), promotion._selection(row.evidence))
        promotion._lock_runs(db, ids)
        return [summary(db, actor, row, request, version) for row in rows]

    @router.get("/policy-assessments/{id}/detail", response_model=AssessmentDetail)
    def assessment_detail(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        row, request, version = assessment_read(db, actor, id)
        if row.hidden: auth.require(db, actor, "evaluation.hidden.detail.read", version.agent_id)
        result = summary(db, actor, row, request, version)
        events = db.scalars(select(PolicyEvaluationEvent).where(PolicyEvaluationEvent.assessment_id == id)
                            .order_by(PolicyEvaluationEvent.created_at).limit(100))
        return {**result, "policy_version_id": row.policy_version_id,
                "fingerprint": row.fingerprint, "evidence": row.evidence, "gates": row.gates,
                "valid_until": promotion.aware(row.valid_until), "original_outcome": row.outcome,
                "events": [values(event) for event in events]}

    @router.post("/versions/{id}/certification-runs", status_code=202)
    def launch(id: str, body: CertificationLaunchInput, idempotency_key: str = Header(min_length=1, max_length=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        version = version_read(db, actor, id, "evaluation.certification.run")
        from .models import DatasetVersion, EvaluationDataset
        dataset = db.get(DatasetVersion, body.dataset_version_id)
        if not dataset or db.get(EvaluationDataset, dataset.dataset_id).visibility != "HIDDEN":
            raise domain.DomainError("CERTIFICATION_DATASET_REQUIRED", 422)
        run = evaluation_domain.submit_run(db, actor, version.id, body.dataset_version_id, body.suite_version_id, idempotency_key)
        return {"id": run.id, "version_id": version.id, "status": "PENDING"}

    @router.put("/agents/{id}/certification-limit")
    def limits(id: str, body: LimitInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db); auth.require(db, actor, "promotion.policy.manage", id)
        from .models import Agent
        agent = domain.get(db, Agent, id)
        row = db.get(CertificationLimit, id)
        if not row: row = CertificationLimit(agent_id=id); db.add(row)
        row.attempts, row.window_seconds = body.attempts, body.window_seconds
        promotion._audit(db, actor, "certification.limit.changed", agent, id)
        return body

    @router.get("/versions/{id}/certificates", response_model=list[CertificateSummary])
    def certificates(id: str, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        version = version_read(db, actor, id, "certification.read")
        rows = db.scalars(select(CertificationRecord).where(CertificationRecord.version_id == id).order_by(CertificationRecord.created_at.desc()).offset(offset).limit(limit)).all()
        ids = []
        for row in rows:
            a = db.get(PolicyEvaluation, row.assessment_id); p = db.get(PromotionPolicyVersion, a.policy_version_id)
            ids += promotion._run_ids(PolicyDocument.model_validate(p.document), promotion._selection(a.evidence))
        promotion._lock_runs(db, ids)
        return [{"id": row.id, "version_id": id, "status": promotion.certificate_status(db, row, version), "expires_at": promotion.aware(row.expires_at)} for row in rows]

    @router.get("/certificates/{id}/detail")
    def certificate_detail(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        row = db.get(CertificationRecord, id)
        if not row: raise domain.DomainError("Resource not found", 404)
        version = version_read(db, actor, row.version_id, "evaluation.hidden.detail.read")
        status = promotion.certificate_status(db, row, version)
        events = db.scalars(select(CertificationEvent).where(CertificationEvent.certificate_id == id).order_by(CertificationEvent.created_at).limit(100))
        return {**values(row), "status": status, "events": [values(event) for event in events]}

    @router.post("/certificates/{id}/revoke")
    def revoke_certificate(id: str, body: ReasonInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        row = promotion.revoke_certificate(db, actor, id, body.reason)
        return {"id": row.id, "status": "REVOKED"}

    @router.post("/promotion-exceptions", status_code=201)
    def exception(body: ExceptionInput, idempotency_key: str = Header(min_length=1, max_length=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        a, request, version = assessment_read(db, actor, body.assessment_id)
        row = promotion.create_once(db, actor, "exception.create", idempotency_key, body.model_dump(mode="json"), PromotionException,
            "promotion.exception.manage", lambda: promotion.create_exception(db, actor, body.assessment_id, body.gate_ids, body.reason, body.expires_at), version.agent_id)
        return {"id": row.id, "status": "ISSUED"}

    @router.post("/promotion-exceptions/{id}/approve")
    def approve_exception(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        row = promotion.approve_exception(db, actor, id)
        return {"id": row.id, "status": "APPROVED"}

    @router.get("/promotions/{id}/exceptions")
    def exceptions(id: str, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), db=Depends(session, scope="function"), actor=Depends(principal)):
        request = db.get(PromotionRequest, id)
        if not request: raise domain.DomainError("Resource not found", 404)
        version = version_read(db, actor, request.version_id, "promotion.exception.manage")
        agent = db.get(Agent, version.agent_id)
        return [{**values(row), "can_approve": bool(request.status == "PENDING" and not row.approved_by
                 and not row.revoked_at and promotion.utcnow() < promotion.aware(row.expires_at)
                 and actor.name != row.issued_by and promotion._independent(db, actor.name, agent, request))}
                for row in db.scalars(select(PromotionException).where(PromotionException.request_id == id).order_by(PromotionException.created_at).offset(offset).limit(limit))]

    @router.post("/promotion-exceptions/{id}/revoke")
    def revoke_exception(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        row = db.get(PromotionException, id)
        if not row: raise domain.DomainError("Resource not found", 404)
        request = db.get(PromotionRequest, row.request_id)
        version = version_read(db, actor, request.version_id, "promotion.exception.manage")
        if not row.revoked_at:
            row.revoked_at = promotion.utcnow(); promotion._audit(db, actor, "promotion.exception.revoked", row, version.agent_id)
        return {"id": row.id, "status": "REVOKED"}

    return router
