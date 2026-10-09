"""Explicit local control-plane fixtures; never provisions remote access."""
import argparse
import json
import time
from datetime import timedelta
from sqlalchemy import select
from . import binding_domain as binding, domain, promotion_domain as promotion
from .authorization import Principal
from .database import session_factory
from .models import Agent, AgentVersion
from .binding_models import EnvironmentSelection, EnvironmentSelectionRevision, PlatformRelease


def manifest(*, data=False):
    return {"description": "Local binding fixture", "system_prompt": "Use only scoped logical dependencies", "model": {"provider": "fake", "model": "fake"},
        "capabilities": [{"key": "binding_demo", "description": "Local binding demo"}], "routing": {},
        "tool_dependencies": [] if data else ["ticket.create:v1"], "data_source_dependencies": ["retrieval:v1"] if data else [],
        "input_schema_ref": "input:v1", "output_schema_ref": "output:v1", "risk": {"level": "HIGH"}}


def binding_document(agent_id, *, data=False, assurance="SANDBOX", dependency_environment="UAT", operations=None):
    return {"dependency": "retrieval:v1" if data else "ticket.create:v1", "kind": "DATA" if data else "TOOL",
        "contract_digest": "sha256:" + "1" * 64, "endpoint_reference": "ref:local/fixture", "service_identity_reference": "ref:identity/scoped",
        "secret_reference": "ref:secrets/fixture", "resource_scope": "fixture-queue", "quota_scope": "fixture-budget",
        "dependency_environment": dependency_environment, "allowed_operations": operations or (["search"] if data else ["create"]),
        "side_effect": "READ_ONLY" if data else "TICKET", "assurance": assurance,
        "write_policy": None if data else {"max_operations": 2, "downstream_idempotency_required": True},
        "data_access": {"tenant_scope": agent_id, "document_scopes": ["approved-corpus"], "index_version": "index-v1", "pipeline_version": "pipeline-v1",
            "max_age_seconds": 86400, "observed_at": promotion.utcnow().isoformat()} if data else None}


def prepare_context(db, actor, version, *, env="UAT", data=False, assurance="SANDBOX", dependency_environment=None, operations=None, incompatible=False, seconds=86400):
    row = binding.publish_binding(db, actor, version.agent_id, env, binding_document(version.agent_id, data=data, assurance=assurance,
        dependency_environment=dependency_environment or env, operations=operations))
    kinds = ["ENFORCEMENT"] + (["DATA_AUTHORIZATION"] if data else []) + (["EQUIVALENCE"] if assurance == "EQUIVALENT" else [])
    attestations = [binding.attest(db, actor, row.id, kind, "ref:evidence/local", "sha256:" + "2" * 64,
        promotion.utcnow() + timedelta(seconds=seconds)) for kind in kinds]
    db.flush()
    bindings = binding.publish_set(db, actor, version.agent_id, env, "local-demo", [row.id], ["binding_demo"])
    db.flush()
    releases = []
    for component in ("STUDIO", "RUNTIME"):
        digest = "sha256:" + ("3" if component == "STUDIO" else "5" if incompatible else "4") * 64
        release = db.scalar(select(PlatformRelease).where(PlatformRelease.component == component, PlatformRelease.artifact_digest == digest))
        if not release:
            release = binding.publish_platform(db, actor, {"component": component, "artifact_digest": digest, "source_commit": "abcdef1",
                "tag": "local-fixture", "manifest_versions": {"minimum": 1, "maximum": 1},
                "contracts": {} if incompatible and component == "RUNTIME" else {"ticket.create": {"minimum": 1, "maximum": 1}, "retrieval": {"minimum": 1, "maximum": 1}}, "capabilities": ["binding_demo"]})
            db.flush()
        releases.append(release)
    current = db.get(EnvironmentSelection, (version.agent_id, env))
    revision = binding.select_environment(db, actor, version.agent_id, env, {"expected_generation": current.generation if current else 0,
        "binding_set_id": bindings.id, "studio_release_id": releases[0].id, "runtime_release_id": releases[1].id, "enabled_capabilities": ["binding_demo"]})
    return {"binding": row.id, "set": bindings.id, "revision": revision.id, "attestations": [r.id for r in attestations]}


def seed(factory, admin_subject="reviewer"):
    admin, owner = Principal(admin_subject), Principal("builder")
    output = {}
    for scenario in ("sandbox-ticket", "shared-retrieval", "changed-operation-scope", "expired-equivalence", "incompatible-runtime"):
        name = "Task 005.1 demo: " + scenario
        with factory.begin() as db:
            agent = db.scalar(select(Agent).where(Agent.name == name))
            if agent:
                version = db.scalar(select(AgentVersion).where(AgentVersion.agent_id == agent.id))
                current = db.get(EnvironmentSelection, (agent.id, "UAT"))
                ids = {"revision": current.revision_id}
            else:
                agent = domain.create_agent(db, name, "Simulated control-plane fixture", owner)
                version = domain.create_version(db, agent.id, actor=owner, manifest_schema_version=1, manifest=manifest(data=scenario == "shared-retrieval"))
                request = domain.request_promotion(db, version.id, "DEV_READY", owner)
                domain.review(db, request.id, "EVALUATION", "APPROVED", "Fixture review", admin)
                domain.decide(db, request.id, "APPROVED", "Bootstrap", admin)
                promotion.approve_risk(db, admin, version.id, "HIGH")
                ids = prepare_context(db, admin, version, data=scenario == "shared-retrieval", dependency_environment="PROD" if scenario == "shared-retrieval" else "UAT",
                    assurance="EQUIVALENT" if scenario == "expired-equivalence" else "EXACT" if scenario == "shared-retrieval" else "SANDBOX",
                    incompatible=scenario == "incompatible-runtime", seconds=1 if scenario == "expired-equivalence" else 86400)
                if scenario == "changed-operation-scope":
                    ids["original_revision"] = ids["revision"]
                    ids.update(prepare_context(db, admin, version, operations=["create", "update"]))
            version_id, agent_id = version.id, agent.id
        if scenario == "expired-equivalence": time.sleep(1.05)
        with factory.begin() as db:
            validation = binding.validate(db, admin, version_id, ids["revision"])
            output[scenario] = {"agent_id": agent_id, "version_id": version_id, **ids, "outcome": validation.outcome, "blockers": validation.blockers}
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--admin-subject", default="reviewer")
    args = parser.parse_args()
    print(json.dumps(seed(session_factory(), args.admin_subject), indent=2))


if __name__ == "__main__": main()
