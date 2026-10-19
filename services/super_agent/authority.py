"""Live admission of exact release context. No SQL lock spans adapter execution."""
from services.studio_api import authorization as auth, promotion_domain as promotion, rollout_domain as rollout
from services.studio_api.errors import DomainError
from services.studio_api.models import CapabilityRegistryEntry, AgentManifestRecord
from services.studio_api.release_models import EnvironmentRelease
from services.studio_api.binding_models import BindingSetVersion, EnvironmentBindingVersion, PlatformRelease
from services.studio_api.registry import CapabilitySearchQuery, SqlCapabilitySearch
from .contracts import Candidate
import hashlib
from .operation_policy import Contracts

class RuntimeAuthority:
    def __init__(self, factory, search=None):
        self.factory, self.search = factory, search or SqlCapabilitySearch()
        self.contracts=Contracts()

    def authorize_request(self, db, actor, environment):
        auth.require_any_scope(db, actor, "runtime.consume")
        if environment != "PROD": auth.require_any_scope(db, actor, "runtime.preview")

    def candidate(self, db, actor, context, entry):
        self.authorize_request(db, actor, context.request.environment)
        if context.request.environment != "PROD": auth.require(db, actor, "runtime.preview", entry.provider_id)
        auth.require(db,actor,"runtime.consume",entry.provider_id)
        if entry.environment != context.request.environment or not rollout.entry_eligible(db, entry):
            raise DomainError("RUNTIME_ROUTE_INELIGIBLE")
        if entry.health_metadata.get("status", "").upper() not in {"LOCAL_SIMULATED", "HEALTHY"}:
            raise DomainError("RUNTIME_CAPABILITY_UNHEALTHY")
        selected = rollout.simulate_route(db, entry.provider_id, entry.environment, int(hashlib.sha256((context.seed+entry.provider_id+entry.environment).encode()).hexdigest()[:8],16)%100)
        if not selected: raise DomainError("RUNTIME_NO_ROUTE")
        release = db.get(EnvironmentRelease, selected)
        manifest = db.get(AgentManifestRecord, release.version_id).document
        if entry.capability_key not in {c["key"] for c in manifest["capabilities"]}:
            raise DomainError("RUNTIME_CONTRACT_MISMATCH")
        self.contracts.known(manifest)
        revision=rollout.current(db,entry.provider_id,entry.environment)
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
        resources={}
        for id in bindings.binding_ids:
            document = db.get(EnvironmentBindingVersion,id).document
            resources[document["dependency"]]=document["resource_scope"]
            if document["side_effect"] != "READ_ONLY" or "search" not in document["allowed_operations"]:
                raise DomainError("RUNTIME_READ_ONLY_BINDING_REQUIRED")
        return Candidate(entry_id=entry.id, agent_id=entry.provider_id, version_id=release.version_id,
            release_id=release.id, revision_id=release.revision_id, fingerprint=release.intent["context_fingerprint"],
            capability=entry.capability_key,handle=hashlib.sha256((entry.id+release.id+str(revision.generation)).encode()).hexdigest()[:24],
            rollout_generation=revision.generation,rollout_id=revision.id,manifest_digest=release.intent["target_digest"],
            intent_digest=release.digest,studio_release_id=release.intent["studio_release_id"],runtime_release_id=release.intent["runtime_release_id"],
            studio_digest=db.get(PlatformRelease,release.intent["studio_release_id"]).artifact_digest,
            runtime_digest=db.get(PlatformRelease,release.intent["runtime_release_id"]).artifact_digest,resources=resources,
            input_schema_ref=manifest["input_schema_ref"],output_schema_ref=manifest["output_schema_ref"],tools=manifest["tool_dependencies"],
            required_entities=manifest["routing"]["required_entities"], required_permissions=required)

    def retrieve(self, context):
        actor = auth.Principal(context.actor)
        with self.factory.begin() as db:
            promotion.lock_governance(db)
            self.authorize_request(db, actor, context.request.environment)
            scope = auth.readable_agent_ids(db,actor,"runtime.consume")
            found = self.search.search(db,CapabilitySearchQuery(environment=context.request.environment,
                topics=tuple(context.classification.topics), provider_ids=scope, limit=5))
            result=[]
            for item in found[:5]:
                entry=db.get(CapabilityRegistryEntry,item.entry_id)
                if not entry: continue
                try: candidate=self.candidate(db,actor,context,entry)
                except DomainError: continue
                if candidate.capability not in context.excluded: result.append(candidate)
            return result

    def check_in_transaction(self,db,context,candidate):
        entry=db.get(CapabilityRegistryEntry,candidate.entry_id)
        if not entry:raise DomainError("RUNTIME_ROUTE_INELIGIBLE")
        current=self.candidate(db,auth.Principal(context.actor),context,entry)
        if current!=candidate:raise DomainError("RUNTIME_SELECTION_CHANGED")

    def check(self,context,candidate):
        with self.factory.begin() as db:
            promotion.lock_governance(db)
            self.check_in_transaction(db,context,candidate)
