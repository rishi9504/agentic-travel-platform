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
    verification: str
    release_id: str | None

    def as_dict(self):
        return asdict(self)


class CapabilitySearch(Protocol):
    def search(self, db, query: CapabilitySearchQuery) -> list[CapabilitySearchResult]: ...


class SqlCapabilitySearch:
    """Structured baseline; callers are independent of SQL and future retrieval engines."""

    def search(self, db, query):
        if query.environment not in ELIGIBLE_STATE or not 1 <= query.limit <= 100:
            raise DomainError("Invalid registry search", 422)
        from .promotion_domain import lock_governance
        from .rollout_domain import entry_eligible
        lock_governance(db)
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
        if query.active_only:
            rows = [row for row in rows if entry_eligible(db, row)]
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
        verification=entry.verification, release_id=entry.release_id,
    )


def _publication_lock(db, environment, capability_key):
    if db.bind.dialect.name == "postgresql":
        key = f"capability-registry:{environment}:{capability_key}"
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": key})


def publish(db, version_id, environment, actor):
    """Compatibility endpoint: return an eligible full activation, never create exposure."""
    from . import promotion_domain as promotion, rollout_domain as rollout, domain
    from .release_models import EnvironmentRelease
    promotion.lock_governance(db)
    if environment not in ELIGIBLE_STATE: raise DomainError("Unknown registry environment", 422)
    version = domain.get(db, AgentVersion, version_id)
    auth.require(db, actor, "registry.publish", version.agent_id)
    if version.content_format != "AGENT_MANIFEST": raise DomainError("Legacy configuration versions cannot be published; create a validated manifest version")
    revision = rollout.current(db, version.agent_id, environment)
    row = db.get(EnvironmentRelease, revision.primary_id) if revision and revision.primary_id else None
    if not row or row.version_id != version_id or not rollout.route_eligible(db, row):
        raise DomainError("ELIGIBLE_FULL_RELEASE_ACTIVATION_REQUIRED")
    return list(db.scalars(select(CapabilityRegistryEntry).where(CapabilityRegistryEntry.release_id == row.id,
        CapabilityRegistryEntry.status == "ACTIVE").order_by(CapabilityRegistryEntry.capability_key)))


def change_status(db, entry_id, status, actor):
    from .promotion_domain import lock_governance
    lock_governance(db)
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
