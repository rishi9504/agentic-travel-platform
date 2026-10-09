"""Restricted control-plane contracts. References identify resources, never credentials."""
from typing import Annotated, Literal
from datetime import datetime
from pydantic import Field, model_validator
from .promotion_policy import Strict

Environment = Literal["DEV", "UAT", "STAGING", "PROD"]
Digest = Annotated[str, Field(pattern=r"^sha256:[a-f0-9]{64}$")]
Reference = Annotated[str, Field(pattern=r"^ref:[A-Za-z0-9][A-Za-z0-9._/-]{0,180}$")]
Operation = Literal["read", "search", "create", "update", "delete", "book", "charge"]


class DataAccess(Strict):
    tenant_scope: str = Field(min_length=1, max_length=100)
    document_scopes: list[str] = Field(min_length=1, max_length=50)
    index_version: str = Field(min_length=1, max_length=100)
    pipeline_version: str = Field(min_length=1, max_length=100)
    max_age_seconds: int = Field(ge=1, le=31536000)
    observed_at: datetime


class WritePolicy(Strict):
    max_operations: int = Field(ge=1, le=100)
    downstream_idempotency_required: Literal[True] = True


class BindingDocument(Strict):
    dependency: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}:v[1-9][0-9]*$")
    kind: Literal["TOOL", "DATA"]
    contract_digest: Digest
    endpoint_reference: Reference
    service_identity_reference: Reference
    secret_reference: Reference | None = None
    resource_scope: str = Field(min_length=1, max_length=200)
    quota_scope: str = Field(min_length=1, max_length=100)
    dependency_environment: Environment
    allowed_operations: list[Operation] = Field(min_length=1, max_length=7)
    side_effect: Literal["READ_ONLY", "WRITE", "TICKET", "BOOKING", "PAYMENT"]
    assurance: Literal["EXACT", "EQUIVALENT", "SANDBOX", "CONTRACT_ONLY"]
    adapter_key: Literal["fake.binding.v1"] = "fake.binding.v1"
    data_access: DataAccess | None = None
    write_policy: WritePolicy | None = None

    @model_validator(mode="after")
    def consistent(self):
        operations = set(self.allowed_operations)
        if len(operations) != len(self.allowed_operations): raise ValueError("Duplicate operation")
        if self.side_effect == "READ_ONLY" and operations - {"read", "search"}: raise ValueError("Write operations require a write classification")
        if "book" in operations and self.side_effect != "BOOKING": raise ValueError("Booking classification required")
        if "charge" in operations and self.side_effect != "PAYMENT": raise ValueError("Payment classification required")
        if self.kind == "DATA" and (not self.data_access or self.side_effect != "READ_ONLY"): raise ValueError("Data bindings require constrained read-only access")
        if self.kind == "TOOL" and self.data_access: raise ValueError("Tool binding cannot contain index metadata")
        if self.side_effect != "READ_ONLY" and not self.write_policy: raise ValueError("Bounded write policy required")
        if self.side_effect == "READ_ONLY" and self.write_policy: raise ValueError("Read-only binding cannot declare writes")
        self.allowed_operations = sorted(operations)
        return self


class VersionRange(Strict):
    minimum: int = Field(ge=1, le=10000)
    maximum: int = Field(ge=1, le=10000)

    @model_validator(mode="after")
    def ordered(self):
        if self.minimum > self.maximum: raise ValueError("Invalid supported range")
        return self


class PlatformDocument(Strict):
    component: Literal["STUDIO", "RUNTIME"]
    artifact_digest: Digest
    source_commit: str = Field(pattern=r"^[a-f0-9]{7,64}$")
    tag: str = Field(min_length=1, max_length=100)
    manifest_versions: VersionRange
    contracts: dict[str, VersionRange] = Field(default_factory=dict, max_length=100)
    capabilities: list[str] = Field(default_factory=list, max_length=100)


class SelectionInput(Strict):
    expected_generation: int = Field(ge=0)
    binding_set_id: str
    studio_release_id: str
    runtime_release_id: str
    enabled_capabilities: list[str] = Field(default_factory=list, max_length=100)
