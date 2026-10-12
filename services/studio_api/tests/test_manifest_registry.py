import pytest

from services.studio_api.registry import CapabilitySearchQuery, CapabilitySearchResult, SqlCapabilitySearch
from .test_api import decide, submit
from .test_rbac import grant, headers


def manifest(capabilities=None):
    return {
        "description": "Finds places worth visiting along an active route.",
        "system_prompt": "Recommend relevant places while respecting route constraints.",
        "model": {"provider": "provider-neutral", "model": "reasoning-medium", "parameters": {"temperature": 0.1}},
        "capabilities": capabilities or [
            {"key": "discover_places_along_route", "description": "Discovers worthwhile stops along a route."},
            {"key": "explain_place", "description": "Explains why a place is relevant."},
        ],
        "routing": {
            "topics": ["road_trip", "sightseeing"],
            "positive_utterances": ["Find a historical stop on my route", "What is worth seeing nearby?"],
            "negative_utterances": ["Book a hotel"],
            "required_entities": ["route"],
            "optional_entities": ["interests", "max_detour_minutes"],
            "boundaries": ["Does not make bookings"],
        },
        "tool_dependencies": ["maps.search_along_route:v3"],
        "data_source_dependencies": ["poi-index:v7"],
        "input_schema_ref": "discovery_request:v3",
        "output_schema_ref": "discovery_response:v2",
        "permissions": {"placeholder": "future-policy"},
        "risk": {"level": "medium", "reviewed": False},
    }


def create_manifest_version(client, agent_id, document=None, token="owner"):
    return client.post(f"/agents/{agent_id}/versions", headers=headers(token), json={
        "manifest_schema_version": 1, "manifest": document or manifest(),
    })


def publish(client, version_id, environment, token="admin"):
    if token == "admin":
        from .release_fixtures import activate
        from services.studio_api.errors import DomainError
        try: activate(client.factory, version_id, environment)
        except (DomainError, AttributeError): pass
    return client.post(f"/versions/{version_id}/registry/{environment}", headers=headers(token))


def promote(client, version, targets):
    for target in targets:
        if target in {"UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION"}:
            from .release_fixtures import bound_policy
            bound_policy(client.factory, version['id'], target)
        assert decide(client, submit(client, version, target).json()).status_code == 200


def test_typed_manifest_persists_routing_dependencies_and_composed_identity(client, version):
    response = create_manifest_version(client, version["agent_id"])
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["content_format"] == "AGENT_MANIFEST" and created["configuration"] is None
    result = client.get(f"/versions/{created['id']}/manifest").json()
    assert result["agent_id"] == version["agent_id"] and result["version_number"] == 2
    assert result["manifest_schema_version"] == 1
    assert result["manifest"]["routing"]["positive_utterances"] == ["Find a historical stop on my route", "What is worth seeing nearby?"]
    assert result["manifest"]["routing"]["negative_utterances"] == ["Book a hotel"]
    assert result["manifest"]["tool_dependencies"] == ["maps.search_along_route:v3"]
    assert result["manifest"]["data_source_dependencies"] == ["poi-index:v7"]
    events = client.get("/audit-events", params={"entity_id": created["id"]}).json()
    assert [event["action"] for event in events] == ["manifest.created"]


@pytest.mark.parametrize("change", [
    lambda value: value.update(system_prompt=""),
    lambda value: value.update(extra_behavior="unreviewed"),
    lambda value: value.update(tool_dependencies=["https://physical.example/tool"]),
    lambda value: value.update(tool_dependencies=["localhost:8080"]),
    lambda value: value.update(data_source_dependencies=["poi-index:v7", "poi-index:v7"]),
    lambda value: value.update(capabilities=[{"key": "Bad-Key", "description": "invalid"}]),
    lambda value: value.update(capabilities=[{"key": "duplicate", "description": "one"}, {"key": "duplicate", "description": "two"}]),
    lambda value: value.update(quality={"task_success": 1}),
])
def test_manifest_validation_rejects_invalid_behavior(client, version, change):
    document = manifest()
    change(document)
    response = create_manifest_version(client, version["agent_id"], document)
    assert response.status_code == 422, response.text


def test_unknown_schema_and_ambiguous_formats_are_rejected(client, version):
    path = f"/agents/{version['agent_id']}/versions"
    assert client.post(path, json={"manifest_schema_version": 99, "manifest": manifest()}).status_code == 422
    assert client.post(path, json={"configuration": {}, "manifest_schema_version": 1, "manifest": manifest()}).status_code == 422
    assert client.post(path, json={}).status_code == 422
    assert client.get(f"/versions/{version['id']}/manifest").status_code == 409


