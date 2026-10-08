"""Explicit deterministic promotion fixtures. Never called at application startup."""
import argparse
import json
import time
from datetime import timedelta
from sqlalchemy import select
from . import domain, evaluation_domain as ev, promotion_domain as promotion
from .authorization import Principal
from .database import session_factory
from .evaluation_worker import EvaluationWorker
from .models import Agent, AgentVersion, EvaluationDataset, DatasetVersion, EvaluatorDefinition, EvaluatorVersion, EvaluationSuite, EvaluationSuiteVersion, EvaluationRun, PromotionRequest, PromotionReview
from .promotion_models import PromotionPolicy, PromotionPolicyVersion, PolicyEvaluation, PromotionException


def policy_document(target, dataset_id, suite_id, evaluator_id, *, threshold="1", max_age=86400, exceptions=False):
    return {"schema_version": 1, "target": target,
        "environment": {"UAT_READY": "UAT", "CERTIFIED": "CERTIFICATION", "STAGING": "STAGING", "PRODUCTION": "PROD"}[target],
        "risk": "HIGH", "required_reviews": ["EVALUATION"], "validity_seconds": 86400,
        "allow_exceptions": exceptions, "context": "OFFLINE_V1", "evidence": [{"id": "quality",
            "dataset_version_id": dataset_id, "suite_version_id": suite_id, "evaluator_version_ids": [evaluator_id],
            "min_samples": 2, "coverage": "1", "max_age_seconds": max_age,
            "gates": [{"id": "success", "metric": "task_success", "direction": "AT_LEAST", "threshold": threshold,
                       "unit": None, "aggregation": "MEAN", "overridable": exceptions}]}]}


def prepare_evidence(factory, version_id, admin_subject="reviewer", *, hidden=False, failed=False, missing=False, max_age=86400, exceptions=False):
    """Create/reuse explicit local fixtures and activate policies; returns provenance IDs."""
    actor = Principal(admin_subject)
    name = f"promotion-demo-{version_id}"
    with factory.begin() as db:
        promotion.lock_governance(db)
        version = domain.get(db, AgentVersion, version_id)
        promotion.approve_risk(db, actor, version_id, "HIGH")
        dataset = db.scalar(select(EvaluationDataset).where(EvaluationDataset.name == name))
        if not dataset:
            dataset = ev.create_dataset(db, actor, name, "Deterministic local promotion fixture", "CERTIFICATION" if hidden else "REGRESSION", "HIDDEN" if hidden else "VISIBLE")
            dv = ev.create_dataset_version(db, actor, dataset.id)
            for ordinal in range(2):
                ev.add_case(db, actor, dv.id, f"fixture-{ordinal}", {"fixture_output": ordinal}, {"expected": -1 if failed else ordinal}, {})
            ev.publish_dataset_version(db, actor, dv.id)
            definition = ev.create_evaluator(db, actor, name, "Local exact output fixture")
            evaluator = ev.create_evaluator_version(db, actor, definition.id, "task_success", "DETERMINISTIC", {}, True,
                "HIDDEN" if hidden else "VISIBLE", "WARNING", "deterministic.exact_output.v1")
            suite = ev.create_suite(db, actor, name, "Local fixture")
            sv = ev.create_suite_version(db, actor, suite.id, [evaluator.id], None)
        else:
            dv = db.scalar(select(DatasetVersion).where(DatasetVersion.dataset_id == dataset.id))
            definition = db.scalar(select(EvaluatorDefinition).where(EvaluatorDefinition.name == name))
            evaluator = db.scalar(select(EvaluatorVersion).where(EvaluatorVersion.evaluator_id == definition.id))
            suite = db.scalar(select(EvaluationSuite).where(EvaluationSuite.name == name))
            sv = db.scalar(select(EvaluationSuiteVersion).where(EvaluationSuiteVersion.suite_id == suite.id))
        ids = {"dataset": dv.id, "suite": sv.id, "evaluator": evaluator.id}
        for target in sorted(promotion.GOVERNED):
            policy_name = f"{name}-{target}"
            existing = db.scalar(select(PromotionPolicyVersion).join(PromotionPolicy).where(PromotionPolicy.name == policy_name))
            if not existing:
                existing = promotion.publish_policy(db, actor, policy_name, policy_document(target, dv.id, sv.id, evaluator.id,
                    max_age=max_age, exceptions=exceptions))
            if not existing.revoked_at: promotion.activate_policy(db, actor, existing.id)
            ids[target] = existing.id
        if not missing:
            run = ev.submit_run(db, actor, version_id, dv.id, sv.id, name)
            ids["run"] = run.id
    if not missing:
        worker = EvaluationWorker(factory)
        try: worker.drain("promotion-demo")
        finally: worker.call_pool.shutdown(wait=True)
    return ids


