"""Explicit local exposure authority; governance serializes all registry writers."""
from sqlalchemy import select
from . import authorization as auth, domain, promotion_domain as promotion, release_domain as release, registry
from .errors import DomainError
from .models import Agent, AgentManifestRecord, CapabilityRegistryEntry
from .release_models import EnvironmentRelease, ReleaseExecution, ReleaseSmokeEvidence, RolloutAssignment, RolloutRevision, RegistryActivation


def ready(db, row):
    release.eligible(db, row)
    work = db.get(ReleaseExecution, row.id)
    smoke = db.scalar(select(ReleaseSmokeEvidence).where(ReleaseSmokeEvidence.release_id == row.id, ReleaseSmokeEvidence.outcome == 'PASS')
        .order_by(ReleaseSmokeEvidence.created_at.desc()).limit(1))
    if work.state != 'READY' or not smoke or smoke.intent_digest != row.digest or smoke.context_fingerprint != row.intent['context_fingerprint']: release.fail('CURRENT_RELEASE_SMOKE_REQUIRED')


def current(db, agent_id, environment):
    pointer = db.get(RolloutAssignment, (agent_id, environment))
    return db.get(RolloutRevision, pointer.revision_id) if pointer else None


def _authorizer_current(db, row, revision):
    permission = 'rollback.invoke' if revision.action == 'ROLLBACK' else 'release.manage'
    if permission not in auth.permissions(db, auth.Principal(revision.authorized_by), row.agent_id): return False
    if row.environment != 'DEV':
        from .models import PromotionRequest
        return promotion._independent(db, revision.authorized_by, db.get(Agent, row.agent_id), db.get(PromotionRequest, row.approval_id))
    return True


def route_eligible(db, row):
    try:
        ready(db, row)
        revision = current(db, row.agent_id, row.environment)
        if not revision or revision.action == 'PAUSE' or revision.primary_id != row.id: return False
        activation = db.scalar(select(RegistryActivation).where(RegistryActivation.release_id == row.id, RegistryActivation.kind == 'ACTIVE')
            .order_by(RegistryActivation.created_at.desc(), RegistryActivation.id.desc()).limit(1))
        if not activation or not _authorizer_current(db, row, db.get(RolloutRevision, activation.rollout_id)): return False
        manifest = db.get(AgentManifestRecord, row.version_id).document
        expected = {c['key'] for c in manifest['capabilities']}
        active = set(db.scalars(select(CapabilityRegistryEntry.capability_key).where(CapabilityRegistryEntry.release_id == row.id,
            CapabilityRegistryEntry.status == 'ACTIVE', CapabilityRegistryEntry.verification == 'VERIFIED')))
        return active == expected
    except DomainError: return False


def entry_eligible(db, entry):
    row = db.get(EnvironmentRelease, entry.release_id) if entry.release_id else None
    valid = bool(entry.status == 'ACTIVE' and entry.verification == 'VERIFIED' and row and route_eligible(db, row))
    if not valid and row and entry.status == 'ACTIVE':
        from .release_models import ReleaseEvent
        if not db.scalar(select(ReleaseEvent.id).where(ReleaseEvent.release_id == row.id, ReleaseEvent.kind == 'ROUTE_INELIGIBLE')):
            release.event(db, row, 'ROUTE_INELIGIBLE', 'system:release', {'desired_route': 'NONE', 'external_stop_confirmed': False})
    return valid


def _clear(db, actor, entries, revision, kind='SUPERSEDED'):
    for entry in entries:
        if entry.status != 'ACTIVE': continue
        entry.status = 'SUPERSEDED' if kind == 'SUPERSEDED' else 'UNPUBLISHED'
        entry.active_slot = None; entry.ended_at = promotion.utcnow()
        if entry.release_id: db.add(RegistryActivation(release_id=entry.release_id, rollout_id=revision.id, entry_id=entry.id, kind=kind))
        registry._audit(db, actor, 'registry.superseded' if kind == 'SUPERSEDED' else 'registry.unpublished', entry, entry.provider_id)
    db.flush()


def _activate(db, actor, row, revision):
    manifest = db.get(AgentManifestRecord, row.version_id).document
    keys = {c['key'] for c in manifest['capabilities']}
    # Expanding a collision to all descriptors of the old release avoids leaving
    # an incomplete old capability bundle as an apparently valid primary.
    active = list(db.scalars(select(CapabilityRegistryEntry).where(CapabilityRegistryEntry.environment == row.environment, CapabilityRegistryEntry.status == 'ACTIVE')))
    displaced = {e.release_id for e in active if e.capability_key in keys and e.release_id}
    affected = [e for e in active if e.capability_key in keys or e.release_id in displaced or e.provider_id == row.agent_id]
    for key in sorted(keys | {e.capability_key for e in affected}): registry._publication_lock(db, row.environment, key)
    _clear(db, actor, affected, revision)
    for capability in sorted(manifest['capabilities'], key=lambda c: c['key']):
        entry = db.scalar(select(CapabilityRegistryEntry).where(CapabilityRegistryEntry.environment == row.environment,
            CapabilityRegistryEntry.capability_key == capability['key'], CapabilityRegistryEntry.version_id == row.version_id))
        if not entry:
            from .models import AgentVersion
            version = db.get(AgentVersion, row.version_id)
            entry = CapabilityRegistryEntry(environment=row.environment, capability_key=capability['key'], provider_type='agent', provider_id=row.agent_id,
                provider_version=version.number, version_id=row.version_id, input_schema_ref=manifest['input_schema_ref'], output_schema_ref=manifest['output_schema_ref'],
                routing_metadata={**manifest['routing'], 'description': capability['description']}, quality_metadata={}, health_metadata={'status': 'LOCAL_SIMULATED'})
            db.add(entry)
        entry.status = 'ACTIVE'; entry.active_slot = 'ACTIVE'; entry.ended_at = None; entry.superseded_by_id = None
        entry.release_id = row.id; entry.verification = 'VERIFIED'
        entry.health_metadata = {'status': 'LOCAL_SIMULATED', 'serving_authority': 'LOCAL_RELEASE'}
        entry.published_at = promotion.utcnow()
        db.flush()
        db.add(RegistryActivation(release_id=row.id, rollout_id=revision.id, entry_id=entry.id, kind='ACTIVE'))
        for prior in affected:
            if prior.id != entry.id and prior.capability_key == entry.capability_key: prior.superseded_by_id = entry.id
        registry._audit(db, actor, 'registry.published', entry, row.agent_id, environment=row.environment, capability_key=entry.capability_key, version_id=row.version_id)


