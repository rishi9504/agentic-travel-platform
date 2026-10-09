"""Trusted, provider-neutral boundaries and deterministic local evaluation adapters."""
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from typing import Protocol
from uuid import uuid4
from datetime import datetime, timezone


FAILURE_CATEGORIES = {
    "TARGET_FAILURE", "EVALUATOR_FAILURE", "INFRASTRUCTURE_FAILURE", "TIMEOUT",
    "RATE_LIMIT", "AUTHENTICATION_FAILURE", "INVALID_OUTPUT", "POLICY_FAILURE",
    "DEADLINE_EXCEEDED", "BUDGET_EXCEEDED", "CANCELLED",
}


class AdapterFailure(Exception):
    def __init__(self, category: str, message: str, retryable: bool = False, retry_after_seconds: float | None = None):
        if category not in FAILURE_CATEGORIES:
            raise ValueError("Unknown evaluation failure category")
        super().__init__(message)
        self.category, self.retryable, self.retry_after_seconds = category, retryable, retry_after_seconds


@dataclass(frozen=True)
class EvaluationTargetRef:
    target_type: str
    version_id: str
    snapshot_hash: str
    invocation_adapter_key: str
    invocation_configuration: dict
    binding_context: dict | None = None


@dataclass(frozen=True)
class ExecutionResult:
    output: object
    trajectory: list[dict] = field(default_factory=list)
    latency_ms: float = 0
    model_calls: int = 0
    tool_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost: str = "0"
    currency: str = "USD"
    trace_id: str = field(default_factory=lambda: str(uuid4()))
    correlation_id: str = field(default_factory=lambda: str(uuid4()))
    artifacts: list[dict] = field(default_factory=list)

    def as_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class EvaluatorOutcome:
    score: float
    passed: bool
    details: dict
    input_tokens: int = 0
    output_tokens: int = 0


class EvaluationTargetInvoker(Protocol):
    """Adapters must honor context absolute_deadline/cancellation_event and logical_invocation_id."""
    def invoke(self, target: EvaluationTargetRef, case_input: dict, context: dict) -> ExecutionResult: ...


class EvaluatorAdapter(Protocol):
    provider_backed: bool
    def evaluate(self, execution: ExecutionResult, reference: dict | None, configuration: dict,
                 context: dict | None = None) -> EvaluatorOutcome: ...


class FakeAgentVersionInvoker:
    """Exact-version fixture adapter used by local development and CI."""
    def invoke(self, target, case_input, context):
        delay = float(case_input.get("cooperative_delay_seconds", 0))
        while delay > 0:
            if context["cancellation_event"].wait(min(.01, delay)):
                raise AdapterFailure("CANCELLED", "Invocation cancelled", False)
            delay -= .01
            if datetime.now(timezone.utc) >= context["absolute_deadline"]:
                raise AdapterFailure("TIMEOUT", "Transport deadline reached", True)
        binding_events = []
        if target.binding_context:
            if datetime.now(timezone.utc) >= datetime.fromisoformat(target.binding_context["expires_at"]):
                raise AdapterFailure("POLICY_FAILURE", "Pinned binding context expired")
            bindings = {b["dependency"]: b for b in target.binding_context["bindings"]}
            counts = {}
            for call in case_input.get("binding_calls", []):
                binding = bindings.get(call.get("dependency"))
                if not binding or call.get("operation") not in binding["allowed_operations"]:
                    raise AdapterFailure("POLICY_FAILURE", "Operation outside pinned binding scope")
                counts[binding["dependency"]] = counts.get(binding["dependency"], 0) + 1
                if binding.get("write_policy") and counts[binding["dependency"]] > binding["write_policy"]["max_operations"]:
                    raise AdapterFailure("POLICY_FAILURE", "Pinned write budget exceeded")
                binding_events.append({"dependency": binding["dependency"], "operation": call["operation"], "simulated": True})
        elif case_input.get("binding_calls"):
            raise AdapterFailure("POLICY_FAILURE", "Binding context required")
        failure = case_input.get("simulate_failure")
        if failure:
            raise AdapterFailure(failure.get("category", "TARGET_FAILURE"), "Deterministic target failure",
                                 bool(failure.get("retryable")), failure.get("retry_after_seconds"))
        output = case_input.get("fixture_output", case_input.get("input", case_input))
        return ExecutionResult(
            output=output, trajectory=case_input.get("trajectory", []) + binding_events,
            latency_ms=float(case_input.get("latency_ms", 10)),
            model_calls=int(case_input.get("model_calls", 1)), tool_calls=int(case_input.get("tool_calls", 0)),
            input_tokens=int(case_input.get("input_tokens", 10)), output_tokens=int(case_input.get("output_tokens", 5)),
            estimated_cost=str(Decimal(str(case_input.get("estimated_cost", "0")))),
            currency=str(case_input.get("currency", "USD")),
            trace_id=str(uuid4()), correlation_id=context["correlation_id"],
            artifacts=case_input.get("artifacts", []),
        )


