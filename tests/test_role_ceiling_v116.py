"""A token cannot exceed the person who owns it (v1.16 Discover)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.database import get_session
from app.main import app
from app.models import User
from app.security.auth import ROLE_ADMIN, get_password_hash, role_at_least, user_role
from app.services import api_tokens as tok
from app.services.user_admin import detach_and_delete_user


def test_owner_is_the_admin_role():
    user = User(email="owner@example.com", hashed_password="x", role="owner")
    assert user_role(user) == ROLE_ADMIN
    assert role_at_least(user, ROLE_ADMIN)
    assert tok.SCOPE_APPROVAL_SKIP in tok.role_scope_ceiling("owner")
    assert tok.SCOPE_ADMIN not in tok.role_scope_ceiling("operator")
    assert tok.SCOPE_DESTRUCTIVE in tok.role_scope_ceiling("operator")
    assert tok.role_scope_ceiling("viewer") == frozenset(
        {tok.SCOPE_READ, tok.FEATURE_BACKUP, tok.FEATURE_OS, tok.FEATURE_DOCKER}
    )


def test_create_refuses_scopes_above_the_owner():
    operator = User(email="op@example.com", hashed_password="x", role="operator", is_active=True)
    viewer = User(email="view@example.com", hashed_password="x", role="viewer", is_active=True)
    with pytest.raises(tok.ScopeExceedsRole, match="approval_skip"):
        tok.scopes_for_owner(operator, ["read", "approval_skip"])
    with pytest.raises(tok.ScopeExceedsRole, match="jobs"):
        tok.scopes_for_owner(viewer, ["read", "jobs"])
    assert tok.scopes_for_owner(operator, ["read", "destructive", "feature:docker"]) == [
        "destructive",
        "feature:docker",
        "read",
    ]


def _client(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.demo.demo_mode", lambda: False)
    engine = create_engine(
        f"sqlite:///{tmp_path / 'roles.db'}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    def _session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = _session
    return engine, TestClient(app, raise_server_exceptions=True)


def test_demotion_shrinks_the_token_and_delete_revokes_it(tmp_path, monkeypatch):
    engine, client = _client(tmp_path, monkeypatch)
    try:
        with Session(engine) as session:
            owner = User(
                email="owner@example.com",
                hashed_password=get_password_hash("SmokeTest1ok"),
                role="admin",
                is_active=True,
                must_change_password=False,
                totp_enabled=False,
            )
            session.add(owner)
            session.commit()
            session.refresh(owner)
            row, plain = tok.create_api_token(
                session,
                name="agent",
                created_by=owner,
                scopes=["read", "jobs", "admin", "approval_skip", "destructive"],
            )
            token_id = row.id
            owner_id = owner.id

        headers = {"Authorization": f"Bearer {plain}"}
        wide = client.get("/api/v1/health", headers=headers)
        assert wide.status_code == 200
        assert "admin" in wide.json()["scopes"]
        assert "approval_skip" in wide.json()["scopes"]

        with Session(engine) as session:
            person = session.get(User, owner_id)
            person.role = "operator"
            session.add(person)
            session.commit()

        narrowed = client.get("/api/v1/health", headers=headers)
        assert narrowed.status_code == 200
        scopes = set(narrowed.json()["scopes"])
        assert "read" in scopes
        assert "destructive" in scopes
        assert "admin" not in scopes
        assert "approval_skip" not in scopes
        blocked = client.post(
            "/api/v1/maintenance/stale-data-cleanup",
            headers=headers,
            json={"dry_run": True},
        )
        assert blocked.status_code == 403

        with Session(engine) as session:
            person = session.get(User, owner_id)
            person.is_active = False
            session.add(person)
            session.commit()
        assert client.get("/api/v1/health", headers=headers).status_code == 401

        with Session(engine) as session:
            person = session.get(User, owner_id)
            person.is_active = True
            session.add(person)
            session.commit()
            row = tok.get_api_token(session, token_id)
            with pytest.raises(tok.ScopeExceedsRole, match="approval_skip"):
                tok.update_api_token(
                    session,
                    row,
                    scopes=["read", "approval_skip"],
                )
            detach_and_delete_user(session, person)
            session.commit()
            gone = tok.get_api_token(session, token_id)
            assert gone.revoked_at is not None
            assert gone.created_by_user_id is None
        assert client.get("/api/v1/health", headers=headers).status_code == 401
    finally:
        app.dependency_overrides.pop(get_session, None)


def test_unbound_token_keeps_saved_scopes(tmp_path, monkeypatch):
    engine, client = _client(tmp_path, monkeypatch)
    try:
        with Session(engine) as session:
            owner = User(
                email="legacy@example.com",
                hashed_password=get_password_hash("SmokeTest1ok"),
                role="admin",
                is_active=True,
                must_change_password=False,
                totp_enabled=False,
            )
            session.add(owner)
            session.commit()
            session.refresh(owner)
            row, plain = tok.create_api_token(
                session,
                name="legacy",
                created_by=owner,
                scopes=["read", "admin"],
            )
            row.created_by_user_id = None
            session.add(row)
            session.commit()
        health = client.get("/api/v1/health", headers={"Authorization": f"Bearer {plain}"})
        assert health.status_code == 200
        assert "admin" in health.json()["scopes"]
    finally:
        app.dependency_overrides.pop(get_session, None)