def command(db, actor, agent_id, environment, action, expected_generation, release_id=None):
    promotion.lock_governance(db)
    if environment not in release.TARGET: release.fail("INVALID_RELEASE_ENVIRONMENT", 422)
    auth.require(db, actor, 'rollback.invoke' if action == 'ROLLBACK' else 'release.manage', agent_id)
    if not db.get(Agent, agent_id): release.fail("Resource not found", 404)
    previous = current(db, agent_id, environment)
    generation = previous.generation if previous else 0
    if generation != expected_generation: release.fail('ROLLOUT_GENERATION_CONFLICT')
    if action not in {'INTERNAL', 'CANARY', 'FULL', 'PAUSE', 'ROLLBACK'}: release.fail('INVALID_ROLLOUT_ACTION', 422)
    primary, candidate = (previous.primary_id, previous.candidate_id) if previous else (None, None)
    allocation = 0
    row = None
    if action != 'PAUSE':
        row = domain.get(db, EnvironmentRelease, release_id)
        if row.agent_id != agent_id or row.environment != environment: release.fail('Resource not found', 404)
        ready(db, row)
        if environment != 'DEV':
            from .models import PromotionRequest
            if not promotion._independent(db, actor.name, db.get(Agent, agent_id), db.get(PromotionRequest, row.approval_id)): release.fail('INDEPENDENT_ROLLOUT_AUTHORIZER_REQUIRED', 403)
    if action == 'INTERNAL': candidate = row.id
    elif action == 'CANARY':
        if not previous or previous.candidate_id != row.id or previous.action != 'INTERNAL' or not primary: release.fail('INTERNAL_CANDIDATE_AND_PRIMARY_REQUIRED')
        if not route_eligible(db, db.get(EnvironmentRelease, primary)): release.fail('PRIMARY_ROUTE_INELIGIBLE')
        old_manifest = db.get(AgentManifestRecord, db.get(EnvironmentRelease, primary).version_id).document
        new_manifest = db.get(AgentManifestRecord, row.version_id).document
        if ({c['key'] for c in old_manifest['capabilities']} != {c['key'] for c in new_manifest['capabilities']}
            or old_manifest['input_schema_ref'] != new_manifest['input_schema_ref'] or old_manifest['output_schema_ref'] != new_manifest['output_schema_ref']):
            release.fail('CANARY_CAPABILITY_CONTRACT_MISMATCH')
        candidate, allocation = row.id, 10
    elif action == 'FULL':
        if not previous or previous.candidate_id != row.id or previous.action not in {'INTERNAL','CANARY'}: release.fail('INTERNAL_OR_CANARY_REQUIRED')
        primary, candidate, allocation = row.id, None, 100
    elif action == 'ROLLBACK':
        if not db.scalar(select(RegistryActivation.id).where(RegistryActivation.release_id == row.id, RegistryActivation.kind == 'ACTIVE')): release.fail('HISTORICAL_ACTIVATION_REQUIRED')
        primary, candidate, allocation = row.id, None, 100
    else: primary, candidate = None, None
    revision = RolloutRevision(agent_id=agent_id, environment=environment, generation=generation+1,
        primary_id=primary, candidate_id=candidate, allocation=allocation, action=action, authorized_by=actor.name)
    db.add(revision); db.flush()
    if action in {'FULL','ROLLBACK'}: _activate(db, actor, row, revision)
    elif action == 'PAUSE':
        entries = list(db.scalars(select(CapabilityRegistryEntry).where(CapabilityRegistryEntry.provider_id == agent_id,
            CapabilityRegistryEntry.environment == environment, CapabilityRegistryEntry.status == 'ACTIVE')))
        for key in sorted(e.capability_key for e in entries): registry._publication_lock(db, environment, key)
        _clear(db, actor, entries, revision, 'PAUSED')
    pointer = db.get(RolloutAssignment, (agent_id, environment))
    if pointer: pointer.generation, pointer.revision_id = revision.generation, revision.id
    else: db.add(RolloutAssignment(agent_id=agent_id, environment=environment, generation=revision.generation, revision_id=revision.id))
    if row: release.event(db, row, action, actor.name, {'generation': revision.generation, 'allocation': allocation})
    promotion._audit(db, actor, 'release.rollout.' + action.lower(), revision, agent_id)
    return revision


def simulate_route(db, agent_id, environment, bucket):
    promotion.lock_governance(db)
    revision = current(db, agent_id, environment)
    if not revision or revision.action == 'PAUSE' or not revision.primary_id: return None
    primary = db.get(EnvironmentRelease, revision.primary_id)
    if not route_eligible(db, primary): return None
    if revision.action == 'CANARY' and bucket < revision.allocation:
        candidate = db.get(EnvironmentRelease, revision.candidate_id)
        try: ready(db, candidate)
        except DomainError: return None
        if not _authorizer_current(db, candidate, revision): return None
        return candidate.id
    return primary.id
