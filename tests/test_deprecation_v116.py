"""v1.16 deprecation marks. The calls still work. 2.0 is warned, not built."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import app
from app.routers.api_v1 import MoveCreateBody, VolumePruneBody
from app.services.api_deprecation import (
    CONFIRM_SENTENCE,
    DEPRECATION_HTTP_DATE,
    SYNC_SENTENCE,
    DeprecationHeaderMiddleware,
    header_values,
    notices_for,
    tool_notices,
)
from app.services.api_tokens import api_meta_dict
from app.services.mcp_hosted import tool_catalog


def test_notices_match_the_routes_2_0_changes():
    assert notices_for("POST", "/api/v1/servers/4/docker/build-cache") == ("sync-job",)
    assert notices_for("POST", "/api/v1/servers/{id}/docker/volumes") == (
        "sync-job",
        "confirm",
    )
    assert notices_for("POST", "/api/v1/servers/4/moves") == ("confirm",)
    assert notices_for("POST", "/api/v1/discovery/2/scans") == ("confirm",)
    assert notices_for("DELETE", "/api/v1/discovery/2/devices/9") == ("confirm",)
    assert notices_for("POST", "/api/v1/discovery/2/devices/purge-stale") == ("confirm",)
    assert notices_for("POST", "/api/v1/discovery/2/devices/9/scans") == ("confirm",)


def test_job_routes_and_reads_are_not_marked():
    for method, path in (
        ("GET", "/api/v1/health"),
        ("POST", "/api/v1/servers/4/jobs"),
        ("POST", "/api/v1/servers/4/docker/prune"),
        ("POST", "/api/v1/servers/4/destructive-jobs"),
        ("GET", "/api/v1/servers/4/backup/restore-preview"),
        ("DELETE", "/api/v1/discovery/2/devices/9/scans"),
    ):
        assert notices_for(method, path) == ()


def test_header_names_the_codes_and_the_date():
    headers = header_values(("confirm", "sync-job"))
    assert headers["Deprecation"] == DEPRECATION_HTTP_DATE
    detail = headers["X-PiHerder-Deprecation"]
    assert detail.startswith("sync-job, confirm. ")
    assert SYNC_SENTENCE in detail
    assert CONFIRM_SENTENCE in detail
    assert "Sunset" not in headers
    assert header_values(()) == {}


def test_catalog_lists_the_same_codes():
    meta = api_meta_dict()
    assert meta["deprecations"]["marked"] == DEPRECATION_HTTP_DATE
    assert meta["deprecations"]["sync-job"] == SYNC_SENTENCE
    assert meta["deprecations"]["confirm"] == CONFIRM_SENTENCE
    by_path = {(row["method"], row["path"]): row for row in meta["endpoints"]}
    assert by_path[("POST", "/api/v1/servers/{id}/docker/volumes")]["deprecation"] == [
        "sync-job",
        "confirm",
    ]
    assert by_path[("POST", "/api/v1/servers/{id}/docker/build-cache")]["deprecation"] == [
        "sync-job"
    ]
    assert by_path[("POST", "/api/v1/servers/{id}/moves")]["deprecation"] == ["confirm"]
    assert "deprecation" not in by_path[("POST", "/api/v1/servers/{id}/docker/prune")]
    assert "deprecation" not in by_path[("GET", "/api/v1/health")]


def test_openapi_marks_sync_routes_and_confirm_fields():
    spec = app.openapi()
    volumes = spec["paths"]["/api/v1/servers/{server_id}/docker/volumes"]["post"]
    cache = spec["paths"]["/api/v1/servers/{server_id}/docker/build-cache"]["post"]
    prune = spec["paths"]["/api/v1/servers/{server_id}/docker/prune"]["post"]
    moves = spec["paths"]["/api/v1/servers/{server_id}/moves"]["post"]
    assert volumes["deprecated"] is True
    assert cache["deprecated"] is True
    assert SYNC_SENTENCE in volumes["description"]
    assert CONFIRM_SENTENCE in volumes["description"]
    assert SYNC_SENTENCE in cache["description"]
    assert "deprecated" not in prune
    assert "deprecated" not in moves
    assert CONFIRM_SENTENCE in moves["description"]

    volume_schema = VolumePruneBody.model_json_schema()
    move_schema = MoveCreateBody.model_json_schema()
    assert volume_schema["properties"]["confirm"]["deprecated"] is True
    assert move_schema["properties"]["confirm"]["deprecated"] is True
    assert "deprecated" not in volume_schema["properties"]["dry_run"]

    purge = spec["paths"]["/api/v1/discovery/{integration_id}/devices/{device_id}"]["delete"]
    params = {row["name"]: row for row in purge["parameters"]}
    assert params["confirm"]["deprecated"] is True
    assert CONFIRM_SENTENCE in params["confirm"]["description"]


def test_mcp_marks_the_same_tools_and_fields():
    tools = {tool["name"]: tool for tool in tool_catalog()}
    volumes = tools["prune_volumes"]["inputSchema"]["properties"]["confirm"]
    assert volumes["deprecated"] is True
    assert CONFIRM_SENTENCE in volumes["description"]
    assert SYNC_SENTENCE in tools["prune_volumes"]["description"]
    assert SYNC_SENTENCE in tools["prune_build_cache"]["description"]
    assert tools["start_move"]["inputSchema"]["properties"]["confirm"]["deprecated"] is True
    assert tools["purge_discovery_device"]["inputSchema"]["properties"]["confirm"]["deprecated"] is True
    assert "deprecated" not in tools["prune_docker"]["inputSchema"]["properties"]["prune_type"]
    assert tool_notices("propose_volume_prune") == ()
    assert tool_notices("prune_volumes") == ("sync-job", "confirm")
    assert tool_notices("health") == ()


def test_middleware_sets_the_header_on_the_real_route():
    tiny = FastAPI()
    tiny.add_middleware(DeprecationHeaderMiddleware)

    @tiny.post("/api/v1/servers/{server_id}/docker/build-cache")
    def build_cache(server_id: int):
        return {"ok": True, "server_id": server_id}

    @tiny.get("/api/v1/health")
    def health():
        return {"ok": True}

    client = TestClient(tiny)
    marked = client.post("/api/v1/servers/4/docker/build-cache")
    assert marked.status_code == 200
    assert marked.headers["deprecation"] == DEPRECATION_HTTP_DATE
    assert marked.headers["x-piherder-deprecation"].startswith("sync-job. ")
    plain = client.get("/api/v1/health")
    assert "deprecation" not in plain.headers
    assert "x-piherder-deprecation" not in plain.headers


def test_live_app_warns_on_the_volume_route_before_auth():
    client = TestClient(app)
    response = client.post("/api/v1/servers/4/docker/volumes", json={"dry_run": True})
    assert response.status_code in (401, 403)
    assert response.headers["deprecation"] == DEPRECATION_HTTP_DATE
    detail = response.headers["x-piherder-deprecation"]
    assert "sync-job" in detail
    assert "confirm" in detail