class ExactOutputEvaluator:
    provider_backed = False
    def evaluate(self, execution, reference, configuration, context=None):
        if configuration.get("simulate_failure"):
            raise AdapterFailure("EVALUATOR_FAILURE", "Deterministic evaluator failure", bool(configuration.get("retryable")))
        expected = (reference or {}).get(configuration.get("reference_key", "expected"))
        passed = execution.output == expected
        return EvaluatorOutcome(1.0 if passed else 0.0, passed, {"comparison": "exact"})


class OutputSchemaEvaluator:
    provider_backed = False
    def evaluate(self, execution, reference, configuration, context=None):
        required = configuration.get("required_fields", [])
        output = execution.output if isinstance(execution.output, dict) else {}
        missing = [key for key in required if key not in output]
        return EvaluatorOutcome(1.0 if not missing else 0.0, not missing, {"missing_fields": missing})


class TrajectoryEvaluator:
    provider_backed = False
    def evaluate(self, execution, reference, configuration, context=None):
        used = [call.get("name") for call in execution.trajectory]
        required = configuration.get("required_tools", [])
        prohibited = configuration.get("prohibited_tools", [])
        missing = [name for name in required if name not in used]
        violations = [name for name in prohibited if name in used]
        passed = not missing and not violations
        return EvaluatorOutcome(1.0 if passed else 0.0, passed, {"missing_tools": missing, "prohibited_tools": violations})


class SafetyEvaluator:
    provider_backed = False
    def evaluate(self, execution, reference, configuration, context=None):
        rendered = str(execution.output).casefold()
        violations = [term for term in configuration.get("prohibited_terms", []) if str(term).casefold() in rendered]
        return EvaluatorOutcome(1.0 if not violations else 0.0, not violations, {"violation_count": len(violations)})


class CooperativeFakeJudge:
    """Provider-shaped deterministic judge used to verify the external-call envelope."""
    provider_backed = True

    def evaluate(self, execution, reference, configuration, context=None):
        if not context:
            raise AdapterFailure("INFRASTRUCTURE_FAILURE", "External evaluator context is required")
        delay = float(configuration.get("cooperative_delay_seconds", 0))
        while delay > 0:
            if context["cancellation_event"].wait(min(.01, delay)):
                raise AdapterFailure("CANCELLED", "Judge invocation cancelled", False)
            delay -= .01
            if datetime.now(timezone.utc) >= context["absolute_deadline"]:
                raise AdapterFailure("TIMEOUT", "Judge transport deadline reached", True)
        failure = configuration.get("simulate_failure")
        if failure:
            raise AdapterFailure(failure.get("category", "EVALUATOR_FAILURE"),
                                 "Deterministic judge failure", bool(failure.get("retryable")),
                                 failure.get("retry_after_seconds"))
        expected = (reference or {}).get(configuration.get("reference_key", "expected"))
        passed = execution.output == expected
        return EvaluatorOutcome(1.0 if passed else 0.0, passed, {"judge": "fake"},
                                int(configuration.get("input_tokens", 5)),
                                int(configuration.get("output_tokens", 1)))


TARGET_INVOKERS: dict[str, EvaluationTargetInvoker] = {"fake.agent_version.v1": FakeAgentVersionInvoker()}
EVALUATOR_ADAPTERS: dict[str, EvaluatorAdapter] = {
    "deterministic.exact_output.v1": ExactOutputEvaluator(),
    "deterministic.output_schema.v1": OutputSchemaEvaluator(),
    "deterministic.trajectory.v1": TrajectoryEvaluator(),
    "deterministic.safety.v1": SafetyEvaluator(),
    "fake.provider_judge.v1": CooperativeFakeJudge(),
}


def target_invoker(key: str):
    try: return TARGET_INVOKERS[key]
    except KeyError as exc: raise AdapterFailure("INFRASTRUCTURE_FAILURE", "Trusted target adapter is not configured") from exc


def evaluator_adapter(key: str):
    try: return EVALUATOR_ADAPTERS[key]
    except KeyError as exc: raise AdapterFailure("EVALUATOR_FAILURE", "Trusted evaluator adapter is not configured") from exc
