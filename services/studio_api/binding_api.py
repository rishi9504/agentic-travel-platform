"""Safe logical binding views; endpoint/identity references require separate authority."""
from datetime import datetime
from typing import Literal
from fastapi import APIRouter, Depends, Header, Query
from pydantic import Field
from sqlalchemy import select
from . import authorization as auth, domain, promotion_domain as promotion, binding_domain as binding
from .models import AgentVersion
from .binding_models import (EnvironmentBindingVersion, BindingAttestation, BindingSetVersion, PlatformRelease,
    EnvironmentSelection, EnvironmentSelectionRevision, BindingValidation, CertificationContextAssertion)
from .binding_schema import BindingDocument, PlatformDocument, SelectionInput, Environment, Reference, Digest
from .promotion_policy import Strict
from .evaluation_api import values


class BindingInput(Strict):
    environment: Environment
    document: BindingDocument


class SetInput(Strict):
    environment: Environment
    name: str = Field(min_length=1, max_length=100)
    binding_ids: list[str] = Field(max_length=100)
    required_capabilities: list[str] = Field(default_factory=list, max_length=100)


class AttestationInput(Strict):
    kind: Literal["ENFORCEMENT", "EQUIVALENCE", "DATA_AUTHORIZATION", "PRODUCTION_TEST"]
    source_reference: Reference
    evidence_digest: Digest
    expires_at: datetime


class ValidationInput(Strict):
    revision_id: str


class ContextAssertionInput(ValidationInput):
    certificate_id: str
    run_ids: list[str] = Field(min_length=1, max_length=20)


class BindingSummary(Strict):
    id: str
    agent_id: str
    environment: Environment
    dependency: str
    number: int
    status: str
    allowed_operations: list[str]
    assurance: str


class ValidationSummary(Strict):
    id: str
    version_id: str
    revision_id: str
    outcome: str
    blockers: list[str]
    expires_at: datetime