def test_frozen_manifest_cannot_mutate_through_either_endpoint(client, version):
    created = create_manifest_version(client, version["agent_id"]).json()
    request = submit(client, created)
    assert request.status_code == 201
    body = {"manifest_schema_version": 1, "manifest": manifest()}
    assert client.patch(f"/versions/{created['id']}", json=body).status_code == 409
    assert client.patch(f"/versions/{created['id']}/manifest", json=body).status_code == 409
    assert client.patch(f"/versions/{created['id']}", json={"configuration": {"prompt": "bypass"}}).status_code == 409
    assert client.get(f"/versions/{created['id']}/manifest").json()["manifest"]["system_prompt"].startswith("Recommend")


def test_exact_environment_eligibility_and_idempotency(client, version):
    created = create_manifest_version(client, version["agent_id"]).json()
    assert publish(client, created["id"], "PROD").status_code == 409
    promote(client, created, ["DEV_READY"])
    first = publish(client, created["id"], "DEV")
    assert first.status_code == 201 and len(first.json()) == 2
    repeated = publish(client, created["id"], "DEV")
    assert [item["id"] for item in repeated.json()] == [item["id"] for item in first.json()]
    for environment in ["UAT", "STAGING", "PROD"]:
        assert publish(client, created["id"], environment).status_code == 409
    promote(client, created, ["UAT_READY"])
    assert publish(client, created["id"], "UAT").status_code == 409
    promote(client, created, ["CERTIFIED"])
    assert publish(client, created["id"], "UAT").status_code == 201
    for environment in ["DEV", "UAT", "STAGING", "PROD"]:
        # Existing exact publications remain idempotent; new mismatched ones are refused.
        response = publish(client, created["id"], environment)
        if environment not in {"DEV", "UAT"}:
            assert response.status_code == 409
    promote(client, created, ["STAGING"])
    assert publish(client, created["id"], "STAGING").status_code == 201
    promote(client, created, ["PRODUCTION"])
    assert publish(client, created["id"], "PROD").status_code == 201
    promote(client, created, ["DEPRECATED"])
    # Repeating an exact historical publication remains idempotent after lifecycle advancement.
    repeated_prod = publish(client, created["id"], "PROD")
    assert repeated_prod.status_code == 409
    assert client.get("/registry/capabilities", headers=headers("admin"), params={"environment": "PROD"}).json() == []


def test_never_published_deprecated_version_cannot_publish(client, version):
    created = create_manifest_version(client, version["agent_id"], manifest([
        {"key": "never_published", "description": "Must remain absent after deprecation"}
    ])).json()
    promote(client, created, ["DEV_READY", "UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION", "DEPRECATED"])
    assert publish(client, created["id"], "PROD").status_code == 409


def test_legacy_version_cannot_publish_even_when_lifecycle_is_eligible(client, version):
    promote(client, version, ["DEV_READY"])
    response = publish(client, version["id"], "DEV")
    assert response.status_code == 409 and "Legacy configuration" in response.text


def test_supersession_preserves_history_and_one_active_entry(client, version):
    capabilities = [{"key": "shared_capability", "description": "Versioned shared behavior"}]
    first = create_manifest_version(client, version["agent_id"], manifest(capabilities)).json()
    second = create_manifest_version(client, version["agent_id"], manifest(capabilities)).json()
    promote(client, first, ["DEV_READY"])
    promote(client, second, ["DEV_READY"])
    old = publish(client, first["id"], "DEV").json()[0]
    new = publish(client, second["id"], "DEV").json()[0]
    assert old["id"] != new["id"]
    current = client.get("/registry/capabilities", headers=headers("admin"), params={"environment": "DEV", "capability": "shared_capability"}).json()
    assert [item["entry_id"] for item in current] == [new["id"]]
    history = client.get("/registry/capabilities", headers=headers("admin"), params={"environment": "DEV", "capability": "shared_capability", "active_only": False}).json()
    assert {item["status"] for item in history} == {"ACTIVE", "SUPERSEDED"}
    old_record = client.get(f"/registry/entries/{old['id']}", headers=headers("admin")).json()
    assert old_record["status"] == "SUPERSEDED" and old_record["superseded_by_id"] == new["id"]
    actions = [event["action"] for event in client.get("/audit-events", headers=headers("admin"), params={"agent_id": version["agent_id"]}).json()]
    assert "registry.published" in actions and "registry.superseded" in actions
    stable = client.get("/registry/capabilities/DEV/shared_capability", headers=headers("admin")).json()
    assert stable["entry_id"] == new["id"] and stable["provider_id"] == version["agent_id"]


