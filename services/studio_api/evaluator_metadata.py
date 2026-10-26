"""Trusted evaluator form metadata and creation-time validation (no imports from input)."""
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from .errors import DomainError

class Config(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True,allow_inf_nan=False)
class Exact(Config):
    reference_key: str = Field(default="expected",min_length=1,max_length=100)
    simulate_failure: bool = False
    retryable: bool = False
class Schema(Config):
    required_fields: list[str] = Field(default_factory=list,max_length=100)
class Trajectory(Config):
    required_tools: list[str] = Field(default_factory=list,max_length=100)
    prohibited_tools: list[str] = Field(default_factory=list,max_length=100)
class Safety(Config):
    prohibited_terms: list[str] = Field(default_factory=list,max_length=100)
class Failure(Config):
    category: str = "EVALUATOR_FAILURE"
    retryable: bool = False
    retry_after_seconds: float | None = Field(default=None,ge=0,le=300)
class Judge(Config):
    reference_key: str = "expected"
    provider: str = "local-fake"
    account: str = "local"
    region: str = "test"
    model: str = "fake"
    tenant: str = "studio"
    cooperative_delay_seconds: float = Field(default=0,ge=0,le=3600)
    input_tokens: int = Field(default=5,ge=0,le=1000000)
    output_tokens: int = Field(default=1,ge=0,le=1000000)
    simulate_failure: Failure | None = None

PLUGINS={
    "deterministic.exact_output.v1":("DETERMINISTIC",Exact,True),
    "deterministic.output_schema.v1":("DETERMINISTIC",Schema,False),
    "deterministic.trajectory.v1":("TRAJECTORY",Trajectory,False),
    "deterministic.safety.v1":("SAFETY",Safety,False),
    "fake.provider_judge.v1":("LLM_JUDGE",Judge,True),
}
def metadata():
    return [dict(key=key,family=family,requires_reference=reference,configuration_schema=model.model_json_schema(),
        assurance="LOCAL_SIMULATED") for key,(family,model,reference) in PLUGINS.items()]
def validate(key,family,configuration):
    spec=PLUGINS.get(key)
    if not spec or spec[0]!=family:raise DomainError("Unknown evaluator plugin or incompatible family",422)
    try:spec[1].model_validate(configuration)
    except ValidationError as exc:raise DomainError("Invalid evaluator configuration: "+str(exc.errors(include_input=False)[0]['msg']),422) from exc