def seed(factory, admin_subject="reviewer"):
    admin, owner = Principal(admin_subject), Principal("builder")
    output = {}
    for scenario in ("passing", "missing", "failed", "expired", "hidden", "exception", "policy-change"):
        name = f"Task 005 demo: {scenario}"
        with factory.begin() as db:
            agent = db.scalar(select(Agent).where(Agent.name == name))
            if agent:
                version = db.scalar(select(AgentVersion).where(AgentVersion.agent_id == agent.id))
            else:
                agent = domain.create_agent(db, name, "Explicit deterministic Task 005 fixture", owner)
                version = domain.create_version(db, agent.id, {"model": "fake", "prompt": "Local promotion fixture"}, owner)
                request = domain.request_promotion(db, version.id, "DEV_READY", owner)
                domain.review(db, request.id, "EVALUATION", "APPROVED", "Explicit bootstrap review", admin)
                domain.decide(db, request.id, "APPROVED", "Bootstrap approved", admin)
            version_id, agent_id = version.id, agent.id
        ids = prepare_evidence(factory, version_id, admin_subject, hidden=scenario == "hidden",
            failed=scenario in {"failed", "exception"}, missing=scenario == "missing",
            max_age=1 if scenario == "expired" else 86400, exceptions=scenario == "exception")
        if scenario == "expired":
            # Age actual completed evidence; never backdate authoritative observations.
            with factory() as db:
                finished = promotion.aware(db.get(EvaluationRun, ids["run"]).finished_at)
            time.sleep(max(0, 1.01 - (promotion.utcnow() - finished).total_seconds()))
        for target in (["UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION"] if scenario in {"passing", "hidden"} else ["UAT_READY"]):
            with factory.begin() as db:
                request = db.scalar(select(PromotionRequest).where(PromotionRequest.version_id == version_id, PromotionRequest.target == target))
                if not request:
                    request = domain.request_promotion(db, version_id, target, owner)
                    domain.review(db, request.id, "EVALUATION", "APPROVED", "Independent evidence review", admin)
                assessment = db.scalar(select(PolicyEvaluation).where(PolicyEvaluation.request_id == request.id)
                                       .order_by(PolicyEvaluation.created_at.desc()).limit(1))
                if not assessment: assessment = promotion.assess(db, admin, request.id)
                if scenario == "exception":
                    exc = db.scalar(select(PromotionException).where(PromotionException.assessment_id == assessment.id))
                    if not exc:
                        exc = promotion.create_exception(db, admin, assessment.id, ["quality:success"],
                            "Local soft quality exception example", promotion.utcnow() + timedelta(minutes=30))
                    ids["exception_id"] = exc.id
                if scenario in {"passing", "hidden", "exception"} and request.status == "PENDING":
                    domain.decide(db, request.id, "APPROVED", "Policy and scoped exceptions checked", admin)
                if scenario == "policy-change":
                    replacement_name = f"promotion-demo-{version_id}-replacement"
                    replacement = db.scalar(select(PromotionPolicyVersion).join(PromotionPolicy).where(PromotionPolicy.name == replacement_name))
                    if not replacement:
                        replacement = promotion.publish_policy(db, admin, replacement_name,
                            policy_document("UAT_READY", ids["dataset"], ids["suite"], ids["evaluator"], threshold="1.01"))
                    # Repeated seeds must not revoke the unrelated scenario that
                    # most recently activated this selector.
                    promotion.revoke_policy(db, admin, ids["UAT_READY"])
                    promotion.activate_policy(db, admin, replacement.id)
                    ids["replacement_policy_id"] = replacement.id
                ids["request_id"], ids["assessment_id"] = request.id, assessment.id
        output[scenario] = {"agent_id": agent_id, "version_id": version_id, **ids}
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--admin-subject", default="reviewer")
    args = parser.parse_args()
    print(json.dumps(seed(session_factory(), args.admin_subject), indent=2))


if __name__ == "__main__": main()