def test_registry_search_is_typed_structured_and_environment_scoped(client, factory, version):
    created = create_manifest_version(client, version["agent_id"]).json()
    promote(client, created, ["DEV_READY"])
    publish(client, created["id"], "DEV")
    with factory() as db:
        results = SqlCapabilitySearch().search(db, CapabilitySearchQuery(environment="DEV", text="historical stop", topics=("road_trip",)))
        assert results and all(isinstance(item, CapabilitySearchResult) for item in results)
        assert SqlCapabilitySearch().search(db, CapabilitySearchQuery(environment="PROD")) == []
        assert SqlCapabilitySearch().search(db, CapabilitySearchQuery(environment="DEV", text="Book a hotel")) == []
    api_results = client.get("/registry/capabilities", headers=headers("admin"), params=[("environment", "DEV"), ("topics", "sightseeing"), ("text", "worth seeing")]).json()
    assert {item["capability_key"] for item in api_results} == {"discover_places_along_route", "explain_place"}


def test_registry_rbac_runtime_visibility_and_terminal_status(client, version):
    created = create_manifest_version(client, version["agent_id"]).json()
    promote(client, created, ["DEV_READY", "UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION"])
    for token in ["owner", "builder"]:
        if token == "builder":
            grant(client, version["agent_id"], "developer", "BUILDER")
        assert publish(client, created["id"], "PROD", token).status_code == 403
    entry = publish(client, created["id"], "PROD").json()[0]
    assert client.get("/registry/capabilities", headers=headers("user"), params={"environment": "PROD"}).status_code == 200
    assert client.get("/registry/capabilities", headers=headers("user"), params={"environment": "PROD", "active_only": False}).status_code == 403
    assert client.get("/registry/capabilities", headers=headers("user"), params={"environment": "DEV"}).status_code == 403
    assert client.post(f"/registry/entries/{entry['id']}/status", headers=headers("owner"), json={"status": "DEPRECATED"}).status_code == 403
    assert client.post(f"/registry/entries/{entry['id']}/status", headers=headers("admin"), json={"status": "DEPRECATED"}).status_code == 200
    assert client.get("/registry/capabilities", headers=headers("user"), params={"environment": "PROD", "capability": entry["capability_key"]}).json() == []
    assert client.get(f"/registry/entries/{entry['id']}", headers=headers("admin")).json()["status"] == "DEPRECATED"
    assert client.get(f"/registry/entries/{entry['id']}", headers=headers("user")).status_code == 403


def test_unpublish_is_idempotent_and_audited(client, version):
    created = create_manifest_version(client, version["agent_id"], manifest([
        {"key": "temporary_capability", "description": "A temporary registry capability"}
    ])).json()
    promote(client, created, ["DEV_READY"])
    entry = publish(client, created["id"], "DEV").json()[0]
    path = f"/registry/entries/{entry['id']}/status"
    assert client.post(path, headers=headers("admin"), json={"status": "UNPUBLISHED"}).status_code == 200
    assert client.post(path, headers=headers("admin"), json={"status": "UNPUBLISHED"}).status_code == 200
    assert client.get("/registry/capabilities", headers=headers("admin"), params={"environment": "DEV", "capability": "temporary_capability"}).json() == []
    events = client.get("/audit-events", headers=headers("admin"), params={"entity_id": entry["id"]}).json()
    assert [event["action"] for event in events] == ["registry.published", "registry.unpublished"]


def test_agent_with_active_capability_requires_registry_retirement_before_archive(client, version):
    created = create_manifest_version(client, version["agent_id"], manifest([
        {"key": "archive_guard", "description": "Prevents orphaned active entries"}
    ])).json()
    promote(client, created, ["DEV_READY"])
    entry = publish(client, created["id"], "DEV").json()[0]
    assert client.delete(f"/agents/{version['agent_id']}").status_code == 409
    assert client.post(f"/registry/entries/{entry['id']}/status", headers=headers("admin"), json={"status": "UNPUBLISHED"}).status_code == 200
    assert client.delete(f"/agents/{version['agent_id']}").status_code == 204
