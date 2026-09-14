"""Versioned, behavior-defining Agent Manifest contract."""
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


SCHEMA_VERSION = 1
KEY = re.compile(r"^[a-z][a-z0-9_]{1,99}$")
REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}(?::[A-Za-z0-9][A-Za-z0-9._-]{0,49})?$")
DEPENDENCY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}:v[0-9][A-Za-z0-9._-]{0,48}$")


class ManifestModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ModelConfiguration(ManifestModel):
    provider: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=200)
    parameters: dict[str, Any] = Field(default_factory=dict)


class DeclaredCapability(ManifestModel):
    key: str
    description: str = Field(min_length=1, max_length=2000)

    @field_validator("key")
    @classmethod
    def valid_key(cls, value):
        if not KEY.fullmatch(value):
            raise ValueError("must be a stable snake_case machine key")
        return value


class RoutingMetadata(ManifestModel):
    topics: list[str] = Field(default_factory=list, max_length=100)
    positive_utterances: list[str] = Field(default_factory=list, max_length=100)
    negative_utterances: list[str] = Field(default_factory=list, max_length=100)
    required_entities: list[str] = Field(default_factory=list, max_length=100)
    optional_entities: list[str] = Field(default_factory=list, max_length=100)
    boundaries: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("topics", "positive_utterances", "negative_utterances", "required_entities", "optional_entities", "boundaries")
    @classmethod
    def nonempty_unique_values(cls, values):
        if any(not value.strip() or len(value) > 1000 for value in values):
            raise ValueError("items must be nonempty and at most 1000 characters")
        if len(values) != len(set(values)):
            raise ValueError("items must be unique")
        return values

    @model_validator(mode="after")
    def entity_sets_do_not_overlap(self):
        if set(self.required_entities) & set(self.optional_entities):
            raise ValueError("required and optional entities must not overlap")
        return self


class AgentManifest(ManifestModel):
    description: str = Field(min_length=1, max_length=4000)
    system_prompt: str = Field(min_length=1, max_length=100_000)
    model: ModelConfiguration
    capabilities: list[DeclaredCapability] = Field(min_length=1, max_length=100)
    routing: RoutingMetadata
    tool_dependencies: list[str] = Field(default_factory=list, max_length=100)
    data_source_dependencies: list[str] = Field(default_factory=list, max_length=100)
    input_schema_ref: str
    output_schema_ref: str
    permissions: dict[str, Any] = Field(default_factory=dict)
    risk: dict[str, Any] = Field(default_factory=dict)

    @field_validator("tool_dependencies", "data_source_dependencies")
    @classmethod
    def logical_dependencies(cls, values):
        for value in values:
            if "://" in value or not DEPENDENCY.fullmatch(value):
                raise ValueError("dependencies must be logical/versioned references, never physical URLs")
        if len(values) != len(set(values)):
            raise ValueError("dependencies must be unique")
        return values

    @field_validator("input_schema_ref", "output_schema_ref")
    @classmethod
    def contract_reference(cls, value):
        if "://" in value or not REFERENCE.fullmatch(value):
            raise ValueError("must be a logical schema reference")
        return value

    @model_validator(mode="after")
    def unique_capabilities(self):
        keys = [capability.key for capability in self.capabilities]
        if len(keys) != len(set(keys)):
            raise ValueError("capability keys must be unique")
        return self


def validate_manifest(schema_version: int, value: dict) -> AgentManifest:
    if schema_version != SCHEMA_VERSION:
        raise ValueError(f"Unsupported manifest_schema_version {schema_version}")
    return AgentManifest.model_validate(value)
