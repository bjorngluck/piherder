"""Jobs for new destructive paths.

Existing v1 calls stay synchronous. A proposal waits for a person.
Statuses are pending, running, succeeded, failed, and cancelled.
"""
from __future__ import annotations

import json
from datetime import datetime

from sqlmodel import Session, select

from ..models import Job, Server
from . import docker_management as docker_svc
from .jobs_exclusive import EXCLUSIVE_CELERY_TYPES
from .server_audit import record_server_audit

JOB_TYPE = "destructive_proposal"
ACTION_VOLUME_PRUNE = "volume_prune"
ACTIONS = frozenset({ACTION_VOLUME_PRUNE})
_BUSY_KINDS = tuple(sorted(set(EXCLUSIVE_CELERY_TYPES) | {"backup"}))


class DestructiveJobError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def public_job(job: Job) -> dict:
    details = _details(job)
    return {
        "job_id": job.id,
        "status": job.status,
        "action": details.get("action"),
        "server_id": job.server_id,
    }


def create_proposal(
    session: Session,
    server: Server,
    *,
    action: str,
    idempotency_key: str | None,
    token_id: int | None,
    token_name: str | None,
) -> tuple[Job, bool]:
    kind = (action or "").strip()
    if kind not in ACTIONS:
        raise DestructiveJobError(400, "action must be volume_prune")
    key = _clean_key(idempotency_key)
    if key:
        existing = _find_by_key(session, int(server.id), kind, key)
        if existing is not None:
            return existing, False
    payload = {
        "action": kind,
        "summary": "Waiting for a person to approve unused volume prune",
        "idempotency_key": key or None,
        "api_token_id": token_id,
        "api_token_name": token_name,
    }
    job = Job(
        server_id=int(server.id),
        job_type=JOB_TYPE,
        status="pending",
        created_at=datetime.utcnow(),
        details=json.dumps(payload),
    )
    session.add(job)
    session.commit()
    session.refresh(job)
    return job, True


def approve(session: Session, job: Job, *, user_id: int | None) -> Job:
    if job.job_type != JOB_TYPE:
        raise DestructiveJobError(404, "Job not found")
    if job.status != "pending":
        raise DestructiveJobError(409, f"Job is already {job.status}")
    if job.server_id is None:
        raise DestructiveJobError(400, "Job has no server")
    server = session.get(Server, int(job.server_id))
    if server is None:
        raise DestructiveJobError(404, "Server not found")
    if _host_busy(session, int(server.id), ignore_job_id=job.id):
        raise DestructiveJobError(409, "An exclusive job is already active on this host")
    job.status = "running"
    job.started_at = datetime.utcnow()
    session.add(job)
    session.commit()
    try:
        result = docker_svc.prune_unused(server, prune_type="volumes")
    except Exception as exc:
        result = {"success": False, "output": str(exc)[:500]}
    ok = bool(result.get("success"))
    output = str(result.get("output") or "")[:1500]
    audit_details = docker_svc.volume_prune_audit_details("approval", output)
    record_server_audit(
        session,
        server_id=server.id,
        user_id=user_id,
        action="docker_volume_prune",
        status="success" if ok else "failed",
        message=output or ("Unused volumes pruned" if ok else "Volume prune failed"),
        details=audit_details,
    )
    payload = _details(job)
    payload["summary"] = "Unused volumes pruned" if ok else "Volume prune failed"
    job.status = "succeeded" if ok else "failed"
    job.finished_at = datetime.utcnow()
    job.details = json.dumps(payload)
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


def _clean_key(raw: str | None) -> str:
    key = (raw or "").strip()
    if any(ch in key for ch in ("\n", "\r", "\x00")):
        raise DestructiveJobError(400, "idempotency_key is not valid")
    return key[:80]


def _details(job: Job) -> dict:
    try:
        parsed = json.loads(job.details or "{}")
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _find_by_key(session: Session, server_id: int, action: str, key: str) -> Job | None:
    rows = session.exec(
        select(Job)
        .where(Job.server_id == server_id)
        .where(Job.job_type == JOB_TYPE)
        .order_by(Job.created_at.desc())
        .limit(100)
    ).all()
    for row in rows:
        payload = _details(row)
        if payload.get("action") == action and payload.get("idempotency_key") == key:
            return row
    return None


def _host_busy(session: Session, server_id: int, *, ignore_job_id: int | None) -> bool:
    row = session.exec(
        select(Job)
        .where(Job.server_id == server_id)
        .where(Job.status.in_(("pending", "running")))
        .where(Job.job_type.in_(_BUSY_KINDS))
    ).first()
    if row is None:
        return False
    return ignore_job_id is None or row.id != ignore_job_id
