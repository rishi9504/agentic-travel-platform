"""Provider-neutral capability search contract and SQLAlchemy implementation."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Protocol
from uuid import uuid4

from sqlalchemy import select, text

from . import authorization as auth
from .errors import DomainError
from .manifest import validate_manifest
from .models import Agent, AgentManifestRecord, AgentVersion, CapabilityRegistryEntry


ELIGIBLE_STATE = {"DEV": "DEV_READY", "UAT": "UAT_READY", "STAGING": "STAGING", "PROD": "PRODUCTION"}
TERMINAL_STATUSES = {"UNPUBLISHED", "DEPRECATED"}


@dataclass(frozen=True)
class CapabilitySearchQuery:
    environment: str
    capability: str | None = None
    text: str | None = None
    topics: tuple[str, ...] = ()
    provider_type: str | None = None
    active_only: bool = True
    limit: int = 20
    provider_ids: frozenset[str] | None = None


@dataclass(frozen=True)
class CapabilitySearchResult:
    entry_id: str
    environment: str
    capability_key: str
    provider_type: str
    provider_id: str
    provider_version: int
    version_id: str
    input_schema_ref: str
    output_schema_ref: str
    routing: dict
    quality: dict
    health: dict
    status: str
    published_at: datetime

    def as_dict(self):
        return asdict(self)


class CapabilitySearch(Protocol):
    def search(self, db, query: CapabilitySearchQuery) -> list[CapabilitySearchResult]: ...


class SqlCapabilitySearch:
    """Structured baseline; callers are independent of SQL and future retrieval engines."""

    def search(self, db, query):
        if query.environment not in ELIGIBLE_STATE or not 1 <= query.limit <= 100:
            raise DomainError("Invalid registry search", 422)
        statement = select(CapabilityRegistryEntry).where(CapabilityRegistryEntry.environment == query.environment)
        if query.active_only:
            statement = statement.where(CapabilityRegistryEntry.status == "ACTIVE")
        if query.capability:
            statement = statement.where(CapabilityRegistryEntry.capability_key == query.capability)
        if query.provider_type:
            statement = statement.where(CapabilityRegistryEntry.provider_type == query.provider_type)
        if query.provider_ids is not None:
            if not query.provider_ids:
                return []
            statement = statement.where(CapabilityRegistryEntry.provider_id.in_(query.provider_ids))
        rows = db.scalars(statement.order_by(CapabilityRegistryEntry.published_at.desc(), CapabilityRegistryEntry.id).limit(500)).all()
        wanted_topics = {topic.casefold() for topic in query.topics}
        needle = query.text.casefold() if query.text else None

        def score(entry):
            routing = entry.routing_metadata
            topics = {topic.casefold() for topic in routing.get("topics", [])}
            if wanted_topics and not wanted_topics.intersection(topics):
                return None
            excluded = " ".join([
                *routing.get("negative_utterances", []),
                *routing.get("boundaries", []),
            ]).casefold()
            searchable = " ".join([
                entry.capability_key,
                routing.get("description", ""),
                *routing.get("topics", []),
                *routing.get("positive_utterances", []),
            ]).casefold()
            if needle and needle in excluded:
                return None
            if needle and needle not in searchable:
                return None
            return (2 if needle and needle in entry.capability_key.casefold() else 0) + len(wanted_topics.intersection(topics))

        ranked = [(score(row), row) for row in rows]
        ranked = [(rank, row) for rank, row in ranked if rank is not None]
        ranked.sort(key=lambda item: (item[0], item[1].published_at, item[1].id), reverse=True)
        return [result(row) for _, row in ranked[:query.limit]]


def result(entry):
    published_at = entry.published_at
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    return CapabilitySearchResult(
        entry_id=entry.id, environment=entry.environment, capability_key=entry.capability_key,
        provider_type=entry.provider_type, provider_id=entry.provider_id,
        provider_version=entry.provider_version, version_id=entry.version_id,
        input_schema_ref=entry.input_schema_ref, output_schema_ref=entry.output_schema_ref,
        routing=entry.routing_metadata, quality=entry.quality_metadata,
        health=entry.health_metadata, status=entry.status, published_at=published_at,
    )


def _publication_lock(db, environment, capability_key):
    if db.bind.dialect.name == "postgresql":
        key = f"capability-registry:{environment}:{capability_key}"
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": key})


def publish(db, version_id, environment, actor):
    if environment not in ELIGIBLE_STATE:
        raise DomainError("Unknown registry environment", 422)
    version = db.scalar(select(AgentVersion).where(AgentVersion.id == version_id).with_for_update())
    if version is None:
        raise DomainError("Resource not found", 404)
    agent = db.scalar(select(Agent).where(Agent.id == version.agent_id).with_for_update())
    auth.require(db, actor, "registry.publish", agent.id)
    record = db.get(AgentManifestRecord, version.id)
    if version.content_format != "AGENT_MANIFEST" or record is None:
        raise DomainError("Legacy configuration versions cannot be published; create a validated manifest version")
    try:
        manifest = validate_manifest(record.manifest_schema_version, record.document)
    except ValueError as exc:
        raise DomainError(str(exc), 422) from exc

    entries = []
    for capability in sorted(manifest.capabilities, key=lambda item: item.key):
        _publication_lock(db, environment, capability.key)
        exact = db.scalar(select(CapabilityRegistryEntry).where(
            CapabilityRegistryEntry.environment == environment,
            CapabilityRegistryEntry.capability_key == capability.key,
            CapabilityRegistryEntry.version_id == version.id,
        ))
        if exact is not None:
            entries.append(exact)
            continue
        if agent.archived or not version.frozen or version.state != ELIGIBLE_STATE[environment]:
            raise DomainError(f"Version state must be {ELIGIBLE_STATE[environment]} to publish to {environment}")
        current = db.scalar(select(CapabilityRegistryEntry).where(
            CapabilityRegistryEntry.environment == environment,
            CapabilityRegistryEntry.capability_key == capability.key,
            CapabilityRegistryEntry.status == "ACTIVE",
        ).with_for_update())
        routing = {**manifest.routing.model_dump(mode="json"), "description": capability.description}
        entry = CapabilityRegistryEntry(
            id=str(uuid4()),
            environment=environment, capability_key=capability.key, provider_type="agent",
            provider_id=agent.id, provider_version=version.number, version_id=version.id,
            input_schema_ref=manifest.input_schema_ref, output_schema_ref=manifest.output_schema_ref,
            routing_metadata=routing,
            quality_metadata={"task_success": None, "routing_accuracy": None, "p95_latency_ms": None, "average_cost": None},
            health_metadata={"status": "UNKNOWN"},
        )
        if current is not None:
            current.status = "SUPERSEDED"
            current.active_slot = None
            current.ended_at = datetime.now(timezone.utc)
            db.flush()  # Release the unique ACTIVE slot before inserting its replacement.
        db.add(entry)
        db.flush()
        if current is not None:
            current.superseded_by_id = entry.id
            _audit(db, actor, "registry.superseded", current, agent.id, superseded_by_id=entry.id)
        _audit(db, actor, "registry.published", entry, agent.id, environment=environment, capability_key=capability.key, version_id=version.id)
        entries.append(entry)
    return entries


def change_status(db, entry_id, status, actor):
    if status not in TERMINAL_STATUSES:
        raise DomainError("Status must be UNPUBLISHED or DEPRECATED", 422)
    entry = db.scalar(select(CapabilityRegistryEntry).where(CapabilityRegistryEntry.id == entry_id).with_for_update())
    if entry is None:
        raise DomainError("Resource not found", 404)
    auth.require(db, actor, "registry.update", entry.provider_id)
    if entry.status == status:
        return entry
    if status == "UNPUBLISHED" and entry.status != "ACTIVE":
        raise DomainError("Only an ACTIVE registry entry can be unpublished")
    entry.status = status
    entry.active_slot = None
    entry.ended_at = entry.ended_at or datetime.now(timezone.utc)
    _audit(db, actor, f"registry.{status.lower()}", entry, entry.provider_id, environment=entry.environment, capability_key=entry.capability_key)
    return entry


def _audit(db, actor, action, entry, agent_id, **details):
    from .domain import audit
    audit(db, actor, action, entry, agent_id=agent_id, **details)
