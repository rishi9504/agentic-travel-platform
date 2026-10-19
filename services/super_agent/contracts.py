"""Provider-neutral contracts; no provider credentials or private reasoning."""
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, TypeVar
from pydantic import BaseModel, ConfigDict, Field, field_validator

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, revalidate_instances="always", allow_inf_nan=False)

class RuntimeInput(Strict):
    query: str = Field(min_length=1, max_length=4000)
    environment: Literal["DEV", "UAT", "STAGING", "PROD"] = "PROD"
    entities: dict[str, str] = Field(default_factory=dict, max_length=20)

    @field_validator("entities")
    @classmethod
    def bounded_entities(cls, value):
        if any(not k.strip() or len(k)>100 or not v.strip() or len(v)>1000 for k,v in value.items()):
            raise ValueError("Entity keys/values must be nonempty and bounded")
        return value

class Classification(Strict):
    intent: Literal["GENERAL", "SIMPLE", "DISCOVERY", "WORKFLOW", "HUMAN"]
    topics: list[str] = Field(default_factory=list, max_length=5)
    required_entities: list[str] = Field(default_factory=list, max_length=10)

class Candidate(Strict):
    entry_id: str
    agent_id: str
    version_id: str
    release_id: str
    revision_id: str
    fingerprint: str
    capability: str
    handle: str
    rollout_generation: int
    rollout_id: str
    manifest_digest: str
    intent_digest: str
    studio_release_id: str
    runtime_release_id: str
    studio_digest: str
    runtime_digest: str
    resources: dict[str,str] = Field(default_factory=dict)
    input_schema_ref: str
    output_schema_ref: str
    tools: list[str]
    required_entities: list[str]
    required_permissions: list[str]

class Step(Strict):
    capability: str
    handle: str | None = None
    id: str = "step"
    requires: list[str] = Field(default_factory=list,max_length=4)
    mappings: dict[str,str] = Field(default_factory=dict,max_length=20)
    kind: Literal["TOOL", "EXPERT"]
    dependency: str | None = None

class Plan(Strict):
    mode: Literal["DIRECT_RESPONSE", "DIRECT_TOOL", "EXPERT", "WORKFLOW", "HUMAN"]
    steps: list[Step] = Field(default_factory=list, max_length=4)

class Observation(Strict):
    summary: str = Field(min_length=1, max_length=2000)
    satisfied: bool = True
    detour_minutes: float | None = Field(default=None,ge=0)
    assurance: Literal["LOCAL_SIMULATED"] = "LOCAL_SIMULATED"

class Invocation(Strict):
    invocation_id: str
    release_id: str
    version_id: str
    revision_id: str
    context_fingerprint: str
    actor: str
    capability: str
    dependency: str | None
    operation: Literal["search"] = "search"
    deadline_monotonic: float
    resource_scope: str = "local-fixture"
    cancellation_event: Any = Field(default=None,exclude=True)
    permitted_resources: dict[str,str] = Field(default_factory=dict)
    entities: dict[str, str]
    prior_summaries: list[str] = Field(default_factory=list, max_length=4)

@dataclass
class RequestContext:
    id: str
    actor: str
    request: RuntimeInput
    deadline: float
    bucket: int
    seed: str = ""
    classification: Classification | None = None
    entities: dict[str,str] = field(default_factory=dict)
    candidates: list[Candidate] = field(default_factory=list)
    plan: Plan | None = None
    evidence: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    admitted: dict[str, Candidate] = field(default_factory=dict)
    excluded: set[str] = field(default_factory=set)
    status: str = "RUNNING"
    answer: str = ""
    missing: list[str] = field(default_factory=list)
    replans: int = 0
    calls: int = 0
    execution_calls: int = 0
    usage_tokens: int = 0
    completed: dict[str,dict] = field(default_factory=dict)
    cancellation_event: Any = field(default=None,repr=False)

class Classifier(Protocol):
    def classify(self, context: RequestContext) -> Classification: ...
class Extractor(Protocol):
    def extract(self, context: RequestContext) -> dict[str,str]: ...
class Planner(Protocol):
    def plan(self, context: RequestContext) -> Plan: ...
class Executor(Protocol):
    def invoke(self, invocation: Invocation) -> Observation: ...
class Evaluator(Protocol):
    def evaluate(self, context: RequestContext) -> bool: ...
class TraceHook(Protocol):
    def observe(self, request_id: str, node: str, status: str, elapsed_ms: int, code: str | None) -> None: ...
class HumanApproval(Protocol):
    def request_approval(self, request_id: str, action: str) -> str: ...
class Ticketing(Protocol):
    def create_ticket(self, request_id: str, outcome: str) -> str: ...

T = TypeVar("T", covariant=True)
class Node(Protocol[T]):
    def __call__(self) -> T: ...  # A node closure captures its typed RequestContext.


class RuntimeErrorOutput(Strict):
    stage: str
    code: str

class Provenance(Strict):
    release_id: str
    version_id: str
    revision_id: str
    capability: str
    invocation_id: str

class Evidence(Provenance, Observation):
    pass

class RuntimeOutput(Strict):
    id: str
    status: Literal["RUNNING", "SUCCEEDED", "FAILED", "PARTIAL", "NEEDS_CLARIFICATION", "BLOCKED", "INTERRUPTED"]
    answer: str
    missing_entities: list[str]
    evidence: list[Evidence]
    mode: Literal["DIRECT_RESPONSE", "DIRECT_TOOL", "EXPERT", "WORKFLOW", "HUMAN"] | None
    calls: int
    replans: int
    errors: list[RuntimeErrorOutput]
    provenance: list[Provenance]
    assurance: Literal["LOCAL_SIMULATED"]
    execution_calls: int = 0
    usage_tokens: int = 0
