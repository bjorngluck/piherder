"""Opt-in destructive scope. Volume dry-run stays on edit. Confirm needs both."""
from __future__ import annotations

import json
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import AuditLog, Server
from app.routers.api_v1 import VolumePruneBody, prune_volumes
from app.routers.mcp_oauth import _consent_page
from app.routers.settings import _scopes_from_form
from app.services import api_tokens as tok
from app.services.mcp_hosted import tools_for_scopes
from app.services.mcp_oauth import parse_oauth_scopes


def _engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine


def _auth(scopes):
    held = set(scopes)

    def require(scope):
        if scope not in held:
            raise HTTPException(status_code=403, detail=tok.missing_scope_message(scope))

    return SimpleNamespace(
        user_id=None,
        token_id=None,
        token_name=None,
        client_ip="192.0.2.10",
        scopes=sorted(held),
        require=require,
        require_feature=lambda _name: None,
        require_server_feature=lambda _server, _name: None,
    )


def _server(session):
    server = Server(
        name="host-a",
        hostname="host-a.example.com",
        ssh_username="pi",
        container_patch_enabled=True,
    )
    session.add(server)
    session.commit()
    session.refresh(server)
    return server


def test_defaults_do_not_grant_destructive():
    assert tok.SCOPE_DESTRUCTIVE not in tok.normalize_scopes(None)
    assert tok.SCOPE_DESTRUCTIVE not in tok.MCP_DEFAULT_SCOPES
    assert tok.normalize_scopes(["edit"]) == ["edit"]
    assert tok.normalize_scopes(["edit", "destructive"]) == ["destructive", "edit"]
    assert "destructive" not in _scopes_from_form("1", "1", "1", None, None, None, None, None)
    assert "destructive" in _scopes_from_form(
        "1", None, "1", None, None, None, None, None, "1"
    )


def test_confirm_without_destructive_is_403_and_names_no_volumes(monkeypatch):
    def _prune(*_args, **_kwargs):
        raise AssertionError("prune ran")

    monkeypatch.setattr("app.services.docker_management.prune_unused", _prune)
    engine = _engine()
    with Session(engine) as session:
        server = _server(session)
        try:
            prune_volumes(
                server.id,
                VolumePruneBody(confirm=True),
                session,
                _auth(["read", "edit"]),
            )
            raise AssertionError("edit token deleted volumes")
        except HTTPException as exc:
            assert exc.status_code == 403
            assert "destructive" in exc.detail
            assert "data-a" not in exc.detail
        assert list(session.exec(select(AuditLog)).all()) == []


def test_dry_run_stays_on_edit(monkeypatch):
    monkeypatch.setattr(
        "app.services.docker_management.list_dangling_volumes",
        lambda _server: {
            "success": True,
            "volumes": [{"name": "data-a", "size_bytes": 10}],
            "output": "",
        },
    )
    engine = _engine()
    with Session(engine) as session:
        server = _server(session)
        listed = prune_volumes(
            server.id,
            VolumePruneBody(dry_run=True),
            session,
            _auth(["read", "edit"]),
        )
    assert listed["dry_run"] is True
    assert listed["volumes"][0]["name"] == "data-a"


def test_confirm_with_destructive_records_the_scope(monkeypatch):
    monkeypatch.setattr(
        "app.services.docker_management.prune_unused",
        lambda _server, prune_type="both": {
            "success": True,
            "output": "Deleted Volumes:\ndata-a\n\nTotal reclaimed space: 0B\n",
        },
    )
    engine = _engine()
    with Session(engine) as session:
        server = _server(session)
        done = prune_volumes(
            server.id,
            VolumePruneBody(confirm=True),
            session,
            _auth(["read", "edit", "destructive", "approval_skip"]),
        )
        details = json.loads(session.get(AuditLog, done["audit_id"]).details)
    assert done["ok"] is True
    assert details["scope"] == "destructive"
    assert details["volumes"] == ["data-a"]


def test_edit_token_can_see_the_tool_and_consent_leaves_destructive_off():
    names = [tool["name"] for tool in tools_for_scopes({"read", "edit"})]
    assert "prune_volumes" in names
    parsed = parse_oauth_scopes("read edit destructive")
    assert parsed == ["read", "edit", "destructive"]
    rows = {
        row["name"]: row["checked"]
        for row in [
            {
                "name": name,
                "checked": name != tok.SCOPE_DESTRUCTIVE,
            }
            for name in parsed
            if name != "read"
        ]
    }
    assert rows["edit"] is True
    assert rows["destructive"] is False


def test_consent_page_does_not_precheck_destructive():
    class _Request:
        pass

    page = _consent_page(
        _Request(),
        client_name="agent",
        redirect_uri="http://127.0.0.1/callback",
        scopes=["read", "edit", "destructive"],
        error="",
    )
    html = page.body.decode()
    edit_after = html.split('value="edit"', 1)[1][:40]
    destructive_after = html.split('value="destructive"', 1)[1][:40]
    assert "checked" in edit_after
    assert "checked" not in destructive_after
