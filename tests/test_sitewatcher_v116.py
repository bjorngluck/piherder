"""SiteWatcher public status summary (v1.16 Discover, issue 102)."""
from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.database import get_session
from app.main import app
from app.models import Integration, User
from app.security.auth import create_user_access_token, get_password_hash
from app.services.integrations import sitewatcher as sw
from app.services.integrations.registry import TYPE_SITEWATCHER


PAYLOAD = {
    "days": 1,
    "timezone": "UTC",
    "totals": {
        "successful": 9,
        "failed": 1,
        "unknown": 0,
        "sample_count": 10,
        "success_percent": 90,
        "failure_percent": 10,
    },
    "domains": [
        {
            "domain": "example.com",
            "current_state": "available",
            "checks": [{"name": "http_basic", "status": "OK", "message": "secret-check"}],
            "buckets": [{"index": 0, "latency_ms": 12}],
            "response_times": [12, 14],
            "totals": {"success_percent": 100, "latency_ms": 12},
        },
        {
            "domain": "app.example.com",
            "current_state": "unavailable",
            "checks": [{"name": "http_basic", "status": "CRIT"}],
            "totals": {"success_percent": 40},
        },
        {
            "domain": "paused.example.com",
            "current_state": "paused",
            "totals": {},
        },
        {
            "domain": "stale.example.com",
            "current_state": "no_recent_data",
            "totals": {"success_percent": None},
        },
    ],
}


def test_page_url_strips_data_suffix_query_and_userinfo():
    assert sw.normalize_page_url("https://status.example.com/demo/") == (
        "https://status.example.com/demo"
    )
    assert sw.normalize_page_url("https://status.example.com/demo/data?days=7") == (
        "https://status.example.com/demo"
    )
    assert sw.data_url("https://status.example.com/demo/data") == (
        "https://status.example.com/demo/data?days=1"
    )
    with pytest.raises(sw.SiteWatcherError):
        sw.normalize_page_url("https://user:secret@status.example.com/demo")
    with pytest.raises(sw.SiteWatcherError):
        sw.normalize_page_url("ftp://status.example.com/demo")


def test_summary_keeps_state_and_drops_checks():
    summary = sw.summarize(PAYLOAD)
    assert summary["availability_percent"] == 90.0
    assert summary["site_count"] == 4
    assert summary["available"] == 1
    assert summary["unavailable"] == 1
    assert summary["paused"] == 1
    assert summary["no_recent_data"] == 1
    assert summary["sites"][0]["name"] == "app.example.com"
    assert summary["sites"][0]["state"] == "unavailable"
    blob = json.dumps(summary)
    assert "checks" not in blob
    assert "buckets" not in blob
    assert "secret-check" not in blob
    assert "response_times" not in blob


def test_fetch_is_a_get_of_the_public_json():
    response = MagicMock()
    response.status_code = 200
    response.content = json.dumps(PAYLOAD).encode()
    client = MagicMock()
    client.get.return_value = response
    status = sw.fetch("https://status.example.com/demo/", tls_verify=True, client=client)
    client.get.assert_called_once_with("https://status.example.com/demo/data?days=1")
    assert status.ok is True
    assert status.summary["site_count"] == 4
    assert status.page_url == "https://status.example.com/demo"


def test_fetch_rejects_html_and_errors():
    response = MagicMock()
    response.status_code = 200
    response.content = b"<html>not json</html>"
    client = MagicMock()
    client.get.return_value = response
    status = sw.fetch("https://status.example.com/demo", client=client)
    assert status.ok is False
    assert "JSON" in (status.error or "")

    response.status_code = 404
    response.content = b"{}"
    status = sw.fetch("https://status.example.com/demo", client=client)
    assert status.ok is False
    assert status.error == "HTTP 404"


def _client(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'sw.db'}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    def _session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = _session
    return engine, TestClient(app, raise_server_exceptions=True)


def _admin(engine) -> User:
    with Session(engine) as session:
        user = User(
            email="user@example.com",
            hashed_password=get_password_hash("SmokeTest1ok"),
            role="admin",
            is_active=True,
            must_change_password=False,
            totp_enabled=False,
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        return user


def test_catalog_saves_and_shows_the_summary(tmp_path, monkeypatch):
    engine, client = _client(tmp_path)
    user = _admin(engine)
    client.cookies.set("access_token", create_user_access_token(user))
    monkeypatch.setattr(
        "app.routers.integrations_sitewatcher.sw.fetch",
        lambda *args, **kwargs: sw.SiteWatcherStatus(
            ok=True,
            page_url="https://status.example.com/demo",
            summary=sw.summarize(PAYLOAD),
        ),
    )
    try:
        form = client.get("/integrations/new/sitewatcher")
        assert form.status_code == 200
        assert "does not sign in" in form.text

        created = client.post(
            "/integrations/new/sitewatcher",
            data={
                "name": "Public status",
                "base_url": "https://status.example.com/demo/data?days=7",
                "poll_interval_sec": "120",
                "tls_verify": "on",
                "enabled": "on",
            },
            follow_redirects=False,
        )
        assert created.status_code == 303
        with Session(engine) as session:
            row = session.exec(select(Integration)).one()
            assert row.type == TYPE_SITEWATCHER
            assert row.base_url == "https://status.example.com/demo"
            assert row.credentials_encrypted is None
            stored = json.loads(row.last_status_json or "{}")
            assert stored["availability_percent"] == 90.0
            assert "secret-check" not in (row.last_status_json or "")
            integration_id = row.id

        detail = client.get(f"/integrations/{integration_id}")
        assert detail.status_code == 200
        assert "app.example.com" in detail.text
        assert "unavailable" in detail.text
        assert "90.0%" in detail.text
        assert "does not create" in detail.text

        listing = client.get("/integrations")
        assert listing.status_code == 200
        assert "90.0% up" in listing.text
        assert "1/4 available" in listing.text
    finally:
        app.dependency_overrides.pop(get_session, None)
