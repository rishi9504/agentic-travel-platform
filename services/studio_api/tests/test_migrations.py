from alembic import command
from alembic.config import Config
from sqlalchemy import inspect


def test_migration_round_trip_and_model_consistency(factory):
    config = Config("alembic.ini")
    with factory.kw["bind"].begin() as connection:
        config.attributes["connection"] = connection
        command.check(config)
        command.downgrade(config, "base")
        assert set(inspect(connection).get_table_names()) == {"alembic_version"}
        command.upgrade(config, "head")
        assert set(inspect(connection).get_table_names()) == {
            "runtime_runs", "runtime_traces", "runtime_controls",
            "alembic_version", "agents", "agent_versions", "promotion_requests",
            "promotion_decisions", "audit_events",
            "role_assignments", "authorization_bootstrap", "promotion_reviews",
            "capability_registry_entries",
            "agent_manifests",
            "evaluation_datasets", "dataset_versions", "evaluation_cases",
            "evaluator_definitions", "evaluator_versions", "evaluation_suites",
            "evaluation_suite_versions", "suite_evaluators", "evaluation_runs",
            "case_executions", "execution_attempts", "evaluation_results",
            "run_metrics", "evaluation_artifacts", "quality_observations", "evaluation_execution_grants",
            "governance_lock", "promotion_receipts", "promotion_policies", "promotion_policy_versions",
            "policy_activations", "governed_risks", "promotion_bindings", "policy_evaluations",
            "certification_records", "certification_events", "promotion_exceptions",
            "certification_attempts", "certification_limits",
            "policy_evaluation_events",
            "rollout_revisions", "rollout_assignments", "registry_activations",
            "environment_releases", "release_executions", "release_events", "release_smoke_evidence",
            "environment_binding_versions", "binding_attestations", "binding_set_versions", "platform_releases",
            "environment_selection_revisions", "environment_selections", "binding_validations", "certification_context_assertions",
        }
        command.check(config)


def test_upgrade_preserves_legacy_ownership_decisions_and_audits(factory):
    from datetime import datetime, timezone
    from uuid import uuid4
    import sqlalchemy as sa

    config = Config("alembic.ini")
    with factory.kw["bind"].begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "609b44ae8517")
        metadata = sa.MetaData()
        metadata.reflect(connection)
        ids = {key: str(uuid4()) for key in ["agent", "version", "request", "decision", "audit"]}
        timestamp = datetime.now(timezone.utc)
        connection.execute(metadata.tables["agents"].insert().values(id=ids["agent"], created_at=timestamp, name="Legacy", owner="legacy-owner", description="", archived=False))
        connection.execute(metadata.tables["agent_versions"].insert().values(id=ids["version"], created_at=timestamp, agent_id=ids["agent"], number=1, configuration={"prompt": "original"}, state="DRAFT", frozen=True))
        connection.execute(metadata.tables["promotion_requests"].insert().values(id=ids["request"], created_at=timestamp, version_id=ids["version"], source="DRAFT", target="DEV_READY", status="REJECTED", requested_by="legacy-owner"))
        connection.execute(metadata.tables["promotion_decisions"].insert().values(id=ids["decision"], created_at=timestamp, request_id=ids["request"], outcome="REJECTED", actor="legacy-admin", reason="Preserve me"))
        connection.execute(metadata.tables["audit_events"].insert().values(id=ids["audit"], created_at=timestamp, actor="legacy-admin", action="promotion.rejected", entity_id=ids["request"], details={"reason": "Preserve me"}))
        command.upgrade(config, "head")
        metadata = sa.MetaData()
        metadata.reflect(connection)
        roles = connection.execute(sa.select(metadata.tables["role_assignments"])).mappings().all()
        assert len(roles) == 1 and roles[0]["subject"] == "legacy-owner" and roles[0]["scope_id"] == ids["agent"]
        decision = connection.execute(sa.select(metadata.tables["promotion_decisions"])).mappings().one()
        assert decision["id"] == ids["decision"] and decision["reason"] == "Preserve me"
        request = connection.execute(sa.select(metadata.tables["promotion_requests"])).mappings().one()
        assert request["status"] == "REJECTED" and request["owner_identities"] == ["legacy-owner"]
        events = metadata.tables["audit_events"]
        event = connection.execute(sa.select(events).where(events.c.id == ids["audit"])).mappings().one()
        assert event["scope_id"] == ids["agent"] and event["details"]["reason"] == "Preserve me"
        assert connection.scalar(sa.select(sa.func.count()).select_from(events).where(events.c.action == "role.granted")) == 1
        version = connection.execute(sa.select(metadata.tables["agent_versions"])).mappings().one()
        assert version["frozen"] and version["configuration"] == {"prompt": "original"}
        assert version["content_format"] == "LEGACY_CONFIGURATION"
        assert connection.scalar(sa.select(sa.func.count()).select_from(metadata.tables["agent_manifests"])) == 0
        assert connection.scalar(sa.select(sa.func.count()).select_from(metadata.tables["certification_records"])) == 0
        command.check(config)
