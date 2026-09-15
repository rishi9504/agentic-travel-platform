import json
from pathlib import Path


def test_frontend_evaluation_contract_paths_match_openapi(client):
    contract = json.loads((Path(__file__).parents[3] / "apps/studio_web/src/api/openapi-contract.json").read_text())
    paths = client.get("/openapi.json").json()["paths"]
    for path, methods in contract["paths"].items():
        assert path in paths, f"Frontend contract path missing from OpenAPI: {path}"
        for method in methods: assert method in paths[path], f"Frontend contract method missing: {method.upper()} {path}"
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    for schema, required in contract["schemas"].items():
        assert schema in schemas
        available = set(schemas[schema].get("properties", {}))
        assert set(required) <= available, f"Frontend fields missing from OpenAPI {schema}: {set(required) - available}"
