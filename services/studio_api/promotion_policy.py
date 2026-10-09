"""Typed, pure deterministic rules. No database, adapters or uploaded expressions."""
from datetime import datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class MetricGate(Strict):
    id: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,79}$")
    metric: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,99}$")
    direction: Literal["AT_LEAST", "AT_MOST"]
    threshold: Decimal
    unit: str | None = Field(default=None, max_length=30)
    aggregation: Literal["MEAN", "SUM", "P95"] = "MEAN"
    overridable: bool = False
    safety: bool = False
    baseline_delta: bool = False

    @model_validator(mode="after")
    def hard_safety(self):
        if self.safety and self.overridable: raise ValueError("Safety gates cannot be waived")
        return self


class EvidenceGroup(Strict):
    id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,79}$")
    dataset_version_id: str
    suite_version_id: str
    evaluator_version_ids: list[str] = Field(min_length=1, max_length=100)
    min_samples: int = Field(default=1, ge=1, le=1000000)
    coverage: Decimal = Field(default=Decimal("1"), ge=1, le=1)
    max_age_seconds: int = Field(default=86400, ge=1, le=31536000)
    baseline_run_id: str | None = None
    gates: list[MetricGate] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique(self):
        if len(set(self.evaluator_version_ids)) != len(self.evaluator_version_ids): raise ValueError("Duplicate evaluator")
        if len({g.id for g in self.gates}) != len(self.gates): raise ValueError("Duplicate gate")
        if any(g.baseline_delta for g in self.gates) and not self.baseline_run_id: raise ValueError("Baseline required")
        return self


class PolicyDocument(Strict):
    schema_version: Literal[1] = 1
    target: Literal["UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION"]
    environment: Literal["UAT", "CERTIFICATION", "STAGING", "PROD"]
    risk: Literal["LOW", "MEDIUM", "HIGH"]
    evidence: list[EvidenceGroup] = Field(min_length=1, max_length=20)
    required_reviews: list[Literal["EVALUATION", "SECURITY", "PLATFORM", "COMPLIANCE"]] = Field(default_factory=lambda: ["EVALUATION"], min_length=1, max_length=4)
    validity_seconds: int = Field(default=86400, ge=1, le=31536000)
    allow_exceptions: bool = False
    context: Literal["OFFLINE_V1", "BOUND_V1"] = "OFFLINE_V1"
    context_revision_id: str | None = None

    @model_validator(mode="after")
    def consistent(self):
        if (self.context == "BOUND_V1") != bool(self.context_revision_id): raise ValueError("Bound policies require an exact context revision; offline policies cannot claim one")
        if self.environment != {"UAT_READY": "UAT", "CERTIFIED": "CERTIFICATION", "STAGING": "STAGING", "PRODUCTION": "PROD"}[self.target]:
            raise ValueError("Transition and environment disagree")
        if len({g.id for g in self.evidence}) != len(self.evidence): raise ValueError("Duplicate evidence group")
        if len(set(self.required_reviews)) != len(self.required_reviews): raise ValueError("Duplicate review stage")
        return self


def evaluate(policy: PolicyDocument, evidence: dict, now: datetime):
    """Evidence is a normalized authoritative snapshot supplied by the domain service."""
    gates = []
    def add(id, status, reason, hard=True, **details):
        gates.append({"id": id, "status": status, "reason": reason, "hard": hard, **details})
    if policy.context == "BOUND_V1":
        context = evidence.get("__binding_context", {})
        add("context:binding", "PASS" if context.get("eligible") else "INCOMPLETE", "CONTEXT_ELIGIBLE" if context.get("eligible") else "BINDING_CONTEXT_INELIGIBLE")
    for group in policy.evidence:
        item = evidence.get(group.id)
        valid = bool(item and item.get("eligible") and item.get("dataset_version_id") == group.dataset_version_id
                     and item.get("suite_version_id") == group.suite_version_id
                     and set(item.get("evaluators", [])) == set(group.evaluator_version_ids)
                     and item.get("total", 0) > 0 and item.get("completed") == item.get("total")
                     and item.get("completed", 0) >= group.min_samples
                     and 0 <= (now - datetime.fromisoformat(item["finished_at"])).total_seconds() <= group.max_age_seconds)
        add(f"{group.id}:evidence", "PASS" if valid else "INCOMPLETE", "ELIGIBLE" if valid else "EVIDENCE_INELIGIBLE")
        if item and item.get("severe"):
            add(f"{group.id}:safety", "FAIL", "SEVERE_SAFETY_FAILURE")
        for gate in group.gates:
            metric = (item or {}).get("metrics", {}).get(gate.metric)
            if not valid or not metric or metric["samples"] < max(group.min_samples, item["total"]) or metric["unit"] != gate.unit or metric["aggregation"] != gate.aggregation:
                add(f"{group.id}:{gate.id}", "INCOMPLETE", "METRIC_INELIGIBLE"); continue
            value = Decimal(str(metric["value"]))
            if gate.baseline_delta:
                base = (item or {}).get("baseline")
                prior = (base or {}).get("metrics", {}).get(gate.metric)
                if (not base or not base.get("eligible") or base.get("id") != group.baseline_run_id
                        or base.get("dataset_version_id") != group.dataset_version_id or base.get("suite_version_id") != group.suite_version_id
                        or set(base.get("evaluators", [])) != set(group.evaluator_version_ids)
                        or base.get("total", 0) <= 0 or base.get("completed") != base.get("total")
                        or not item.get("execution_context") or base.get("execution_context") != item.get("execution_context")
                        or not prior or prior["unit"] != gate.unit or prior["aggregation"] != gate.aggregation
                        or prior["samples"] < max(group.min_samples, base.get("total", 0))
                        or not 0 <= (now - datetime.fromisoformat(base["finished_at"])).total_seconds() <= group.max_age_seconds):
                    add(f"{group.id}:{gate.id}", "INCOMPLETE", "BASELINE_INELIGIBLE"); continue
                value -= Decimal(str(prior["value"]))
            if not value.is_finite():
                add(f"{group.id}:{gate.id}", "INCOMPLETE", "INVALID_NUMBER"); continue
            passed = value >= gate.threshold if gate.direction == "AT_LEAST" else value <= gate.threshold
            add(f"{group.id}:{gate.id}", "PASS" if passed else "FAIL", "THRESHOLD", not gate.overridable or gate.safety,
                value=str(value), threshold=str(gate.threshold), unit=gate.unit)
    outcome = "FAIL" if any(g["status"] == "FAIL" for g in gates) else "INCOMPLETE" if any(g["status"] == "INCOMPLETE" for g in gates) else "PASS"
    return outcome, gates
