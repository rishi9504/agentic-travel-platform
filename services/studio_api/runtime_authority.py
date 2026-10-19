"""Live admission of exact release context. No SQL lock spans adapter execution."""
from . import authorization as auth, promotion_domain as promotion, rollout_domain as rollout
from .errors import DomainError
from .models import CapabilityRegistryEntry, AgentManifestRecord
from .release_models import EnvironmentRelease
from .binding_models import BindingSetVersion, EnvironmentBindingVersion
from .registry import CapabilitySearchQuery, SqlCapabilitySearch
from .runtime_contracts import Candidate

class RuntimeAuthority:
    def __init__(self, factory, search=None):
        self.factory, self.search = factory, search or SqlCapabilitySearch()

    def authorize_request(self, db, actor, environment):
        auth.require(db, actor, "runtime.consume")
        if environment != "PROD": auth.require_any_scope(db, actor, "registry.read")

    def candidate(self, db, actor, context, entry):
        self.authorize_request(db, actor, context.request.environment)
        if context.request.environment != "PROD": auth.require(db, actor, "registry.read", entry.provider_id)
        if entry.environment != context.request.environment or not rollout.entry_eligible(db, entry):
            raise DomainError("RUNTIME_ROUTE_INELIGIBLE")
        if entry.health_metadata.get("status", "").upper() not in {"LOCAL_SIMULATED", "HEALTHY"}:
            raise DomainError("RUNTIME_CAPABILITY_UNHEALTHY")
        selected = rollout.simulate_route(db, entry.provider_id, entry.environment, context.bucket)
        if not selected: raise DomainError("RUNTIME_NO_ROUTE")
        release = db.get(EnvironmentRelease, selected)
        manifest = db.get(AgentManifestRecord, release.version_id).document
        if entry.capability_key not in {c["key"] for c in manifest["capabilities"]}:
            raise DomainError("RUNTIME_CONTRACT_MISMATCH")
        permissions = manifest["permissions"]
        if set(permissions) - {"required_permissions", "placeholder"}:
            raise DomainError("RUNTIME_PERMISSION_DECLARATION_UNSUPPORTED")
        if "placeholder" in permissions and permissions["placeholder"] != "future-policy":
            raise DomainError("RUNTIME_PERMISSION_DECLARATION_UNSUPPORTED")
        required = permissions.get("required_permissions", [])
        if not isinstance(required,list) or any(not isinstance(p,str) or p not in auth.ALL_PERMISSIONS for p in required):
            raise DomainError("RUNTIME_PERMISSION_DECLARATION_UNSUPPORTED")
        for permission in required: auth.require(db, actor, permission, entry.provider_id)
        bindings = db.get(BindingSetVersion, release.intent["binding_set_id"])
        for id in bindings.binding_ids:
            document = db.get(EnvironmentBindingVersion,id).document
            if document["side_effect"] != "READ_ONLY" or "search" not in document["allowed_operations"]:
                raise DomainError("RUNTIME_READ_ONLY_BINDING_REQUIRED")
        return Candidate(entry_id=entry.id, agent_id=entry.provider_id, version_id=release.version_id,
            release_id=release.id, revision_id=release.revision_id, fingerprint=release.intent["context_fingerprint"],
            capability=entry.capability_key, tools=manifest["tool_dependencies"],
            required_entities=manifest["routing"]["required_entities"], required_permissions=required)

    def retrieve(self, context):
        actor = auth.Principal(context.actor)
        with self.factory.begin() as db:
            promotion.lock_governance(db)
            self.authorize_request(db, actor, context.request.environment)
            scope = None if context.request.environment == "PROD" else auth.readable_agent_ids(db,actor,"registry.read")
            found = self.search.search(db,CapabilitySearchQuery(environment=context.request.environment,
                topics=tuple(context.classification.topics), provider_ids=scope, limit=20))
            result=[]
            for item in found[:20]:
                entry=db.get(CapabilityRegistryEntry,item.entry_id)
                if not entry: continue
                try: candidate=self.candidate(db,actor,context,entry)
                except DomainError: continue
                if candidate.capability not in context.excluded: result.append(candidate)
            return result

    def check(self, context, candidate):
        with self.factory.begin() as db:
            promotion.lock_governance(db)
            entry=db.get(CapabilityRegistryEntry,candidate.entry_id)
            if not entry: raise DomainError("RUNTIME_ROUTE_INELIGIBLE")
            current=self.candidate(db,auth.Principal(context.actor),context,entry)
            if current != candidate: raise DomainError("RUNTIME_SELECTION_CHANGED")
