"""New destructive paths are jobs. Volume confirm stays synchronous."""
from __future__ import annotations

import json
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import AuditLog, Job, Server
from app.routers.api_v1 import DestructiveJobBody, VolumePruneBody, create_destructive_job, prune_volumes
from app.services import api_tokens as tok
from app.services import destructive_jobs
from app.services.jobs.service import job_public_dict
from app.services.mcp_hosted import tools_for_scopes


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
        token_id=7,
        token_name="agent",
        client_ip="192.0.2.10",
        scopes=held,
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


def test_approval_skip_is_not_a_default():
    assert "approval_skip" not in tok.normalize_scopes(None)
    assert "approval_skip" not in tok.normalize_scopes(["destructive", "edit"])
    assert tok.normalize_scopes(["approval_skip"]) == ["approval_skip"]


def test_confirm_without_skip_does_not_delete(monkeypatch):
    monkeypatch.setattr(
        "app.services.docker_management.prune_unused",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("prune ran")),
    )
    engine = _engine()
    with Session(engine) as session:
        server = _server(session)
        try:
            prune_volumes(
                server.id,
                VolumePruneBody(confirm=True),
                session,
                _auth(["read", "edit", "destructive"]),
            )
            raise AssertionError("delete without approval_skip")
        except HTTPException as exc:
            assert exc.status_code == 403
            assert "approval_skip" in exc.detail
            assert "data-a" not in exc.detail
        assert list(session.exec(select(Job)).all()) == []


def test_proposal_is_a_job_and_does_not_delete(monkeypatch):
    monkeypatch.setattr(
        "app.services.docker_management.prune_unused",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("prune ran")),
    )
    engine = _engine()
    with Session(engine) as session:
        server = _server(session)
        auth = _auth(["read", "edit"])
        first = create_destructive_job(
            server.id,
            DestructiveJobBody(action="volume_prune", idempotency_key="key-1"),
            session,
            auth,
        )
        second = create_destructive_job(
            server.id,
            DestructiveJobBody(action="volume_prune", idempotency_key="key-1"),
            session,
            auth,
        )
        rows = list(session.exec(select(Job)).all())
    assert first.status_code == 202
    body = json.loads(first.body)
    assert body["status"] == "pending"
    assert body["job_id"]
    again = second if isinstance(second, dict) else json.loads(second.body)
    assert again["job_id"] == body["job_id"]
    assert len(rows) == 1
    public = job_public_dict(rows[0])
    assert public["approvable"] is True
    assert public["done"] is False


def test_approve_runs_the_prune_and_records_succeeded(monkeypatch):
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
        job, created = destructive_jobs.create_proposal(
            session,
            server,
            action="volume_prune",
            idempotency_key=None,
            token_id=7,
            token_name="agent",
        )
        assert created is True
        done = destructive_jobs.approve(session, job, user_id=3)
        audit = session.exec(select(AuditLog)).one()
        details = json.loads(audit.details)
        public = job_public_dict(done)
    assert done.status == "succeeded"
    assert public["done"] is True
    assert public["approvable"] is False
    assert details["source"] == "approval"
    assert details["volumes"] == ["data-a"]
    names = [tool["name"] for tool in tools_for_scopes({"read", "edit"})]
    assert "propose_volume_prune" in names


def test_approve_leaves_a_busy_host_pending(monkeypatch):
    monkeypatch.setattr(
        "app.services.docker_management.prune_unused",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("prune ran")),
    )
    engine = _engine()
    with Session(engine) as session:
        server = _server(session)
        session.add(Job(server_id=server.id, job_type="backup", status="running", details="{}"))
        session.commit()
        job, _created = destructive_jobs.create_proposal(
            session,
            server,
            action="volume_prune",
            idempotency_key=None,
            token_id=None,
            token_name=None,
        )
        try:
            destructive_jobs.approve(session, job, user_id=None)
            raise AssertionError("busy host was pruned")
        except destructive_jobs.DestructiveJobError as exc:
            assert exc.status_code == 409
        session.refresh(job)
        assert job.status == "pending"