def create_router(session, principal):
    router = APIRouter(tags=["Environment bindings and platform compatibility"])
    def safe(row):
        return {"id": row.id, "agent_id": row.agent_id, "environment": row.environment, "dependency": row.dependency,
            "number": row.number, "status": "RETIRED" if row.retired_at else "PUBLISHED",
            "allowed_operations": row.document["allowed_operations"], "assurance": row.document["assurance"]}
    def receipt(db, actor, op, key, body, model, permission, create, agent_id=None, resource_id=None):
        return promotion.create_once(db, actor, op, key, {"agent_id": agent_id, "resource_id": resource_id, "body": body.model_dump(mode="json")}, model, permission, create, agent_id)

    @router.post("/agents/{id}/bindings", response_model=BindingSummary, status_code=201)
    def publish_binding(id: str, body: BindingInput, idempotency_key: str = Header(min_length=1, max_length=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        row = receipt(db, actor, "binding.publish", idempotency_key, body, EnvironmentBindingVersion, "binding.manage",
            lambda: binding.publish_binding(db, actor, id, body.environment, body.document.model_dump(mode="json")), id)
        if row.agent_id != id: binding.fail("IDEMPOTENCY_CONFLICT")
        return safe(row)

    @router.get("/agents/{id}/bindings", response_model=list[BindingSummary])
    def bindings(id: str, environment: Environment, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100), db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require(db, actor, "binding.read", id)
        return [safe(row) for row in db.scalars(select(EnvironmentBindingVersion).where(EnvironmentBindingVersion.agent_id == id,
            EnvironmentBindingVersion.environment == environment).order_by(EnvironmentBindingVersion.created_at, EnvironmentBindingVersion.id).offset(offset).limit(limit))]

    @router.get("/bindings/{id}/detail")
    def detail(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return values(binding.scoped(db, EnvironmentBindingVersion, id, actor, "binding.detail.read"))

    @router.post("/bindings/{id}/attestations", status_code=201)
    def attest(id: str, body: AttestationInput, idempotency_key: str = Header(min_length=1, max_length=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        row = binding.scoped(db, EnvironmentBindingVersion, id, actor, "binding.attest")
        item = receipt(db, actor, "binding.attest", idempotency_key, body, BindingAttestation, "binding.attest",
            lambda: binding.attest(db, actor, id, **body.model_dump()), row.agent_id, id)
        return {"id": item.id, "status": "ATTESTED", "expires_at": promotion.aware(item.expires_at)}

    @router.post("/binding-attestations/{id}/revoke")
    def revoke_attestation(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        row = db.get(BindingAttestation, id)
        if not row: binding.fail("Resource not found", 404)
        source = binding.scoped(db, EnvironmentBindingVersion, row.binding_id, actor, "binding.attest")
        if not row.revoked_at:
            row.revoked_at = binding.now(); binding.audit(db, actor, "binding.attestation.revoked", row, source.agent_id)
        return {"id": id, "status": "REVOKED"}

    @router.post("/agents/{id}/binding-sets", status_code=201)
    def publish_set(id: str, body: SetInput, idempotency_key: str = Header(min_length=1, max_length=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        row = receipt(db, actor, "binding_set.publish", idempotency_key, body, BindingSetVersion, "binding.manage",
            lambda: binding.publish_set(db, actor, id, body.environment, body.name, body.binding_ids, body.required_capabilities), id)
        return {"id": row.id, "environment": row.environment, "number": row.number, "digest": row.digest}

    @router.get("/agents/{id}/binding-sets")
    def sets(id: str, environment: Environment, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100), db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require(db, actor, "binding.read", id)
        return [{"id": r.id, "environment": r.environment, "number": r.number, "status": "RETIRED" if r.retired_at else "PUBLISHED", "required_capabilities": r.required_capabilities}
            for r in db.scalars(select(BindingSetVersion).where(BindingSetVersion.agent_id == id, BindingSetVersion.environment == environment)
            .order_by(BindingSetVersion.created_at, BindingSetVersion.id).offset(offset).limit(limit))]

    @router.post("/bindings/{id}/retire")
    def retire_binding(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return retire(db, actor, EnvironmentBindingVersion, id)

    @router.post("/binding-sets/{id}/retire")
    def retire_set(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        return retire(db, actor, BindingSetVersion, id)

    def retire(db, actor, model, id):
        promotion.lock_governance(db)
        row = binding.scoped(db, model, id, actor, "binding.manage")
        if not row.retired_at:
            row.retired_at = binding.now(); binding.audit(db, actor, "binding.retired", row, row.agent_id)
        return {"id": row.id, "status": "RETIRED"}

    @router.post("/platform-releases", status_code=201)
    def publish_platform(body: PlatformDocument, idempotency_key: str = Header(min_length=1, max_length=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        row = receipt(db, actor, "platform.publish", idempotency_key, body, PlatformRelease, "platform.manage", lambda: binding.publish_platform(db, actor, body.model_dump(mode="json")))
        return {"id": row.id, "component": row.component, "artifact_digest": row.artifact_digest}

    @router.get("/platform-releases")
    def platforms(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100), db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require_any_scope(db, actor, "binding.read")
        return [{"id": r.id, **r.document, "status": "RETIRED" if r.retired_at else "PUBLISHED"} for r in db.scalars(
            select(PlatformRelease).order_by(PlatformRelease.created_at, PlatformRelease.id).offset(offset).limit(limit))]

    @router.post("/platform-releases/{id}/retire")
    def retire_platform(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db); auth.require(db, actor, "platform.manage")
        row = domain.get(db, PlatformRelease, id)
        if not row.retired_at:
            row.retired_at = binding.now(); binding.audit(db, actor, "platform.retired", row)
        return {"id": id, "status": "RETIRED"}

    @router.put("/agents/{id}/environments/{environment}/selection")
    def select_environment(id: str, environment: Environment, body: SelectionInput, db=Depends(session, scope="function"), actor=Depends(principal)):
        return values(binding.select_environment(db, actor, id, environment, body.model_dump()))

    @router.get("/agents/{id}/environments/{environment}/selection")
    def selection(id: str, environment: Environment, db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require(db, actor, "binding.read", id)
        row = db.get(EnvironmentSelection, (id, environment))
        if not row: binding.fail("Resource not found", 404)
        return values(db.get(EnvironmentSelectionRevision, row.revision_id))

    @router.post("/versions/{id}/binding-validations", response_model=ValidationSummary, status_code=201)
    def validation(id: str, body: ValidationInput, idempotency_key: str = Header(min_length=1, max_length=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        version = domain.get(db, AgentVersion, id)
        row = receipt(db, actor, "binding.validate", idempotency_key, body, BindingValidation, "binding.validate",
            lambda: binding.validate(db, actor, id, body.revision_id), version.agent_id, id)
        return {key: values(row)[key] for key in ValidationSummary.model_fields}

    @router.get("/versions/{id}/binding-validations", response_model=list[ValidationSummary])
    def validations(id: str, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), db=Depends(session, scope="function"), actor=Depends(principal)):
        version = db.get(AgentVersion, id)
        if not version: binding.fail("Resource not found", 404)
        auth.require(db, actor, "binding.read", version.agent_id)
        return [{key: values(row)[key] for key in ValidationSummary.model_fields} for row in db.scalars(select(BindingValidation)
            .where(BindingValidation.version_id == id).order_by(BindingValidation.created_at.desc()).offset(offset).limit(limit))]

    @router.get("/agents/{id}/binding-metrics")
    def metrics(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        auth.require(db, actor, "binding.read", id)
        rows = list(db.scalars(select(BindingValidation).join(AgentVersion, BindingValidation.version_id == AgentVersion.id)
            .where(AgentVersion.agent_id == id).order_by(BindingValidation.created_at.desc(), BindingValidation.id.desc()).limit(1000)))
        return {"observation_limit": 1000, "observations": len(rows), "incomplete": sum(r.outcome != "PASS" for r in rows),
            "incompatible": sum(bool(set(r.blockers) & {"DEPENDENCY_CONTRACT_UNSUPPORTED", "MANIFEST_VERSION_UNSUPPORTED", "PLATFORM_CAPABILITY_UNSUPPORTED"}) for r in rows),
            "changed_context": sum("CONTEXT_SELECTION_CHANGED" in r.blockers for r in rows),
            "missing_or_expired_attestation": sum("REQUIRED_ATTESTATION_MISSING_OR_EXPIRED" in r.blockers for r in rows)}

    @router.post("/versions/{id}/context-assertions", status_code=201)
    def issue_context(id: str, body: ContextAssertionInput, idempotency_key: str = Header(min_length=1, max_length=200), db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        version = domain.get(db, AgentVersion, id)
        row = receipt(db, actor, "binding.context.assert", idempotency_key, body, CertificationContextAssertion, "binding.context.assert",
            lambda: binding.issue_assertion(db, actor, id, body.certificate_id, body.revision_id, body.run_ids), version.agent_id, id)
        return {"id": row.id, "revision_id": row.revision_id, "status": "ISSUED", "expires_at": promotion.aware(row.expires_at)}

    @router.get("/versions/{id}/context-assertions")
    def contexts(id: str, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        version = domain.get(db, AgentVersion, id)
        auth.require(db, actor, "binding.read", version.agent_id)
        rows = list(db.scalars(select(CertificationContextAssertion).where(CertificationContextAssertion.version_id == id)
            .order_by(CertificationContextAssertion.created_at.desc(), CertificationContextAssertion.id.desc()).offset(offset).limit(limit)))
        promotion._lock_runs(db, [run for row in rows for run in binding.assertion_run_ids(db, row)])
        return [{"id": row.id, "revision_id": row.revision_id, "expires_at": promotion.aware(row.expires_at),
            "status": "REVOKED" if row.revoked_at else "EXPIRED" if binding.now() >= promotion.aware(row.expires_at)
            else "VALID" if binding.assertion_valid(db, row, version) else "INVALIDATED"} for row in rows]

    @router.post("/context-assertions/{id}/revoke")
    def revoke_context(id: str, db=Depends(session, scope="function"), actor=Depends(principal)):
        promotion.lock_governance(db)
        row = domain.get(db, CertificationContextAssertion, id)
        version = domain.get(db, AgentVersion, row.version_id)
        auth.require(db, actor, "binding.context.assert", version.agent_id)
        if not row.revoked_at:
            row.revoked_at = binding.now(); binding.audit(db, actor, "binding.context.revoked", row, version.agent_id)
        return {"id": id, "status": "REVOKED"}

    return router
