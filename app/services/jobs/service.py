# app/services/jobs.py
"""
Fleet job queue: create Job rows, run work, stream progress for UI polling.

Execution paths (do not merge without care):
- Exclusive host jobs (patch, checks, stack, templates, host_facts): Celery
  ``exclusive_job`` on the default queue. Under pytest they still run in-process.
- retention + herder_backup: Celery ``housekeeping_job`` on the default queue.
  They do not take a host exclusive slot. Under pytest they still use BackgroundTasks.
- Backups + service_migrate + undo: their own Celery tasks (web recycle does not fail them)
- nmap: celery-worker-nmap (-Q nmap)

Shared helpers: _initial_job_details, _merge_job_details, _flush_job_progress,
_create_queued_job_with_audit, _finish, job_public_dict.
"""
from fastapi import BackgroundTasks
from sqlalchemy import and_, not_
from sqlmodel import Session, select
from ...database import get_engine
from ...models import Job, AuditLog, Server
from datetime import datetime, timedelta, timezone
import json
import os
import re
import httpx
from ...config import settings
from .. import backup, container_patching, os_patching, herder_backup
from ..backup_audit import record_backup_audit_event, record_backup_audit_from_job
from ..app_settings import utc_isoformat
from ..audit_write import make_audit_log, resolve_client_ip
from ..request_ip import get_request_client_ip
import logging
from starlette.concurrency import run_in_threadpool

logger = logging.getLogger(__name__)

# Placeholder written when a non-backup job starts; replaced on _finish with a summary
_JOB_STARTED_RE = re.compile(r"^Job #\d+ started")


class BackupAlreadyRunning(Exception):
    def __init__(self, job: Job):
        self.job = job


class JobAlreadyActive(Exception):
    """Raised when an exclusive job type is already pending/running for the server.

    Container/OS patch, update checks, stack jobs, and template jobs must not
    stack on the same host. They run on the default Celery queue (Jr-1). That
    queue is not Move's dual-host backup mutex. nmap stays on its own queue.
    """

    def __init__(self, job: Job):
        self.job = job


# One active job of each type per server (UI, API, and scheduler share this rule)
_EXCLUSIVE_JOB_TYPES = frozenset(
    {
        "os_patch",
        "container_patch",
        "host_reboot",
        "os_update_check",
        "container_update_check",
        "container_start",
        "container_stop",
        "container_restart",
        "container_redeploy",
        "docker_stack_check",
        "docker_stack_deploy",
        "docker_stack_stop",
        "docker_stack_start",
        "docker_stack_restart",
        "docker_stack_down",
        "docker_stack_remove",
        "template_deploy",
        "template_redeploy",
        "template_drift_check",
        "service_migrate",
        "service_migrate_undo",
        "service_migrate_dest_recover",
        "host_facts",
        "docker_prune",
        "host_bootstrap",
    }
)

# Host-level stack mutations share a single exclusive lane (compose write/up)
_STACK_MUTATING_JOB_TYPES = frozenset(
    {
        "docker_stack_deploy",
        "docker_stack_stop",
        "docker_stack_start",
        "docker_stack_restart",
        "docker_stack_down",
        "docker_stack_remove",
        "container_start",
        "container_stop",
        "container_restart",
        "container_redeploy",
        "template_deploy",
        "template_redeploy",
        "service_migrate",
        "service_migrate_undo",
        "service_migrate_dest_recover",
    }
)

# Whole-project lifecycle: compose stop / start / restart / down (no pull/up)
_STACK_LIFECYCLE_ACTIONS = frozenset({"stop", "start", "restart", "down"})
_STACK_LIFECYCLE_JOB_TYPES = frozenset(
    {f"docker_stack_{a}" for a in _STACK_LIFECYCLE_ACTIONS}
)
_CONTAINER_SERVICE_JOB_TYPES = frozenset(
    {"container_start", "container_stop", "container_restart", "container_redeploy"}
)
_CONTAINER_SERVICE_ACTIONS = {
    "container_start": "start",
    "container_stop": "stop",
    "container_restart": "restart",
    "container_redeploy": "redeploy",
}


def container_service_target(source_filter: str | None, service: str | None) -> tuple[str, str]:
    """Compose directory and one service. Never the whole project."""
    path = (source_filter or "").strip()
    svc = (service or "").strip()
    if not path or not svc:
        raise ValueError(
            "container start and stop need a compose directory and a service name"
        )
    return path, svc


# Import Celery task for backup jobs (integrated path).
# This file lives in app.services.jobs — use three dots to reach app.tasks.
try:
    from ...tasks import backup_server
    from ...tasks import exclusive_job as exclusive_job_task
    from ...tasks import host_bootstrap_job as host_bootstrap_job_task
    from ...tasks import service_migrate as service_migrate_task
    from ...tasks import service_migrate_undo as service_migrate_undo_task
    from ...tasks import service_migrate_dest_recover as service_migrate_dest_recover_task
    from ...tasks import housekeeping_job as housekeeping_job_task
    HAS_CELERY = True
except Exception as e:
    HAS_CELERY = False
    backup_server = None
    exclusive_job_task = None
    host_bootstrap_job_task = None
    service_migrate_task = None
    service_migrate_undo_task = None
    service_migrate_dest_recover_task = None
    housekeeping_job_task = None
    logger.warning(
        "Celery backup task unavailable (backups will not enqueue): %s",
        type(e).__name__,
    )

from ..jobs_exclusive import EXCLUSIVE_CELERY_TYPES, handoff_exclusive


def _get_fresh_session() -> Session:
    return Session(get_engine())


def _load_server_for_job(server_id: int) -> tuple[Server | None, str]:
    """Load Server for background work outside a live Session.

    Accessing attributes after session close/commit otherwise raises
    DetachedInstanceError (expire_on_commit) — which was leaving OS patch
    jobs stuck at "running" with no live log progress.
    """
    with Session(get_engine(), expire_on_commit=False) as s:
        server = s.get(Server, server_id)
        if not server:
            return None, str(server_id)
        hostname = (server.hostname or server.name or str(server_id))
        # Touch fields used by SSH / patching / checks while still attached
        _ = (
            server.id,
            server.name,
            server.hostname,
            server.ssh_username,
            server.ssh_port,
            server.ssh_private_key_encrypted,
            server.ssh_password_encrypted,
            server.ssh_public_key,
            server.os_type,
            server.os_patch_enabled,
            server.container_patch_enabled,
            server.docker_base_dir,
            server.os_updates_count,
            server.os_updates_summary,
            server.reboot_pending,
        )
        try:
            # Backup sources may be JSON property
            if hasattr(server, "get_backup_sources"):
                server.get_backup_sources()
        except Exception:
            pass
        s.expunge(server)
        return server, hostname


def _revoke_celery_task(task_id: str | None) -> None:
    if not task_id or not HAS_CELERY:
        return
    try:
        from ...celery_app import celery
        celery.control.revoke(task_id, terminate=True, signal="SIGTERM")
        logger.info(f"[Jobs] Revoked celery task {task_id}")
    except Exception as e:
        logger.warning(
            "[Jobs] Failed to revoke celery task %s: %s",
            task_id,
            type(e).__name__,
        )


def _mark_job_terminal(
    job: Job,
    message: str,
    session: Session,
    *,
    status: str = "failed",
    record_audit: bool = True,
) -> None:
    """Mark job finished (failed / cancelled). Shared by stop, cancel, supersede, stale."""
    job.status = status
    job.finished_at = datetime.utcnow()
    details = {}
    if job.details:
        try:
            details = json.loads(job.details)
        except Exception:
            pass
    details["error"] = message
    details["current"] = status
    details["status"] = status
    details["summary"] = message[:200]
    details["done"] = True
    if status == "cancelled":
        details["cancelled"] = True
        details["cancel_requested"] = True
    details["audit_failed_recorded"] = True
    lines = list(details.get("log_lines") or [])
    lines.append(message[:240])
    details["log_lines"] = lines[-15:]
    job.details = json.dumps(details)
    session.add(job)
    if record_audit and job.job_type == "backup":
        phase = "cancelled" if status == "cancelled" else "failed"
        try:
            record_backup_audit_from_job(
                session,
                job,
                phase,
                message=message,
                output_snippet={"error": message, "status": status},
            )
        except ValueError:
            # Older phase map without cancelled → fall back to failed audit row
            record_backup_audit_from_job(
                session,
                job,
                "failed",
                message=message,
                output_snippet={"error": message, "status": status},
            )


def _mark_job_failed(
    job: Job, message: str, session: Session, *, record_audit: bool = True
) -> None:
    _mark_job_terminal(
        job, message, session, status="failed", record_audit=record_audit
    )


def _mark_job_cancelled(
    job: Job, message: str, session: Session, *, record_audit: bool = True
) -> None:
    _mark_job_terminal(
        job, message, session, status="cancelled", record_audit=record_audit
    )


def job_source_filter(job: Job | None) -> str | None:
    """Source path for a per-source job, or None for a full backup."""
    if not job or not job.details:
        return None
    try:
        data = json.loads(job.details)
        return data.get("source_filter") or None
    except Exception:
        return None


def get_active_backup_jobs(session: Session, server_id: int) -> list[Job]:
    return list(
        session.exec(
            select(Job)
            .where(
                Job.server_id == server_id,
                Job.job_type == "backup",
                Job.status.in_(["pending", "running"]),
            )
            .order_by(Job.created_at.asc())
        ).all()
    )


JOB_TYPE_LABELS = {
    "backup": "Backup",
    "os_patch": "OS patch",
    "container_patch": "Container patch",
    "host_reboot": "Host reboot",
    "os_update_check": "OS check",
    "container_update_check": "Image check",
    "container_start": "Container start",
    "container_stop": "Container stop",
    "container_restart": "Container restart",
    "container_redeploy": "Container update",
    "docker_stack_check": "Stack check",
    "docker_stack_deploy": "Stack deploy",
    "docker_stack_stop": "Stack stop",
    "docker_stack_start": "Stack start",
    "docker_stack_restart": "Stack restart",
    "docker_stack_down": "Stack undeploy",
    "docker_stack_remove": "Stack delete",
    "template_deploy": "Template deploy",
    "template_redeploy": "Template redeploy",
    "template_drift_check": "Template drift check",
    "retention": "Retention",
    "diagnostics": "Diagnostics",
    "herder_backup": "PiHerder backup",
    "docker_prune": "Docker prune",
    "backup_replicate": "Backup copy",
    "pihole_action": "Pi-hole action",
    "stale_data_cleanup": "Stale data cleanup",
    "nmap_discovery": "Nmap discovery",
    "nmap_inventory": "Nmap inventory",
    "nmap_detailed": "Nmap detailed",
    "nmap_host_deep": "Nmap deep scan",
    "nmap_vuln_db_update": "Nmap vuln DB update",
    "service_migrate": "Service migrate",
    "service_migrate_undo": "Undo move",
    "service_migrate_dest_recover": "Stop dest, start source",
    "host_facts": "Host facts",
    "host_bootstrap": "Host tool bootstrap",
    "destructive_proposal": "Volume prune approval",
}


def job_type_label(job_type: str | None) -> str:
    if not job_type:
        return "Job"
    return JOB_TYPE_LABELS.get(job_type, job_type.replace("_", " ").title())


def job_display_label(job_type: str | None, details: dict | None = None) -> str:
    """Row label. Folder copy, a direct host push, and a self-backup share one job type."""
    data = details or {}
    if job_type == "backup_replicate" and str(data.get("herder_archive") or "").strip():
        return "Self-backup copy"
    if job_type == "backup_replicate" and data.get("direct_host") is True:
        return "Direct copy"
    return job_type_label(job_type)


def list_jobs_for_server(
    session: Session,
    server_id: int,
    *,
    limit: int = 25,
    status: str | None = None,
    job_type: str | None = None,
    active_only: bool = False,
) -> list[Job]:
    """Recent jobs for a server (queue + history)."""
    q = select(Job).where(Job.server_id == server_id)
    if active_only:
        q = q.where(Job.status.in_(["pending", "running"]))
    elif status:
        q = q.where(Job.status == status)
    if job_type:
        q = q.where(Job.job_type == job_type)
    q = q.order_by(Job.created_at.desc()).limit(max(1, min(int(limit), 100)))
    return list(session.exec(q).all())


def _jobs_filter_query(
    *,
    server_id: int | None = None,
    status: str | None = None,
    job_type: str | None = None,
    active_only: bool = False,
    date_from=None,
    date_to=None,
    hide_routine: bool = False,
):
    q = select(Job)
    if server_id is not None:
        q = q.where(Job.server_id == server_id)
    if active_only:
        q = q.where(Job.status.in_(["pending", "running"]))
    elif status:
        q = q.where(Job.status == status)
    if job_type:
        q = q.where(Job.job_type == job_type)
    elif hide_routine:
        q = q.where(not_(and_(Job.job_type == "host_facts", Job.status == "success")))
    if date_from is not None:
        q = q.where(Job.created_at >= date_from)
    if date_to is not None:
        q = q.where(Job.created_at <= date_to)
    return q


def list_jobs(
    session: Session,
    *,
    server_id: int | None = None,
    status: str | None = None,
    job_type: str | None = None,
    active_only: bool = False,
    date_from=None,
    date_to=None,
    hide_routine: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[Job]:
    """Fleet-wide job queue + history (optional filters + pagination)."""
    q = _jobs_filter_query(
        server_id=server_id,
        status=status,
        job_type=job_type,
        active_only=active_only,
        date_from=date_from,
        date_to=date_to,
        hide_routine=hide_routine,
    )
    lim = max(1, min(int(limit), 100))
    off = max(0, int(offset or 0))
    q = q.order_by(Job.created_at.desc()).offset(off).limit(lim)
    return list(session.exec(q).all())


def count_jobs(
    session: Session,
    *,
    server_id: int | None = None,
    status: str | None = None,
    job_type: str | None = None,
    active_only: bool = False,
    date_from=None,
    date_to=None,
    hide_routine: bool = False,
) -> int:
    from sqlalchemy import func

    q = select(func.count()).select_from(Job)
    if server_id is not None:
        q = q.where(Job.server_id == server_id)
    if active_only:
        q = q.where(Job.status.in_(["pending", "running"]))
    elif status:
        q = q.where(Job.status == status)
    if job_type:
        q = q.where(Job.job_type == job_type)
    elif hide_routine:
        q = q.where(not_(and_(Job.job_type == "host_facts", Job.status == "success")))
    if date_from is not None:
        q = q.where(Job.created_at >= date_from)
    if date_to is not None:
        q = q.where(Job.created_at <= date_to)
    try:
        return int(session.exec(q).one())
    except Exception:
        row = session.exec(q).first()
        return int(row or 0)


def job_public_dict(job: Job, *, detail: bool = False) -> dict:
    """JSON-safe job summary for list/poll UI. detail=True includes larger log tail."""
    details: dict = {}
    if job.details:
        try:
            parsed = json.loads(job.details)
            if isinstance(parsed, dict):
                details = parsed
        except Exception:
            details = {}
    summary = details.get("summary") or ""
    log_lines = details.get("log_lines") or []
    tail_n = 60 if detail else 8
    out = {
        "id": job.id,
        "server_id": job.server_id,
        "job_type": job.job_type,
        "job_type_label": job_display_label(job.job_type, details),
        "status": job.status,
        "created_at": utc_isoformat(job.created_at),
        "started_at": utc_isoformat(job.started_at),
        "finished_at": utc_isoformat(job.finished_at),
        "current": details.get("current"),
        "summary": summary,
        "scheduled": bool(details.get("scheduled")),
        "log_tail": list(log_lines)[-tail_n:] if log_lines else [],
        "done": job.status in ("success", "succeeded", "failed", "cancelled"),
        "cancellable": job.status in ("pending", "running"),
        "approvable": job.job_type == "destructive_proposal" and job.status == "pending",
        "os_steps": details.get("os_steps"),
        "error": details.get("error"),
        "redirect_url": details.get("redirect_url"),
        "deployment_id": details.get("deployment_id"),
        "failed_step": details.get("failed_step"),
        "recover_source": details.get("recover_source"),
        "undo_move": details.get("undo_move"),
        "undo_completed": bool(details.get("undo_completed")),
        "dest_up_recover": details.get("dest_up_recover"),
        "dest_up_recovered": bool(details.get("dest_up_recovered")),
    }
    from ..job_worker import job_worker_label

    worker_name = (getattr(job, "worker_hostname", None) or "").strip() or None
    out["worker_hostname"] = worker_name
    out["worker_label"] = job_worker_label(job)
    from ..jobs_exclusive import host_wait_display

    wait_label, wait_signal = host_wait_display(job, details)
    if wait_label:
        out["current"] = wait_label
        out["host_signal"] = wait_signal
    if detail:
        # Full log for JobHold / jobs modal (alias log_lines for poll UIs)
        out["log_lines"] = list(log_lines) if log_lines else []
        out["result_snippet"] = (details.get("result_snippet") or "")[:4000]
        # Pretty raw details minus huge keys already shown
        safe = {
            k: v
            for k, v in details.items()
            if k not in ("log_lines",) and not (isinstance(v, str) and len(v) > 8000)
        }
        try:
            out["details_json"] = json.dumps(safe, indent=2, default=str)[:12000]
        except Exception:
            out["details_json"] = str(safe)[:4000]
    return out


def get_active_backup_job(session: Session, server_id: int) -> Job | None:
    jobs = get_active_backup_jobs(session, server_id)
    running = next((j for j in jobs if j.status == "running"), None)
    return running or (jobs[-1] if jobs else None)


def get_running_backup_job(session: Session, server_id: int) -> Job | None:
    return session.exec(
        select(Job)
        .where(
            Job.server_id == server_id,
            Job.job_type == "backup",
            Job.status == "running",
        )
        .order_by(Job.started_at.desc())
    ).first()


def get_active_job_for_source(
    session: Session, server_id: int, source_filter: str | None
) -> Job | None:
    want = source_filter or None
    for job in get_active_backup_jobs(session, server_id):
        if job_source_filter(job) == want:
            return job
    return None


def resolve_backup_job(
    session: Session,
    server_id: int,
    *,
    job_id: int | None = None,
    source_filter: str | None = None,
) -> Job | None:
    if job_id:
        job = session.get(Job, job_id)
        if job and job.server_id == server_id and job.job_type == "backup":
            return job
        return None
    if source_filter is not None:
        return get_active_job_for_source(session, server_id, source_filter or None)
    return get_running_backup_job(session, server_id) or get_active_backup_job(session, server_id)


def stop_backup_job(session: Session, server: Server, job: Job) -> Job:
    """Cancel a queued job or stop a running rsync for the given job."""
    if job.status == "running":
        backup.stop_backup(server.hostname)
    _revoke_celery_task(job.celery_task_id)
    _mark_job_cancelled(job, "Stopped by user", session)
    session.commit()
    return job


def stop_active_backup(session: Session, server: Server, job: Job | None = None) -> Job | None:
    """Stop the running backup, or a specific job when provided."""
    target = job or get_running_backup_job(session, server.id) or get_active_backup_job(session, server.id)
    if not target:
        backup.stop_backup(server.hostname)
        return None
    return stop_backup_job(session, server, target)


class JobNotCancellable(Exception):
    """Raised when cancel is requested for a terminal or missing job."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


def cancel_job(
    session: Session,
    job: Job,
    *,
    user_id: int | None = None,
    message: str = "Cancelled by user",
) -> Job:
    """Cancel a pending/running job from the Jobs UI (or API).

    - Backup: stop rsync + revoke Celery task (same as stop_backup_job).
    - Other types: mark cancelled + revoke Celery if any; in-flight
      BackgroundTasks may still run briefly — ``_finish`` will not overwrite
      cancelled status.
    """
    if not job:
        raise JobNotCancellable("Job not found")
    if job.status not in ("pending", "running"):
        raise JobNotCancellable(f"Job is already {job.status}")

    msg = (message or "Cancelled by user").strip()[:240] or "Cancelled by user"

    if job.job_type == "backup":
        if job.server_id:
            server = session.get(Server, job.server_id)
            if server and job.status == "running":
                try:
                    backup.stop_backup(server.hostname)
                except Exception as e:
                    logger.warning(f"[Jobs] stop_backup during cancel: {e}")
        _revoke_celery_task(job.celery_task_id)
        _mark_job_cancelled(job, msg, session)
    else:
        _revoke_celery_task(job.celery_task_id)
        # Best-effort: stop hostname-scoped progress markers for patches
        if job.server_id:
            try:
                server = session.get(Server, job.server_id)
                hostname = (server.hostname if server else None) or ""
                if hostname and job.job_type == "os_patch":
                    try:
                        os_patching._append_os_log(hostname, f"[os] {msg}")
                    except Exception:
                        pass
                if hostname and job.job_type == "container_patch":
                    try:
                        container_patching.append_container_log(
                            hostname, f"[containers] {msg}"
                        )
                    except Exception:
                        pass
            except Exception:
                pass
        _mark_job_cancelled(job, msg, session, record_audit=False)

    # Fleet audit row for cancel action (jobs screen / operators)
    try:
        # Prefer request IP; fall back to IP stored when the job was created
        job_ip = None
        try:
            job_ip = (json.loads(job.details or "{}") or {}).get("client_ip")
        except Exception:
            job_ip = None
        audit = make_audit_log(
            user_id=user_id,
            server_id=job.server_id,
            action="job_cancel",
            status="cancelled",
            details=json.dumps(
                {
                    "job_id": job.id,
                    "job_type": job.job_type,
                    "message": msg,
                }
            ),
            finished_at=datetime.utcnow(),
            client_ip=resolve_client_ip(None, fallback=job_ip),
        )
        session.add(audit)
    except Exception as e:
        logger.debug(f"job_cancel audit: {e}")

    session.commit()
    session.refresh(job)
    logger.info(f"[Jobs] Cancelled job #{job.id} ({job.job_type}) by user {user_id}")
    return job


def attach_source_job_states(profiles: list, active_jobs: list[Job]) -> list[dict]:
    by_source: dict[str, Job] = {}
    for job in active_jobs:
        key = job_source_filter(job) or "__full__"
        prev = by_source.get(key)
        if not prev or job.status == "running":
            by_source[key] = job
    out: list[dict] = []
    for profile in profiles:
        row = dict(profile) if isinstance(profile, dict) else profile.model_dump()
        job = by_source.get(row.get("source"))
        if job:
            row["active_job_id"] = job.id
            row["active_job_status"] = job.status
        out.append(row)
    return out


def supersede_running_backups(session: Session, server_id: int) -> int:
    """Clear stuck running/pending jobs for this server so a new backup can start."""
    stuck = session.exec(
        select(Job).where(
            Job.server_id == server_id,
            Job.job_type == "backup",
            Job.status.in_(["pending", "running"]),
        )
    ).all()
    server = session.get(Server, server_id)
    for job in stuck:
        _revoke_celery_task(job.celery_task_id)
        _mark_job_failed(job, "Superseded by new backup run", session)
    if server and stuck:
        backup.stop_backup(server.hostname)
    if stuck:
        session.commit()
        logger.info(f"[Jobs] Superseded {len(stuck)} running backup job(s) for server {server_id}")
    return len(stuck)


# host_facts normally finishes in a minute. The stale cutoff is the Celery
# task time limit, so a live probe is not failed early.


def _release_host_facts_refresh(session: Session, server_id: int | None) -> None:
    """A failed or cancelled facts job must not leave the host on refreshing."""
    if not server_id:
        return
    server = session.get(Server, server_id)
    if server is None:
        return
    if (getattr(server, "host_facts_status", None) or "") != "refreshing":
        return
    server.host_facts_status = "stale"
    session.add(server)


def cleanup_stale_backup_jobs(session: Session, max_age_minutes: int = 120) -> int:
    """Mark old pending/running Celery jobs failed (worker crash / restart recovery).

    Covers backup, Move, and exclusive Celery types. host_facts uses a shorter
    cutoff so a lost task does not block the next fleet refresh for two hours.
    """
    from ..host_facts import HOST_FACTS_PROBE_SEC

    cutoff = datetime.utcnow() - timedelta(minutes=max_age_minutes)
    facts_cutoff = datetime.utcnow() - timedelta(seconds=HOST_FACTS_PROBE_SEC)
    job_types = [
        "backup",
        "service_migrate",
        "service_migrate_undo",
        "service_migrate_dest_recover",
        *sorted(EXCLUSIVE_CELERY_TYPES),
    ]
    rows = session.exec(
        select(Job).where(
            Job.job_type.in_(job_types),
            Job.status.in_(["pending", "running"]),
        )
    ).all()
    stale = []
    for job in rows:
        created = job.created_at or datetime.utcnow()
        limit = facts_cutoff if (job.job_type or "") == "host_facts" else cutoff
        if created < limit:
            stale.append(job)
    for job in stale:
        if (job.job_type or "") == "host_facts":
            _mark_job_failed(
                job,
                "Host did not respond before the facts probe finished",
                session,
            )
            _release_host_facts_refresh(session, job.server_id)
        else:
            _mark_job_failed(job, "Stale job — worker timeout or restart", session)
    if stale:
        session.commit()
        logger.info(f"[Jobs] Cleaned up {len(stale)} stale Celery job(s)")
    return len(stale)


# Default-queue housekeeping. Not a host exclusive slot and not the 2h stale sweep.
_HOUSEKEEPING_JOB_TYPES = frozenset({"retention", "herder_backup"})

# Celery-owned types survive a web restart. Everything else runs in this
# process (BackgroundTasks / thread pools) and is dead after uvicorn exits.
_CELERY_JOB_TYPES = (
    frozenset(
        {
            "backup",
            "service_migrate",
            "service_migrate_undo",
            "service_migrate_dest_recover",
        }
    )
    | EXCLUSIVE_CELERY_TYPES
    | _HOUSEKEEPING_JOB_TYPES
)


def _is_celery_owned_job(job: Job) -> bool:
    if (job.celery_task_id or "").strip():
        return True
    jt = job.job_type or ""
    return jt in _CELERY_JOB_TYPES or jt.startswith("nmap_")


def _finish_running_audit_for_job(
    session: Session, job: Job, *, status: str, message: str
) -> None:
    """Close the matching running AuditLog row (Job #N started)."""
    if not job or not job.id:
        return
    needle = f"Job #{job.id}"
    rows = session.exec(
        select(AuditLog).where(
            AuditLog.status == "running",
            AuditLog.action == (job.job_type or ""),
        )
    ).all()
    now = datetime.utcnow()
    for audit in rows:
        if needle not in (audit.details or ""):
            continue
        if job.server_id and audit.server_id and int(audit.server_id) != int(job.server_id):
            continue
        audit.status = status
        audit.finished_at = now
        audit.details = f"{needle} · {message}"[:500]
        session.add(audit)


def cleanup_orphan_web_jobs(
    session: Session,
    *,
    reason: str = "Web process restarted — this job was no longer running",
) -> int:
    """Fail pending/running web-process jobs left behind after a restart.

    Celery-owned rows (backup, Move, undo, nmap, exclusive types, retention,
    herder_backup, and host_facts) keep their status. A leftover web-process
    row is failed.
    """
    stale = session.exec(
        select(Job).where(Job.status.in_(["pending", "running"]))
    ).all()
    n = 0
    for job in stale:
        if _is_celery_owned_job(job):
            continue
        _mark_job_failed(job, reason, session, record_audit=False)
        _finish_running_audit_for_job(
            session, job, status="failed", message=reason
        )
        n += 1
    if n:
        session.commit()
        logger.info("[Jobs] Failed %s orphan web job(s) after process restart", n)
    return n


_ORPHAN_GRACE = timedelta(seconds=60)
_ORPHAN_REASON = "Interrupted. The Celery worker is no longer alive."
# Broker expiry is 120s. Wait a little longer so the message is already gone.
_HOST_BOOTSTRAP_EXPIRE_GRACE_SEC = 30
HOST_BOOTSTRAP_EXPIRED_REASON = (
    "expired before a worker picked it up, rerun with a fresh password"
)
HOST_BOOTSTRAP_BUSY_REASON = "another job holds this host, rerun when it finishes"


def celery_worker_activity() -> tuple[bool, set[str]] | None:
    """Whether a Celery worker answered, and the active task ids.

    None means the check could not tell, so callers leave running jobs alone.
    ``(False, set())`` means no worker answered.
    """
    try:
        from ...celery_app import celery

        inspector = celery.control.inspect(timeout=1.0)
        if inspector is None:
            return False, set()
        ping = inspector.ping() or {}
        if not ping:
            return False, set()
        active = inspector.active() or {}
        ids: set[str] = set()
        for tasks in active.values():
            if not isinstance(tasks, list):
                continue
            for task in tasks:
                if isinstance(task, dict) and task.get("id"):
                    ids.add(str(task["id"]))
        return True, ids
    except Exception as exc:
        logger.warning("[Jobs] Celery worker check failed: %s", type(exc).__name__)
        return None


def fail_expired_host_bootstrap(session: Session, job: Job) -> bool:
    """Fail a pending host bootstrap. That drops the exclusive lane for the host."""
    if job is None or (job.job_type or "") != "host_bootstrap" or job.status != "pending":
        return False
    _mark_job_failed(
        job, HOST_BOOTSTRAP_EXPIRED_REASON, session, record_audit=False
    )
    _finish_running_audit_for_job(
        session, job, status="failed", message=HOST_BOOTSTRAP_EXPIRED_REASON
    )
    return True


def fail_expired_host_bootstrap_by_id(job_id: int) -> None:
    """Celery discarded the message. The row must not stay pending."""
    with _get_fresh_session() as session:
        job = session.get(Job, int(job_id))
        if not fail_expired_host_bootstrap(session, job):
            return
        session.commit()
        logger.info("[Jobs] host_bootstrap job #%s expired before a worker took it", job_id)


def _fail_expired_pending_host_bootstrap(session: Session, now: datetime) -> int:
    try:
        from ...tasks import HOST_BOOTSTRAP_EXPIRES_SEC

        limit = int(HOST_BOOTSTRAP_EXPIRES_SEC)
    except Exception:
        limit = 120
    cutoff = now - timedelta(seconds=limit + _HOST_BOOTSTRAP_EXPIRE_GRACE_SEC)
    rows = session.exec(
        select(Job).where(
            Job.job_type == "host_bootstrap",
            Job.status == "pending",
        )
    ).all()
    n = 0
    for job in rows:
        created = job.created_at or now
        if created > cutoff:
            continue
        if fail_expired_host_bootstrap(session, job):
            n += 1
    return n


def reconcile_orphaned_running_jobs(session: Session) -> int:
    """Fail a running job whose Celery worker is no longer alive.

    When workers still answer, a task that is not active is interrupted only
    after a short grace so a row that just became running is not failed.
    A pending host_bootstrap older than the broker expiry, plus a short grace,
    is failed too. Celery drops that message without running it.
    """
    now = datetime.utcnow()
    n = _fail_expired_pending_host_bootstrap(session, now)
    state = celery_worker_activity()
    if state is None:
        if n:
            session.commit()
            logger.info("[Jobs] Failed %s expired host_bootstrap job(s)", n)
        return n
    alive, active = state
    rows = session.exec(select(Job).where(Job.status == "running")).all()
    for job in rows:
        if not _is_celery_owned_job(job):
            continue
        task_id = (job.celery_task_id or "").strip()
        if alive and task_id and task_id in active:
            continue
        if alive:
            started = job.started_at or job.created_at or now
            if now - started < _ORPHAN_GRACE:
                continue
        _mark_job_failed(job, _ORPHAN_REASON, session, record_audit=False)
        _finish_running_audit_for_job(
            session, job, status="failed", message=_ORPHAN_REASON
        )
        if (job.job_type or "") == "host_facts":
            _release_host_facts_refresh(session, job.server_id)
        n += 1
    if n:
        session.commit()
        logger.info("[Jobs] Interrupted %s running or expired job(s)", n)
    return n


def _send_summary_webhook(server_hostname: str, job_type: str, status: str, summary: str):
    try:
        from ..alert_channels import send_webhook

        msg = f"PiHerder {job_type} on {server_hostname}: {status}\n{summary[:400]}"
        sev = "critical" if status in ("failed", "error") else "info"
        send_webhook(
            msg,
            event="job",
            severity=sev,
            extra={
                "job_type": job_type,
                "status": status,
                "server": server_hostname,
            },
        )
    except Exception:
        pass


def create_job_and_run(
    background_tasks: BackgroundTasks,
    session: Session,
    server: Server,
    job_type: str,
    user_id: int | None = None,
    source_filter: str | None = None,
    os_steps: list[str] | None = None,
    service: str | None = None,
    api_token_id: int | None = None,
    api_token_name: str | None = None,
    bootstrap_options: dict | None = None,
):
    server_id = server.id if server is not None else None
    actor_extra: dict = {}
    if user_id is not None:
        actor_extra["user_id"] = user_id
    if api_token_id is not None:
        actor_extra["api_token_id"] = api_token_id
    if api_token_name:
        actor_extra["api_token_name"] = str(api_token_name)[:120]
    boot_opts = bootstrap_options or {}
    boot_user = str(boot_opts.get("bootstrap_username") or "").strip()[:32]
    boot_confirm = bool(boot_opts.get("confirm_docker_bootstrap"))
    boot_password = str(boot_opts.get("sudo_password") or "")
    if server_id and job_type in ("host_reboot", "os_patch", "container_patch", "backup"):
        blocker = _reboot_lane_blocker(session, server_id, job_type)
        if blocker:
            logger.info(
                "[Jobs] %s skip — %s job #%s already active for server %s",
                job_type,
                blocker.job_type,
                blocker.id,
                server_id,
            )
            raise JobAlreadyActive(blocker)
    if job_type in _CONTAINER_SERVICE_JOB_TYPES:
        source_filter, service = container_service_target(source_filter, service)
        if server_id:
            blocker = _active_stack_mutating_job(session, server_id)
            if blocker:
                logger.info(
                    "[Jobs] %s skip — %s job #%s already active for server %s",
                    job_type,
                    blocker.job_type,
                    blocker.id,
                    server_id,
                )
                raise JobAlreadyActive(blocker)
    if job_type == "backup":
        cleanup_stale_backup_jobs(session)
        if server_id:
            active = get_active_job_for_source(session, server_id, source_filter)
            if active:
                raise BackupAlreadyRunning(active)
    prune_kind = None
    if job_type == "docker_prune":
        from ..input_validation import PRUNE_TYPES

        prune_kind = (source_filter or "both").strip().lower() or "both"
        if prune_kind not in PRUNE_TYPES:
            raise ValueError(
                "prune_type must be images, containers, both, networks, or volumes"
            )
    if (
        job_type in _EXCLUSIVE_JOB_TYPES
        and job_type != "host_bootstrap"
        and server_id is not None
    ):
        active = _active_job_of_type(session, server_id, job_type)
        if active:
            logger.info(
                f"[Jobs] {job_type} skip — job #{active.id} already active "
                f"for server {server_id}"
            )
            raise JobAlreadyActive(active)
    job = Job(server_id=server_id, job_type=job_type, status="pending")
    if job_type == "backup":
        job.details = _initial_job_details(
            "Backup queued…",
            source_filter=source_filter,
            queued_at=datetime.utcnow().isoformat(),
            **actor_extra,
        )
    else:
        labels = {
            "os_patch": "OS patch queued…",
            "container_patch": "Container patch queued…",
            "host_reboot": "Host reboot queued…",
            "retention": "Retention cleanup queued…",
            "herder_backup": "PiHerder backup queued…",
            "host_facts": "Host facts queued…",
            "os_update_check": "OS update check queued…",
            "container_update_check": "Container update check queued…",
            "docker_stack_check": "Stack update check queued…",
            "docker_stack_deploy": "Stack deploy queued…",
            "docker_stack_stop": "Stack stop queued…",
            "docker_stack_start": "Stack start queued…",
            "docker_stack_restart": "Stack restart queued…",
            "docker_stack_down": "Stack undeploy queued…",
            "docker_stack_remove": "Stack delete queued…",
            "container_start": f"Start {(service or '').strip() or 'container'} queued…",
            "container_stop": f"Stop {(service or '').strip() or 'container'} queued…",
            "container_restart": f"Restart {(service or '').strip() or 'container'} queued…",
            "container_redeploy": f"Update {(service or '').strip() or 'container'} queued…",
            "docker_prune": f"Docker prune ({prune_kind or 'both'}) queued…",
            "host_bootstrap": "Host tool bootstrap queued…",
        }
        detail_extra = dict(actor_extra)
        if job_type == "host_bootstrap":
            detail_extra["bootstrap_username"] = boot_user
            detail_extra["confirm_docker_bootstrap"] = boot_confirm
        if prune_kind:
            detail_extra["prune_type"] = prune_kind
        if job_type in _CONTAINER_SERVICE_JOB_TYPES:
            detail_extra["source_filter"] = (source_filter or "").strip()
            detail_extra["service"] = (service or "").strip()
        job.details = _initial_job_details(
            labels.get(job_type, f"{job_type} queued…"),
            **detail_extra,
        )
    session.add(job)
    session.commit()
    session.refresh(job)

    # Demo sandbox: finish immediately with canned success (no live SSH / Celery)
    from ..demo import demo_mode

    if demo_mode():
        _start_demo_job(session, job)
        return _finish_demo_job(
            session,
            job,
            user_id=user_id,
            api_token_id=api_token_id,
            api_token_name=api_token_name,
            source_filter=source_filter,
        )

    audit = None
    if job_type == "backup":
        src_label = source_filter or "all sources"
        record_backup_audit_event(
            session,
            server_id=server_id,
            job_id=job.id,
            phase="request",
            user_id=user_id,
            api_token_id=api_token_id,
            api_token_name=api_token_name,
            source_filter=source_filter,
            message=f"Backup requested for {src_label}",
        )
        record_backup_audit_event(
            session,
            server_id=server_id,
            job_id=job.id,
            phase="queued",
            user_id=user_id,
            api_token_id=api_token_id,
            api_token_name=api_token_name,
            source_filter=source_filter,
            message="Waiting for worker",
        )
        session.commit()
        if not HAS_CELERY or not backup_server:
            msg = "Celery worker required for backups — start celery-worker container"
            _mark_job_terminal(job, msg, session, status="failed", record_audit=True)
            session.commit()
            raise RuntimeError(msg)
        try:
            logger.info(f"[Jobs] Enqueuing backup job #{job.id} for server {server_id} to Celery")
            async_result = backup_server.delay(
                server.id,
                job_id=job.id,
                source_filter=source_filter,
            )
            job.celery_task_id = async_result.id
            session.add(job)
            session.commit()
        except Exception as e:
            msg = "Failed to enqueue backup to Celery"
            logger.error("[Jobs] %s: %s", msg, type(e).__name__)
            _mark_job_terminal(job, msg, session, status="failed", record_audit=True)
            session.commit()
            raise RuntimeError(msg) from e
    else:
        start_details = f"Job #{job.id} started"
        if job_type == "os_patch" and os_steps:
            start_details = f"Job #{job.id} started · {','.join(os_steps)}"
        elif job_type == "docker_prune" and prune_kind:
            start_details = f"Job #{job.id} started · {prune_kind}"
        elif job_type == "host_bootstrap":
            who = boot_user or (getattr(server, "ssh_username", None) or "")
            start_details = f"Job #{job.id} started · {who}"[:500]
        audit = make_audit_log(
            user_id=user_id,
            server_id=server_id,
            api_token_id=api_token_id,
            api_token_name=api_token_name,
            action=job_type,
            status="running",
            details=start_details,
            client_ip=resolve_client_ip(
                None,
                fallback=(json.loads(job.details or "{}") or {}).get("client_ip")
                if job.details
                else None,
            ),
        )
        session.add(audit)
        session.commit()
        session.refresh(audit)

    if job_type == "container_patch":
        handoff_exclusive(
            job_id=job.id,
            server_id=server.id,
            audit_id=audit.id,
            job_type=job_type,
            background_tasks=background_tasks,
            bg_fn=_run_container_job,
            bg_args=(job.id, server.id, audit.id),
            pool=_patch_apply_pool,
            sync_fn=_execute_container_patch_sync,
            sync_args=(job.id, server.id, audit.id),
        )
    elif job_type == "host_reboot":
        handoff_exclusive(
            job_id=job.id,
            server_id=server.id,
            audit_id=audit.id,
            job_type=job_type,
            background_tasks=background_tasks,
            bg_fn=_run_host_reboot_job,
            bg_args=(job.id, server.id, audit.id),
            pool=_patch_apply_pool,
            sync_fn=_execute_host_reboot,
            sync_args=(job.id, server.id, audit.id),
        )
    elif job_type == "os_patch":
        handoff_exclusive(
            job_id=job.id,
            server_id=server.id,
            audit_id=audit.id,
            job_type=job_type,
            payload={"os_steps": os_steps},
            background_tasks=background_tasks,
            bg_fn=_run_os_patch_job,
            bg_args=(job.id, server.id, audit.id, os_steps),
            pool=_patch_apply_pool,
            sync_fn=_execute_os_patch_sync,
            sync_args=(job.id, server.id, audit.id, os_steps),
        )
    elif job_type == "os_update_check":
        handoff_exclusive(
            job_id=job.id,
            server_id=server.id,
            audit_id=audit.id,
            job_type=job_type,
            background_tasks=background_tasks,
            bg_fn=_run_os_update_check_job,
            bg_args=(job.id, server.id, audit.id),
            pool=_update_check_pool,
            sync_fn=_execute_os_update_check,
            sync_args=(job.id, server.id, audit.id),
        )
    elif job_type == "host_facts":
        handoff_exclusive(
            job_id=job.id,
            server_id=server.id,
            audit_id=audit.id,
            job_type=job_type,
            background_tasks=background_tasks,
            bg_fn=_run_host_facts_job,
            bg_args=(job.id, server.id, audit.id),
        )
    elif job_type == "docker_prune":
        handoff_exclusive(
            job_id=job.id,
            server_id=server.id,
            audit_id=audit.id,
            job_type=job_type,
            payload={"prune_type": prune_kind or "both"},
            background_tasks=background_tasks,
            bg_fn=_run_docker_prune_job,
            bg_args=(job.id, server.id, audit.id, prune_kind or "both"),
            pool=_update_check_pool,
            sync_fn=_execute_docker_prune,
            sync_args=(job.id, server.id, audit.id, prune_kind or "both"),
        )
    elif job_type == "container_update_check":
        handoff_exclusive(
            job_id=job.id,
            server_id=server.id,
            audit_id=audit.id,
            job_type=job_type,
            background_tasks=background_tasks,
            bg_fn=_run_container_update_check_job,
            bg_args=(job.id, server.id, audit.id),
            pool=_update_check_pool,
            sync_fn=_execute_container_update_check,
            sync_args=(job.id, server.id, audit.id),
        )
    elif job_type == "docker_stack_check":
        project_path = (source_filter or "").strip()  # reuse source_filter slot for path
        handoff_exclusive(
            job_id=job.id,
            server_id=server.id,
            audit_id=audit.id,
            job_type=job_type,
            payload={"project_path": project_path},
            background_tasks=background_tasks,
            bg_fn=_run_docker_stack_check_job,
            bg_args=(job.id, server.id, audit.id, project_path),
            pool=_update_check_pool,
            sync_fn=_execute_docker_stack_check,
            sync_args=(job.id, server.id, audit.id, project_path),
        )
    elif job_type == "docker_stack_deploy":
        project_path = (source_filter or "").strip()
        handoff_exclusive(
            job_id=job.id,
            server_id=server.id,
            audit_id=audit.id,
            job_type=job_type,
            payload={"project_path": project_path, "pull": True, "compose_files": []},
            background_tasks=background_tasks,
            bg_fn=_run_docker_stack_deploy_job,
            bg_args=(job.id, server.id, audit.id, project_path, True),
            pool=_update_check_pool,
            sync_fn=_execute_docker_stack_deploy,
            sync_args=(job.id, server.id, audit.id, project_path, True, []),
        )
    elif job_type in _CONTAINER_SERVICE_JOB_TYPES:
        path, svc = container_service_target(source_filter, service)
        action = _CONTAINER_SERVICE_ACTIONS[job_type]
        handoff_exclusive(
            job_id=job.id,
            server_id=server.id,
            audit_id=audit.id,
            job_type=job_type,
            payload={"project_path": path, "service": svc, "action": action},
            background_tasks=background_tasks,
            bg_fn=_run_container_service_job,
            bg_args=(job.id, server.id, audit.id, path, svc, action),
            pool=_update_check_pool,
            sync_fn=_execute_container_service,
            sync_args=(job.id, server.id, audit.id, path, svc, action),
        )
    elif job_type in _STACK_LIFECYCLE_JOB_TYPES:
        project_path = (source_filter or "").strip()
        action = job_type.replace("docker_stack_", "", 1)
        handoff_exclusive(
            job_id=job.id,
            server_id=server.id,
            audit_id=audit.id,
            job_type=job_type,
            payload={"project_path": project_path, "action": action},
            background_tasks=background_tasks,
            bg_fn=_run_docker_stack_lifecycle_job,
            bg_args=(job.id, server.id, audit.id, project_path, action),
            pool=_update_check_pool,
            sync_fn=_execute_docker_stack_lifecycle,
            sync_args=(job.id, server.id, audit.id, project_path, action),
        )
    elif job_type == "docker_stack_remove":
        project_path = (source_filter or "").strip()
        handoff_exclusive(
            job_id=job.id,
            server_id=server.id,
            audit_id=audit.id,
            job_type=job_type,
            payload={"project_path": project_path},
            background_tasks=background_tasks,
            bg_fn=_run_docker_stack_remove_job,
            bg_args=(job.id, server.id, audit.id, project_path),
            pool=_update_check_pool,
            sync_fn=_execute_docker_stack_remove,
            sync_args=(job.id, server.id, audit.id, project_path),
        )
    elif job_type == "retention":
        handoff_housekeeping(
            job_id=job.id,
            server_id=server.id,
            audit_id=audit.id,
            job_type=job_type,
            background_tasks=background_tasks,
            bg_fn=_run_retention_job,
            bg_args=(job.id, server.id, audit.id),
        )
    elif job_type == "host_bootstrap":
        holder = _other_active_job(session, server.id, "host_bootstrap", job.id)
        if holder is not None:
            # Do not enqueue. A retry would put the sudo password on the broker again.
            _mark_job_failed(
                job, HOST_BOOTSTRAP_BUSY_REASON, session, record_audit=False
            )
            _finish_running_audit_for_job(
                session,
                job,
                status="failed",
                message=HOST_BOOTSTRAP_BUSY_REASON,
            )
            session.commit()
            return job
        enc_pw = ""
        if boot_password:
            from ...security import encryption as encmod

            enc_pw = encmod.encrypt_str(boot_password)
        boot_payload = {
            "confirm_docker_bootstrap": boot_confirm,
            "bootstrap_username": boot_user,
            "sudo_password_encrypted": enc_pw,
        }
        handoff_exclusive(
            job_id=job.id,
            server_id=server.id,
            audit_id=audit.id,
            job_type=job_type,
            payload=boot_payload,
            background_tasks=background_tasks,
            bg_fn=_run_host_bootstrap_job,
            bg_args=(job.id, server.id, audit.id, boot_payload),
            pool=_patch_apply_pool,
            sync_fn=_execute_host_bootstrap,
            sync_args=(job.id, server.id, audit.id, boot_payload),
        )
    elif job_type == "herder_backup":
        handoff_housekeeping(
            job_id=job.id,
            server_id=server.id if server is not None else 0,
            audit_id=audit.id,
            job_type=job_type,
            background_tasks=background_tasks,
            bg_fn=_run_herder_backup_job,
            bg_args=(job.id, audit.id),
        )

    return job


def enqueue_backup_for_server(
    session: Session,
    server: Server,
    user_id: int | None = None,
    source_filter: str | None = None,
    scheduled: bool = False,
    details_extra: dict | None = None,
) -> Job:
    """Create Job + AuditLog in DB and hand off to Celery — web never runs rsync.

    ``scheduled`` is true only for the cron path. Backup now stays false, and
    its audit line does not say the run was scheduled.
    """
    cleanup_stale_backup_jobs(session)
    reboot = _active_job_of_type(session, server.id, "host_reboot")
    if reboot:
        logger.info(
            "[Jobs] Backup skip — host reboot job #%s active for server %s",
            reboot.id,
            server.id,
        )
        raise JobAlreadyActive(reboot)
    active = get_active_job_for_source(session, server.id, source_filter)
    if active:
        logger.info(f"[Jobs] Skipping enqueue — backup job #{active.id} already active for server {server.id}")
        return active
    job = Job(server_id=server.id, job_type="backup", status="pending")
    job.details = _initial_job_details(
        "Backup queued…",
        source_filter=source_filter,
        user_id=user_id,
        queued_at=datetime.utcnow().isoformat(),
        scheduled=bool(scheduled),
        **(details_extra or {}),
    )
    session.add(job)
    session.commit()
    session.refresh(job)

    from ..demo import demo_mode

    if demo_mode():
        _start_demo_job(session, job)
        return _finish_demo_job(
            session,
            job,
            user_id=user_id,
            source_filter=source_filter,
        )

    src_label = source_filter or "all sources"
    request_message = (
        f"Scheduled backup requested for {src_label}"
        if scheduled
        else f"Backup requested for {src_label}"
    )
    record_backup_audit_event(
        session,
        server_id=server.id,
        job_id=job.id,
        phase="request",
        user_id=user_id,
        source_filter=source_filter,
        message=request_message,
    )
    record_backup_audit_event(
        session,
        server_id=server.id,
        job_id=job.id,
        phase="queued",
        user_id=user_id,
        source_filter=source_filter,
        message="Waiting for worker",
    )
    session.commit()

    if not HAS_CELERY or not backup_server:
        msg = "Celery worker required for backups"
        _mark_job_terminal(job, msg, session, status="failed", record_audit=True)
        session.commit()
        raise RuntimeError(msg)

    try:
        async_result = backup_server.delay(
            server.id,
            job_id=job.id,
            source_filter=source_filter,
        )
        job.celery_task_id = async_result.id
        session.add(job)
        session.commit()
        session.refresh(job)
    except Exception as e:
        msg = "Failed to enqueue backup to Celery"
        logger.error("[Jobs] %s: %s", msg, type(e).__name__)
        _mark_job_terminal(job, msg, session, status="failed", record_audit=True)
        session.commit()
        raise RuntimeError(msg) from e
    return job


def _start_demo_job(session: Session, job: Job) -> Job:
    """Demo simulation is executing. Stamp ``web`` while the row is running.

    ``overwrite=False`` so a Celery nodename already on the row is kept.
    Terminal rows are left alone.
    """
    from ..job_worker import WEB_WORKER_NAME, stamp_job_worker

    if not job or (job.status or "") in ("success", "failed", "cancelled"):
        return job
    if job.status != "running":
        job.status = "running"
        if job.started_at is None:
            job.started_at = datetime.utcnow()
    stamp_job_worker(job, WEB_WORKER_NAME, overwrite=False)
    session.add(job)
    session.commit()
    return job


def _finish_demo_job(
    session: Session,
    job: Job,
    *,
    user_id: int | None = None,
    api_token_id: int | None = None,
    api_token_name: str | None = None,
    source_filter: str | None = None,
) -> Job:
    """Mark job success with demo simulation (no outbound side effects)."""
    _start_demo_job(session, job)
    msg = "Demo simulation — no live host action"
    details: dict = {}
    if job.details:
        try:
            details = json.loads(job.details) or {}
            if not isinstance(details, dict):
                details = {}
        except Exception:
            details = {}
    lines = list(details.get("log_lines") or [])
    lines.append(msg)
    details["log_lines"] = lines[-20:]
    details["current"] = "success"
    details["status"] = "success"
    details["summary"] = "Demo simulation"
    details["done"] = True
    details["demo"] = True
    if source_filter:
        details["source_filter"] = source_filter
    job.status = "success"
    job.finished_at = datetime.utcnow()
    job.details = json.dumps(details)
    from ..job_worker import WEB_WORKER_NAME, stamp_job_worker

    stamp_job_worker(job, WEB_WORKER_NAME, overwrite=False)
    session.add(job)

    if job.job_type == "backup":
        try:
            record_backup_audit_event(
                session,
                server_id=job.server_id,
                job_id=job.id,
                phase="request",
                user_id=user_id,
                api_token_id=api_token_id,
                api_token_name=api_token_name,
                source_filter=source_filter,
                message=f"Demo backup requested",
            )
            record_backup_audit_from_job(
                session,
                job,
                "success",
                message=msg,
                output_snippet={"demo": True, "summary": "Demo simulation"},
            )
        except Exception:
            logger.exception("[Jobs] demo backup audit failed job=%s", job.id)
    else:
        session.add(
            make_audit_log(
                user_id=user_id,
                server_id=job.server_id,
                api_token_id=api_token_id,
                api_token_name=api_token_name,
                action=job.job_type or "job",
                status="success",
                details=f"Job #{job.id} · Demo simulation",
                finished_at=datetime.utcnow(),
            )
        )
    session.commit()
    session.refresh(job)
    logger.info("[Jobs] Demo simulation finished job #%s type=%s", job.id, job.job_type)
    return job


def _initial_job_details(queue_message: str, **extra) -> str:
    """JSON for a newly queued job (UI poll shape).

    Always snapshot ``client_ip`` from the current request (when present) so
    Celery/background audit rows can attribute the original operator IP.
    """
    data = {
        "current": "queued",
        "log_lines": [queue_message],
        "done": False,
    }
    data.update(extra)
    if not data.get("client_ip"):
        ip = get_request_client_ip()
        if ip:
            data["client_ip"] = ip
    # Demo sandbox: do not snapshot real visitor IPs into job JSON either
    if data.get("client_ip"):
        try:
            from ..demo import scrub_audit_client_ip

            data["client_ip"] = scrub_audit_client_ip(
                data.get("client_ip"), for_display=False
            )
        except Exception:
            pass
    return json.dumps(data)


def _merge_job_details(job: Job, **fields) -> None:
    """Merge keys into Job.details JSON (for UI polling / holding modal)."""
    try:
        data = json.loads(job.details or "{}")
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    for k, v in fields.items():
        if k == "log_line" and v:
            lines = list(data.get("log_lines") or [])
            lines.append(str(v))
            data["log_lines"] = lines[-40:]
        elif k == "log_lines" and v is not None:
            data["log_lines"] = list(v)[-40:]
        else:
            data[k] = v
    job.details = json.dumps(data)


def _flush_job_progress(
    job_id: int, current: str, log_line: str, *, default_current: str = "running", **extra
) -> None:
    """Best-effort live Job.details update for JobHold / progress polling."""
    try:
        with _get_fresh_session() as s:
            job = s.get(Job, job_id)
            if not job or job.status not in ("pending", "running"):
                return
            _merge_job_details(
                job,
                current=current or default_current,
                log_line=log_line,
                done=False,
                **extra,
            )
            s.add(job)
            s.commit()
    except Exception as e:
        logger.debug(f"job progress flush: {e}")


def _create_queued_job_with_audit(
    session: Session,
    *,
    server_id: int | None,
    job_type: str,
    queue_message: str,
    user_id: int | None = None,
    api_token_id: int | None = None,
    api_token_name: str | None = None,
    audit_details: str | None = None,
    **details_extra,
) -> tuple[Job, AuditLog]:
    """Insert pending Job + running AuditLog; commit both. Caller starts work.

    ``audit_details`` may include ``{job_id}`` which is filled after the Job row exists.
    """
    if user_id is not None and "user_id" not in details_extra:
        details_extra["user_id"] = user_id
    if api_token_id is not None and "api_token_id" not in details_extra:
        details_extra["api_token_id"] = api_token_id
    if api_token_name and "api_token_name" not in details_extra:
        details_extra["api_token_name"] = str(api_token_name)[:120]
    job = Job(
        server_id=server_id,
        job_type=job_type,
        status="pending",
        details=_initial_job_details(queue_message, **details_extra),
    )
    session.add(job)
    session.commit()
    session.refresh(job)
    if audit_details is None:
        details = f"Job #{job.id} started"
    else:
        details = audit_details.format(job_id=job.id)
    try:
        job_ip = (json.loads(job.details or "{}") or {}).get("client_ip")
    except Exception:
        job_ip = None
    audit = make_audit_log(
        user_id=user_id,
        server_id=server_id,
        api_token_id=api_token_id,
        api_token_name=api_token_name,
        action=job_type,
        status="running",
        details=details,
        client_ip=resolve_client_ip(None, fallback=job_ip),
    )
    session.add(audit)
    session.commit()
    session.refresh(audit)
    return job, audit


def _human_job_summary(job_type: str, status: str, snippet: str) -> str:
    """Short line for holding-modal completion."""
    try:
        data = json.loads(snippet) if snippet and str(snippet).strip().startswith(("{", "[")) else None
    except Exception:
        data = None
    if job_type == "os_update_check" and isinstance(data, dict):
        if status == "failed":
            return ("failed: " + str(data.get("error") or "check failed"))[:200]
        ready = data.get("actionable_count", data.get("updates_count"))
        phased = data.get("phased_count") or 0
        total = data.get("total_upgradable")
        if (data.get("backend") or "") == "ha_cli":
            parts = [f"{ready} HA component(s) ready"]
            sample = data.get("packages_sample") or []
            if sample:
                parts.append(", ".join(str(s) for s in sample[:3]))
        else:
            parts = [f"{ready} ready to install"]
            if phased:
                parts.append(f"{phased} phased")
            if total is not None and total != ready:
                parts.append(f"{total} listed")
        if data.get("reboot_pending"):
            parts.append("reboot pending")
        if data.get("error"):
            parts.append(f"note: {str(data['error'])[:80]}")
        return " · ".join(parts)
    if job_type == "container_update_check" and isinstance(data, dict):
        if status == "failed":
            return "image check failed"
        n = len(data.get("projects_with_updates") or [])
        checked = len(data.get("projects_checked") or data.get("checked") or [])
        return f"{n} project(s) with image updates" + (f" ({checked} checked)" if checked else "")
    if job_type == "docker_stack_check" and isinstance(data, dict):
        proj = data.get("project") or data.get("project_path") or "stack"
        if status != "failed" and data.get("has_updates"):
            imgs = data.get("updated_images") or []
            return f"{proj}: updates available ({len(imgs)} image(s))"
        if status == "success" and data.get("success"):
            return f"{proj}: images up to date"
        return f"{proj}: check failed"
    if job_type == "docker_stack_deploy" and isinstance(data, dict):
        proj = data.get("project") or data.get("project_path") or "stack"
        if status == "success" and data.get("success"):
            return f"{proj}: deploy ok"
        err = data.get("error") or status
        return f"{proj}: deploy failed — {err}"[:200]
    if job_type in _CONTAINER_SERVICE_JOB_TYPES and isinstance(data, dict):
        svc = data.get("service") or "service"
        act = _CONTAINER_SERVICE_ACTIONS.get(job_type, "stop")
        if status == "success":
            return f"{svc}: {act} ok"
        err = data.get("error") or status
        return f"{svc}: {act} failed — {err}"[:200]
    if job_type in _STACK_LIFECYCLE_JOB_TYPES and isinstance(data, dict):
        proj = data.get("project") or data.get("project_path") or "stack"
        act = data.get("action") or job_type.replace("docker_stack_", "", 1)
        if status == "success":
            return f"{proj}: {act} ok"
        err = data.get("error") or status
        return f"{proj}: {act} failed — {err}"[:200]
    if job_type == "docker_stack_remove" and isinstance(data, dict):
        proj = data.get("project") or data.get("project_path") or "stack"
        if status == "success":
            return f"{proj}: project deleted"
        err = data.get("error") or status
        return f"{proj}: delete failed — {err}"[:200]
    if job_type in ("template_deploy", "template_redeploy") and isinstance(data, dict):
        proj = data.get("project_name") or data.get("project") or "template"
        slug = data.get("template_slug") or ""
        label = f"{slug}/{proj}" if slug else proj
        if status == "success":
            ver = data.get("config_version")
            return f"{label}: ok" + (f" (V{ver})" if ver is not None else "")
        err = data.get("error") or status
        return f"{label}: failed — {err}"[:200]
    if job_type == "template_drift_check" and isinstance(data, dict):
        proj = data.get("project_name") or data.get("project") or "template"
        st = data.get("drift_status") or data.get("status") or status
        n = data.get("diff_count")
        if status == "success" and (st == "in_sync" or (data.get("success") and st != "drifted")):
            return f"{proj}: in sync"
        if st == "drifted":
            return f"{proj}: drifted" + (f" ({n} file(s))" if n is not None else "")
        err = data.get("error") or data.get("reason") or st
        return f"{proj}: drift unknown — {err}"[:200]
    if job_type == "os_patch" and isinstance(data, dict):
        if status == "failed":
            return str(data.get("error") or "failed")[:200]
        return (data.get("summary") or snippet or status)[:200]
    if job_type == "container_patch":
        if status == "failed":
            if isinstance(data, dict) and data.get("error"):
                return str(data.get("error"))[:200]
            return "failed"
        if isinstance(data, dict):
            return (data.get("summary") or container_patching.summarize_container_patch(data) or status)[:200]
        return (snippet or status)[:200]
    if job_type == "retention":
        if status == "failed":
            return (snippet or "failed")[:200]
        return (snippet or "Retention complete")[:200]
    if job_type == "host_bootstrap":
        if isinstance(data, dict):
            msg = str(data.get("message") or status)
            feats = data.get("features") or []
            if isinstance(feats, list) and feats:
                msg = f"{msg} ({', '.join(str(item) for item in feats)})"
            os_id = str(data.get("os_id") or "")
            codename = str(data.get("codename") or "")
            who = str(data.get("bootstrap_username") or "")
            bits = [msg]
            if os_id or codename:
                bits.append(" ".join(part for part in (os_id, codename) if part))
            if who:
                bits.append(who)
            return " · ".join(bits)[:200]
        return (snippet or status)[:200]
    return (snippet or status)[:200]


def _finish(audit_id: int, job_id: int, status: str, snippet: str, hostname: str = "", job_type: str = ""):
    server_id = None
    jt = job_type or ""
    with _get_fresh_session() as s:
        audit = s.get(AuditLog, audit_id)
        job = s.get(Job, job_id)
        jt = job_type or (job.job_type if job else "") or ""
        if job and job.server_id:
            server_id = job.server_id
        # Honour user cancel — do not overwrite cancelled jobs when worker finishes
        if job and job.status == "cancelled":
            if audit and audit.status == "running":
                audit.status = "cancelled"
                audit.finished_at = datetime.utcnow()
                if not audit.details or _JOB_STARTED_RE.search(audit.details or ""):
                    audit.details = f"Job #{job_id} · Cancelled by user"[:500]
                s.add(audit)
            if (job.job_type or "") == "host_facts":
                _release_host_facts_refresh(s, job.server_id)
            s.commit()
            return
        summary = _human_job_summary(jt, status, snippet)
        if audit:
            audit.status = status
            # OS patch stores JSON + apt log_tail; allow a larger snippet than default
            max_snip = 16000 if jt == "os_patch" else 2000
            audit.output_snippet = (snippet or "")[:max_snip]
            audit.finished_at = datetime.utcnow()
            # Backfill request IP from job.details when audit was started without context
            if not getattr(audit, "client_ip", None) and job and job.details:
                try:
                    jip = (json.loads(job.details or "{}") or {}).get("client_ip")
                    if jip:
                        audit.client_ip = resolve_client_ip(None, fallback=str(jip)[:64])
                except Exception:
                    pass
            # Replace "Job #N started" with a scannable finished line for the audit list
            if jt == "os_patch" and summary:
                audit.details = f"Job #{job_id} · {summary}"[:500]
            elif (
                status in ("success", "failed", "cancelled")
                and summary
                and (not audit.details or _JOB_STARTED_RE.search(audit.details or ""))
            ):
                audit.details = f"Job #{job_id} · {summary}"[:500]
            s.add(audit)
        if job:
            # Already terminal (e.g. Celery wrote success first) — still run
            # notification resolve below; only skip re-writing the job row.
            already_done = (
                job.status in ("success", "failed", "cancelled") and job.finished_at
            )
            if not already_done:
                job.status = status
                job.finished_at = datetime.utcnow()
                merge_kw: dict = {
                    "current": None if status in ("success", "failed", "cancelled") else status,
                    "status": status,
                    "summary": summary,
                    "result_snippet": (snippet or "")[:1500],
                    "log_line": f"[{status}] {summary}",
                    "done": True,
                }
                # Surface navigation targets from JSON snippets (template deploy, etc.)
                try:
                    snip_data = (
                        json.loads(snippet)
                        if snippet and str(snippet).strip().startswith(("{", "["))
                        else None
                    )
                except Exception:
                    snip_data = None
                if isinstance(snip_data, dict):
                    if snip_data.get("redirect_url"):
                        merge_kw["redirect_url"] = str(snip_data["redirect_url"])[:400]
                    if snip_data.get("deployment_id") is not None:
                        merge_kw["deployment_id"] = snip_data.get("deployment_id")
                _merge_job_details(job, **merge_kw)
                s.add(job)
        s.commit()

        # Backup success/failure notifications (best-effort). Use jt (resolved
        # type), not only the job_type arg — and run even when job row was
        # already terminal so a successful run still clears backup_failed.
        if jt == "backup" and server_id:
            try:
                from ..notifications import notify_backup_failed, resolve_backup_failed
                server = s.get(Server, server_id)
                name = server.name if server else hostname
                if status == "failed":
                    notify_backup_failed(
                        s, server_id, name or str(server_id), (snippet or "")[:300]
                    )
                elif status == "success":
                    resolve_backup_failed(s, server_id)
                    from ..schedule_watch import resolve_backup_schedule_missed

                    resolve_backup_schedule_missed(s, server_id)
            except Exception as e:
                logger.debug(f"backup notification: {e}")
        if jt == "container_update_check" and server_id and status == "success":
            try:
                from ..schedule_watch import resolve_container_check_missed

                resolve_container_check_missed(s, server_id)
            except Exception as e:
                logger.debug(f"container check schedule notification: {e}")
        if jt == "host_facts" and status in ("failed", "cancelled"):
            _release_host_facts_refresh(s, server_id)
            s.commit()

    if hostname and jt:
        _send_summary_webhook(hostname, jt, status, snippet)


async def _run_backup_job(job_id: int, server_id: int, audit_id: int, source_filter: str | None = None):
    """Legacy/local path for backup (kept for fallback and other job types remain here)."""
    with _get_fresh_session() as s:
        server = s.get(Server, server_id)
    hostname = server.hostname if server else str(server_id)
    logger.debug(f"[JOB] Starting backup for {hostname}")
    try:
        sources_override = None
        if source_filter:
            try:
                all_sources = server.get_backup_sources()
                filtered = [s for s in all_sources if s.get("source") == source_filter]
                if filtered:
                    sources_override = filtered
            except Exception as e:
                logger.warning(f"Could not apply source_filter: {e}")

        res = await run_in_threadpool(backup.run_backup, server, sources_override=sources_override)
        summary = json.dumps(res)
        status = "success" if backup.backup_succeeded(res) else "failed"
        _finish(audit_id, job_id, status, summary, hostname, "backup")
    except Exception as e:
        _finish(audit_id, job_id, "failed", str(e), hostname, "backup")


# Back-compat alias
def _flush_container_progress_to_job(job_id: int, current: str, log_line: str) -> None:
    _flush_job_progress(job_id, current, log_line, default_current="patching")


def _prune_dangling_images_after_update(server, job_id: int) -> None:
    """After a successful update, drop dangling images. A prune error stays a log line."""
    from ..docker_management import prune_dangling_images

    try:
        res = prune_dangling_images(server)
        line = "Dangling image prune: " + str(res.get("output") or "done")[:240]
        _flush_job_progress(job_id, "pruning", line, default_current="patching")
    except Exception as exc:
        logger.warning("dangling image prune after update failed: %s", exc)


async def _run_container_job(job_id: int, server_id: int, audit_id: int):
    server, hostname = _load_server_for_job(server_id)
    with _get_fresh_session() as s:
        job = s.get(Job, job_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(job, current="starting", log_line="Container patch started…", done=False)
            s.add(job)
            s.commit()
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, "container_patch")
        return
    logger.debug(f"[JOB] Starting container_patch for {hostname}")
    try:
        container_patching.init_container_patch_progress(hostname, "starting container patch…")
    except Exception:
        pass

    def _on_progress(current: str, msg: str):
        _flush_job_progress(job_id, current, msg, default_current="patching")

    try:
        res = await run_in_threadpool(
            container_patching.run_project_update, server, None, _on_progress
        )
        status = "success" if container_patching.container_patch_succeeded(res) else "failed"
        # Refresh container update counts before UI reload
        if status == "success":
            try:
                with _get_fresh_session() as s:
                    j = s.get(Job, job_id)
                    if j:
                        _merge_job_details(j, current="rechecking", log_line="Rechecking image updates…")
                        s.add(j)
                        s.commit()
                check = await run_in_threadpool(
                    container_patching.check_all_projects_updates, server
                )
                with _get_fresh_session() as s:
                    _apply_container_check_result(s, server_id, check)
                n = len((check or {}).get("projects_with_updates") or [])
                container_patching.append_container_log(
                    hostname, f"[containers] update count refreshed: {n} project(s) with updates"
                )
                _flush_job_progress(
                    job_id,
                    "rechecking",
                    f"[containers] {n} project(s) still have updates",
                    default_current="patching",
                )
            except Exception as e:
                logger.debug(f"post-container-patch recheck: {e}")
                try:
                    container_patching.append_container_log(hostname, f"[containers] recheck failed: {e}")
                except Exception:
                    pass
        try:
            container_patching.mark_container_patch_done(hostname, finished_ok=(status == "success"))
            container_patching.append_container_log(hostname, f"[containers] all done — {status}")
        except Exception:
            pass
        if status == "success":
            _prune_dangling_images_after_update(server, job_id)
        if isinstance(res, dict) and not res.get("summary"):
            res["summary"] = container_patching.summarize_container_patch(res)
        snippet = json.dumps(res) if isinstance(res, dict) else str(res)
        _finish(audit_id, job_id, status, snippet, hostname, "container_patch")
    except Exception as e:
        try:
            container_patching.mark_container_patch_done(hostname, finished_ok=False)
            container_patching.append_container_log(hostname, f"[containers] ERROR: {e}")
        except Exception:
            pass
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps({"error": str(e), "summary": f"Failed: {str(e)[:120]}"}),
            hostname,
            "container_patch",
        )
    finally:
        import asyncio

        async def _delayed_clear():
            await asyncio.sleep(90)
            try:
                container_patching.clear_container_patch_progress(hostname)
            except Exception:
                pass

        try:
            asyncio.create_task(_delayed_clear())
        except Exception:
            pass


async def _run_os_patch_job(job_id: int, server_id: int, audit_id: int, os_steps: list[str] | None = None):
    server, hostname = _load_server_for_job(server_id)
    with _get_fresh_session() as s:
        job = s.get(Job, job_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(job, current="patching", log_line="OS patch started…", done=False)
            s.add(job)
            s.commit()
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, "os_patch")
        return
    # Pre-initialize progress dict so UI streaming/poll sees activity immediately
    try:
        os_patching.init_os_patch_progress(hostname, "starting patch job...")
    except Exception:
        pass
    try:
        res = await run_in_threadpool(os_patching.run_os_patch, server, selected_steps=os_steps)
        status = "success" if os_patching.os_patch_succeeded(res) else "failed"
        if isinstance(res, dict) and (
            res.get("auto_mark_haos") or (res.get("detected_os_type") or "").lower() == "haos"
            or (res.get("backend") or "") == "ha_cli"
        ):
            try:
                with _get_fresh_session() as s:
                    srv = s.get(Server, server_id)
                    if srv and (srv.os_type or "").lower() != "haos":
                        srv.os_type = "haos"
                        s.add(srv)
                        s.commit()
            except Exception as e:
                logger.debug(f"haos auto-mark after patch: {e}")
        post_check: dict | None = None
        # Refresh cached OS update count BEFORE marking progress done so UI reload sees new badges
        if status == "success":
            try:
                os_patching._append_os_log(hostname, "[os] rechecking update counts (may take a minute)…")
                with _get_fresh_session() as s:
                    j = s.get(Job, job_id)
                    if j:
                        _merge_job_details(j, current="rechecking", log_line="Rechecking OS updates…")
                        s.add(j)
                        s.commit()
                # Reload detached server for recheck (same object is fine if attrs loaded)
                check = await run_in_threadpool(os_patching.check_os_updates, server)
                post_check = check if isinstance(check, dict) else None
                with _get_fresh_session() as s:
                    _apply_os_check_result(s, server_id, check)
                ready = check.get("actionable_count", check.get("updates_count"))
                phased = check.get("phased_count") or 0
                os_patching._append_os_log(
                    hostname,
                    f"[os] update count refreshed: {ready} ready"
                    + (f", {phased} phased" if phased else "")
                    + f", reboot_pending={check.get('reboot_pending')}",
                )
            except Exception as e:
                logger.debug(f"post-patch os update refresh: {e}")
                try:
                    os_patching._append_os_log(hostname, f"[os] recheck failed: {e}")
                except Exception:
                    pass
        # Mark progress done only after recheck so UI does not reload with stale counts
        try:
            os_patching.mark_os_patch_done(hostname, finished_ok=(status == "success"))
            os_patching._append_os_log(hostname, f"[os] all done — {status}")
        except Exception:
            pass
        # Persist summary + apt log tail (+ post-check counts) for the audit trail
        res = os_patching.attach_audit_fields(res, hostname, post_check=post_check)
        snippet = json.dumps(res)
        _finish(audit_id, job_id, status, snippet, hostname, "os_patch")
    except Exception as e:
        try:
            os_patching.mark_os_patch_done(hostname, finished_ok=False)
            os_patching._append_os_log(hostname, f"[os] ERROR: {e}")
        except Exception:
            pass
        fail_payload = os_patching.attach_audit_fields(
            {
                "server": hostname,
                "error": str(e),
                "summary": f"Failed: {str(e)[:120]}",
            },
            hostname,
        )
        _finish(audit_id, job_id, "failed", json.dumps(fail_payload), hostname, "os_patch")
    finally:
        # Keep final logs for UI polls (~90s); do not wipe immediately
        import asyncio
        async def _delayed_clear():
            await asyncio.sleep(90)
            try:
                os_patching.clear_os_patch_progress(hostname)
            except Exception:
                pass
        try:
            asyncio.create_task(_delayed_clear())
        except Exception:
            pass


def _stamp_web_worker(job_id: int) -> None:
    """Pytest BackgroundTasks path. Production Celery keeps the nodename."""
    from ..job_worker import WEB_WORKER_NAME, stamp_job_worker

    with _get_fresh_session() as s:
        job = s.get(Job, job_id)
        if job and stamp_job_worker(job, WEB_WORKER_NAME, overwrite=False):
            s.add(job)
            s.commit()


def _mark_housekeeping_running(job_id: int, *, current: str, log_line: str) -> None:
    """Commit running before the long call so a redelivery does not resume it."""
    with _get_fresh_session() as s:
        job = s.get(Job, job_id)
        if not job:
            return
        if job.status != "running":
            job.status = "running"
            if job.started_at is None:
                job.started_at = datetime.utcnow()
        _merge_job_details(job, current=current, log_line=log_line, done=False)
        s.add(job)
        s.commit()


def _herder_backup_flags(job: Job | None) -> tuple[bool, bool]:
    """Return (include_audit, config_only). Generic jobs stay config-only."""
    data: dict = {}
    if job and job.details:
        try:
            parsed = json.loads(job.details)
            if isinstance(parsed, dict):
                data = parsed
        except Exception:
            data = {}
    if "config_only" in data or "include_audit" in data:
        return bool(data.get("include_audit")), bool(data.get("config_only", True))
    return False, True


def _execute_retention(job_id: int, server_id: int, audit_id: int) -> None:
    server, hostname = _load_server_for_job(server_id)
    _mark_housekeeping_running(
        job_id, current="cleaning", log_line="Retention cleanup started…"
    )
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, "retention")
        return
    logger.debug(f"[JOB] Starting retention for {hostname}")
    try:
        with _get_fresh_session() as s:
            j = s.get(Job, job_id)
            if j:
                _merge_job_details(
                    j, current="cleaning", log_line=f"Cleaning old backups for {hostname}…"
                )
                s.add(j)
                s.commit()
        res = backup.run_retention(server)
        summary = (
            res
            if isinstance(res, str)
            else json.dumps(res)
            if isinstance(res, dict)
            else str(res)
        )
        with _get_fresh_session() as s:
            j = s.get(Job, job_id)
            if j:
                _merge_job_details(
                    j, current="finishing", log_line=f"Retention result: {str(summary)[:200]}"
                )
                s.add(j)
                s.commit()
        _finish(audit_id, job_id, "success", summary, hostname, "retention")
    except Exception as e:
        _finish(audit_id, job_id, "failed", str(e), hostname, "retention")


async def _run_retention_job(job_id: int, server_id: int, audit_id: int):
    _stamp_web_worker(job_id)
    await run_in_threadpool(_execute_retention, job_id, server_id, audit_id)


# A pending self-backup blocks the next one. 30 minutes is long enough for a
# worker to claim the row. After that the row is an outage, not a queue.
HERDER_BACKUP_PENDING_SEC = 30 * 60


def _latest_herder_archive_at() -> datetime | None:
    """Newest archive on disk. A purged job row does not erase that success."""
    try:
        rows = herder_backup.list_backups()
    except Exception:
        return None
    if not rows:
        return None
    from ..app_settings import parse_utc_datetime

    return parse_utc_datetime(rows[0].get("mtime"))


def _utc_naive(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def last_successful_herder_backup_at(session: Session) -> datetime | None:
    """Last finished self-backup, or the newest archive when the job row is gone."""
    when: datetime | None = None
    try:
        row = session.exec(
            select(Job)
            .where(Job.job_type == "herder_backup")
            .where(Job.status == "success")
            .order_by(Job.finished_at.desc())
        ).first()
    except Exception:
        row = None
    if row is not None:
        when = _utc_naive(row.finished_at or row.started_at)
    archive_at = _utc_naive(_latest_herder_archive_at())
    candidates = [item for item in (when, archive_at) if item is not None]
    return max(candidates) if candidates else None


def herder_backup_failure_body(session: Session, message: str) -> str:
    """Failure text plus the last success, or never. The time is not truncated away."""
    when = last_successful_herder_backup_at(session)
    if when is None:
        last = "never"
    else:
        from ..app_settings import format_datetime_in_app_tz

        last = format_datetime_in_app_tz(when) or "never"
        if last == "Never":
            last = "never"
    suffix = f" Last successful self-backup: {last}."
    detail = (message or "PiHerder self-backup failed").strip() or "PiHerder self-backup failed"
    room = 300 - len(suffix)
    if room < 1:
        return suffix.strip()[:300]
    return detail[:room].rstrip() + suffix


def _notify_herder_backup_failed(message: str, *, link_url: str = "/herder-backups") -> None:
    try:
        from ..notifications import upsert_notification

        with _get_fresh_session() as s:
            upsert_notification(
                s,
                fingerprint="herder_backup_failed",
                type="herder_backup_failed",
                title="PiHerder self-backup failed",
                body=herder_backup_failure_body(s, message),
                link_url=link_url or "/herder-backups",
                severity="critical",
            )
    except Exception:
        logger.debug("herder backup failure notification skipped", exc_info=True)


def _enqueue_herder_archive_copies(archive_path) -> None:
    """Offer the new archive to destinations that opted in.

    A copy failure is its own job. It does not fail the local self-backup,
    and this function does not delete the archive.
    """
    try:
        from ..backup_replicate import enqueue_after_herder_backup

        with _get_fresh_session() as session:
            enqueue_after_herder_backup(session, archive_path)
    except Exception:
        logger.warning("Self-backup copy was not queued", exc_info=True)


def _resolve_herder_backup_failed() -> None:
    try:
        from ..notifications import resolve_by_fingerprint

        with _get_fresh_session() as s:
            resolve_by_fingerprint(s, "herder_backup_failed")
    except Exception:
        logger.debug("herder backup resolve skipped", exc_info=True)


def _execute_herder_backup(job_id: int, audit_id: int) -> None:
    logger.debug("[JOB] Starting herder self-backup")
    hostname = "piherder"
    include_audit, config_only = False, True
    with _get_fresh_session() as s:
        job = s.get(Job, job_id)
        include_audit, config_only = _herder_backup_flags(job)
    _mark_housekeeping_running(
        job_id, current="archiving", log_line="PiHerder backup started…"
    )
    try:
        res = herder_backup.create_herder_backup(
            include_audit=include_audit, config_only=config_only
        )
        summary = json.dumps({"path": str(res)})
        _finish(audit_id, job_id, "success", summary, hostname, "herder_backup")
        _resolve_herder_backup_failed()
        _enqueue_herder_archive_copies(res)
    except Exception as e:
        _finish(audit_id, job_id, "failed", str(e), hostname, "herder_backup")
        _notify_herder_backup_failed(str(e))


async def _run_herder_backup_job(job_id: int, audit_id: int):
    _stamp_web_worker(job_id)
    await run_in_threadpool(_execute_herder_backup, job_id, audit_id)


def fail_housekeeping_from_signal(
    job_id: int, audit_id: int, job_type: str, message: str
) -> None:
    """Mark a housekeeping row failed when the worker dies outside the body."""
    _fail_housekeeping_open(job_id, audit_id, job_type, message)


def _fail_housekeeping_open(job_id: int, audit_id: int, job_type: str, message: str) -> None:
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        if not job or job.status not in ("pending", "running"):
            return
    hostname = "piherder" if job_type == "herder_backup" else ""
    if job_type == "retention":
        with _get_fresh_session() as session:
            job = session.get(Job, job_id)
            if job and job.server_id:
                server = session.get(Server, job.server_id)
                hostname = (server.hostname if server else "") or ""
    _finish(audit_id, job_id, "failed", message, hostname, job_type)


def handoff_housekeeping(
    *,
    job_id: int,
    server_id: int | None,
    audit_id: int,
    job_type: str,
    background_tasks=None,
    bg_fn=None,
    bg_args: tuple = (),
) -> None:
    """Send retention or herder_backup to the default queue.

    Under pytest, queue the existing async function and do not run it here.
    """
    from ..jobs_exclusive import exclusive_runs_inline

    if exclusive_runs_inline():
        if background_tasks is not None and bg_fn is not None:
            background_tasks.add_task(bg_fn, *bg_args)
            return
        raise RuntimeError(f"No in-process runner for {job_type}")
    if not HAS_CELERY or housekeeping_job_task is None:
        msg = "Celery worker required — start the celery-worker container"
        _fail_housekeeping_open(job_id, audit_id, job_type, msg)
        raise RuntimeError(msg)
    try:
        async_result = housekeeping_job_task.delay(
            job_id, int(server_id or 0), audit_id, job_type
        )
    except Exception as exc:
        msg = f"Failed to enqueue {job_type} to Celery"
        logger.error("[Jobs] %s: %s", msg, type(exc).__name__)
        _fail_housekeeping_open(job_id, audit_id, job_type, msg)
        raise RuntimeError(msg) from exc
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        if job:
            job.celery_task_id = async_result.id
            session.add(job)
            session.commit()
    logger.info(
        "[Jobs] Enqueued %s job #%s on the default Celery queue",
        job_type,
        job_id,
    )


def run_housekeeping_job(task, job_id: int, server_id: int, audit_id: int, job_type: str) -> dict:
    """Celery body. No host slot. A running redelivery fails and does not resume."""
    jt = job_type or ""
    try:
        with _get_fresh_session() as session:
            job = session.get(Job, job_id)
            if not job:
                return {"status": "skipped", "job_id": job_id}
            jt = job.job_type or jt
            if jt not in _HOUSEKEEPING_JOB_TYPES:
                return {"status": "skipped", "job_id": job_id, "reason": jt}
            if job.status == "cancelled":
                return {"status": "cancelled", "job_id": job_id}
            if job.status not in ("pending", "running"):
                return {"status": "skipped", "job_id": job_id, "reason": job.status}
            from ..job_worker import remember_celery_worker

            task_req = getattr(task, "request", None)
            task_id = getattr(task_req, "id", None)
            changed = False
            if task_id and not (job.celery_task_id or "").strip():
                job.celery_task_id = str(task_id)
                changed = True
            if remember_celery_worker(job, task_req):
                changed = True
            if changed:
                session.add(job)
                session.commit()
            already_running = job.status == "running"
            sid = int(job.server_id or 0)
        if already_running:
            _fail_housekeeping_open(
                job_id,
                audit_id,
                jt,
                "Worker restarted while this job was running. It was not resumed.",
            )
            return {"status": "failed", "job_id": job_id, "reason": "worker_restart"}
        if jt == "retention":
            _execute_retention(job_id, int(server_id or 0) or sid, audit_id)
        elif jt == "herder_backup":
            _execute_herder_backup(job_id, audit_id)
        return {"status": "ok", "job_id": job_id}
    except Exception as exc:
        logger.exception("housekeeping_job failed job=%s type=%s", job_id, jt)
        _fail_housekeeping_open(job_id, audit_id, jt, str(exc)[:800])
        return {"status": "error", "job_id": job_id}


def _open_herder_audit_id(session: Session, job_id: int) -> int:
    needle = f"Job #{job_id}"
    rows = session.exec(
        select(AuditLog)
        .where(AuditLog.action == "herder_backup")
        .where(AuditLog.status == "running")
        .order_by(AuditLog.id.desc())
    ).all()
    for row in rows:
        if needle in (row.details or ""):
            return int(row.id or 0)
    return 0


def expire_stale_pending_herder_backups(
    session: Session, *, now: datetime | None = None
) -> list[int]:
    """Fail a self-backup that is still pending after 30 minutes.

    A running archive is left alone. Each timed-out row raises the critical
    self-backup alert and stops blocking the next run.
    """
    moment = now or datetime.utcnow()
    rows = list(
        session.exec(
            select(Job)
            .where(Job.job_type == "herder_backup")
            .where(Job.status == "pending")
        ).all()
    )
    failed: list[int] = []
    for job in rows:
        created = job.created_at or moment
        age = (moment - created).total_seconds()
        if age < HERDER_BACKUP_PENDING_SEC:
            continue
        job_id = int(job.id or 0)
        minutes = max(1, int(age // 60))
        message = (
            f"PiHerder self-backup #{job_id} stayed pending for {minutes} minutes. "
            "No worker started it. The job was stopped so the next backup can run."
        )
        audit_id = _open_herder_audit_id(session, job_id)
        _fail_housekeeping_open(job_id, audit_id, "herder_backup", message)
        session.expire(job)
        session.refresh(job)
        _merge_job_details(job, error=message, current="failed")
        session.add(job)
        session.commit()
        _notify_herder_backup_failed(message, link_url=f"/jobs?highlight={job_id}")
        failed.append(job_id)
    return failed


def _active_herder_backup(session: Session) -> Job | None:
    """One PiHerder backup at a time. This is not a per-host exclusive slot."""
    return session.exec(
        select(Job)
        .where(Job.job_type == "herder_backup")
        .where(Job.status.in_(["pending", "running"]))
        .order_by(Job.created_at.desc())
    ).first()


def enqueue_herder_backup_job(
    session: Session,
    user_id: int | None,
    *,
    include_audit: bool,
    config_only: bool,
    background_tasks: BackgroundTasks | None = None,
) -> Job:
    """Queue a self-backup. server_id stays empty. A second call returns the active row."""
    expire_stale_pending_herder_backups(session)
    active = _active_herder_backup(session)
    if active:
        logger.info("[Jobs] PiHerder backup skip — job #%s already active", active.id)
        return active
    mode = "config_only" if config_only else "full"
    job, audit = _create_queued_job_with_audit(
        session,
        server_id=None,
        job_type="herder_backup",
        queue_message="PiHerder backup queued…",
        user_id=user_id,
        audit_details=f"Job #{{job_id}} started · {mode}",
        include_audit=bool(include_audit),
        config_only=bool(config_only),
    )
    handoff_housekeeping(
        job_id=job.id,
        server_id=0,
        audit_id=audit.id,
        job_type="herder_backup",
        background_tasks=background_tasks,
        bg_fn=_run_herder_backup_job,
        bg_args=(job.id, audit.id),
    )
    return job


# Limited pool so scheduled fleet checks queue rather than all SSH at once.
from concurrent.futures import ThreadPoolExecutor

_update_check_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="upd-check")
# Independent SSH per host — bulk Upgrade OS must not serialize the fleet
# behind one hung apt (Starlette BackgroundTasks on one request are sequential).
_patch_apply_pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="patch-apply")


def _parse_os_apply_steps(raw: str | None) -> list[str]:
    """Parse Server.os_apply_steps JSON; fall back to safe default."""
    default = ["update", "upgrade", "autoremove"]
    if not raw or not str(raw).strip():
        return default
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            steps = os_patching.normalize_os_patch_steps([str(x) for x in data])
            return steps or default
    except Exception:
        pass
    # comma-separated fallback
    parts = [p.strip() for p in str(raw).split(",") if p.strip()]
    steps = os_patching.normalize_os_patch_steps(parts)
    return steps or default


def _active_job_of_type(session: Session, server_id: int, job_type: str) -> Job | None:
    return session.exec(
        select(Job)
        .where(Job.server_id == server_id)
        .where(Job.job_type == job_type)
        .where(Job.status.in_(["pending", "running"]))
        .order_by(Job.created_at.desc())
    ).first()


def _other_active_job(
    session: Session, server_id: int, job_type: str, job_id: int
) -> Job | None:
    """Another pending or running row of this exclusive type on the host."""
    return session.exec(
        select(Job)
        .where(Job.server_id == server_id)
        .where(Job.job_type == job_type)
        .where(Job.id != int(job_id))
        .where(Job.status.in_(["pending", "running"]))
    ).first()


def _reboot_lane_blocker(session: Session, server_id: int, job_type: str) -> Job | None:
    """Cross-type hold for host reboot.

    A reboot waits for an OS patch, a container patch, or a backup. Those three
    also wait while a reboot is pending or running. Same-type exclusivity stays
    on the existing checks.
    """
    if job_type == "host_reboot":
        for jt in ("os_patch", "container_patch", "backup"):
            active = _active_job_of_type(session, server_id, jt)
            if active:
                return active
        return None
    if job_type in ("os_patch", "container_patch", "backup"):
        return _active_job_of_type(session, server_id, "host_reboot")
    return None


def enqueue_os_patch_apply(
    server_id: int,
    user_id: int | None = None,
    *,
    scheduled: bool = False,
    os_steps: list[str] | None = None,
) -> Job | None:
    """Create Job + AuditLog and run OS patch on the apply pool (scheduler-safe)."""
    with _get_fresh_session() as session:
        server = session.get(Server, server_id)
        if not server:
            return None
        if _active_job_of_type(session, server_id, "os_patch"):
            logger.info(f"[Jobs] OS apply skip — already active for server {server_id}")
            return None
        if _active_job_of_type(session, server_id, "host_reboot"):
            logger.info(f"[Jobs] OS apply skip — host reboot active for server {server_id}")
            return None
        steps = os_steps
        if steps is None:
            steps = _parse_os_apply_steps(getattr(server, "os_apply_steps", None))
        steps = os_patching.normalize_os_patch_steps(steps) or ["update", "upgrade", "autoremove"]
        label = "Scheduled OS patch" if scheduled else "OS patch"
        steps_s = ",".join(steps)
        audit_details = (
            f"Job #{{job_id}} started · scheduled · {steps_s}"
            if scheduled
            else f"Job #{{job_id}} started · {steps_s}"
        )
        job, audit = _create_queued_job_with_audit(
            session,
            server_id=server.id,
            job_type="os_patch",
            queue_message=f"{label} queued…",
            user_id=user_id,
            audit_details=audit_details,
            scheduled=scheduled,
            os_steps=steps,
        )
        jid, aid, sid, step_list = job.id, audit.id, server.id, list(steps)
    handoff_exclusive(
        job_id=jid,
        server_id=sid,
        audit_id=aid,
        job_type="os_patch",
        payload={"os_steps": step_list},
        pool=_patch_apply_pool,
        sync_fn=_execute_os_patch_sync,
        sync_args=(jid, sid, aid, step_list),
    )
    return job


def enqueue_container_patch_apply(
    server_id: int,
    user_id: int | None = None,
    *,
    scheduled: bool = False,
) -> Job | None:
    """Create Job + AuditLog and run container patch on the apply pool (scheduler-safe)."""
    with _get_fresh_session() as session:
        server = session.get(Server, server_id)
        if not server:
            return None
        if _active_job_of_type(session, server_id, "container_patch"):
            logger.info(f"[Jobs] Container apply skip — already active for server {server_id}")
            return None
        if _active_job_of_type(session, server_id, "host_reboot"):
            logger.info(
                f"[Jobs] Container apply skip — host reboot active for server {server_id}"
            )
            return None
        label = "Scheduled container patch" if scheduled else "Container patch"
        audit_details = (
            "Job #{job_id} started · scheduled" if scheduled else "Job #{job_id} started"
        )
        job, audit = _create_queued_job_with_audit(
            session,
            server_id=server.id,
            job_type="container_patch",
            queue_message=f"{label} queued…",
            user_id=user_id,
            audit_details=audit_details,
            scheduled=scheduled,
        )
        jid, aid, sid = job.id, audit.id, server.id
    handoff_exclusive(
        job_id=jid,
        server_id=sid,
        audit_id=aid,
        job_type="container_patch",
        pool=_patch_apply_pool,
        sync_fn=_execute_container_patch_sync,
        sync_args=(jid, sid, aid),
    )
    return job


def _execute_os_patch_sync(
    job_id: int, server_id: int, audit_id: int, os_steps: list[str] | None = None
) -> None:
    """Thread-pool entry for OS patch (mirrors async _run_os_patch_job without event loop)."""
    server, hostname = _load_server_for_job(server_id)
    with _get_fresh_session() as s:
        job = s.get(Job, job_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(job, current="patching", log_line="OS patch started…", done=False)
            s.add(job)
            s.commit()
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, "os_patch")
        return
    try:
        os_patching.init_os_patch_progress(hostname, "starting scheduled patch…")
    except Exception:
        pass
    try:
        res = os_patching.run_os_patch(server, selected_steps=os_steps)
        status = "success" if os_patching.os_patch_succeeded(res) else "failed"
        if isinstance(res, dict) and (
            res.get("auto_mark_haos")
            or (res.get("detected_os_type") or "").lower() == "haos"
            or (res.get("backend") or "") == "ha_cli"
        ):
            try:
                with _get_fresh_session() as s:
                    srv = s.get(Server, server_id)
                    if srv and (srv.os_type or "").lower() != "haos":
                        srv.os_type = "haos"
                        s.add(srv)
                        s.commit()
            except Exception as e:
                logger.debug(f"haos auto-mark after scheduled patch: {e}")
        post_check: dict | None = None
        if status == "success":
            try:
                os_patching._append_os_log(hostname, "[os] rechecking update counts…")
                with _get_fresh_session() as s:
                    j = s.get(Job, job_id)
                    if j:
                        _merge_job_details(j, current="rechecking", log_line="Rechecking OS updates…")
                        s.add(j)
                        s.commit()
                check = os_patching.check_os_updates(server)
                post_check = check if isinstance(check, dict) else None
                with _get_fresh_session() as s:
                    _apply_os_check_result(s, server_id, check)
            except Exception as e:
                logger.debug(f"post-patch os update refresh: {e}")
        try:
            os_patching.mark_os_patch_done(hostname, finished_ok=(status == "success"))
            os_patching._append_os_log(hostname, f"[os] all done — {status}")
        except Exception:
            pass
        res = os_patching.attach_audit_fields(res, hostname, post_check=post_check)
        _finish(audit_id, job_id, status, json.dumps(res), hostname, "os_patch")
    except Exception as e:
        try:
            os_patching.mark_os_patch_done(hostname, finished_ok=False)
            os_patching._append_os_log(hostname, f"[os] ERROR: {e}")
        except Exception:
            pass
        fail_payload = os_patching.attach_audit_fields(
            {"server": hostname, "error": str(e), "summary": f"Failed: {str(e)[:120]}"},
            hostname,
        )
        _finish(audit_id, job_id, "failed", json.dumps(fail_payload), hostname, "os_patch")


def _execute_container_patch_sync(job_id: int, server_id: int, audit_id: int) -> None:
    """Thread-pool entry for container patch (scheduler-safe)."""
    server, hostname = _load_server_for_job(server_id)
    with _get_fresh_session() as s:
        job = s.get(Job, job_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(job, current="starting", log_line="Container patch started…", done=False)
            s.add(job)
            s.commit()
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, "container_patch")
        return
    try:
        container_patching.init_container_patch_progress(hostname, "starting scheduled container patch…")
    except Exception:
        pass

    def _on_progress(current: str, msg: str):
        _flush_job_progress(job_id, current, msg, default_current="patching")

    try:
        res = container_patching.run_project_update(server, None, _on_progress)
        status = "success" if container_patching.container_patch_succeeded(res) else "failed"
        if status == "success":
            try:
                with _get_fresh_session() as s:
                    j = s.get(Job, job_id)
                    if j:
                        _merge_job_details(j, current="rechecking", log_line="Rechecking image updates…")
                        s.add(j)
                        s.commit()
                check = container_patching.check_all_projects_updates(server)
                with _get_fresh_session() as s:
                    _apply_container_check_result(s, server_id, check)
            except Exception as e:
                logger.debug(f"post-container-patch recheck: {e}")
            _prune_dangling_images_after_update(server, job_id)
        try:
            container_patching.mark_container_patch_done(hostname, finished_ok=(status == "success"))
            container_patching.append_container_log(hostname, f"[containers] all done — {status}")
        except Exception:
            pass
        if isinstance(res, dict) and not res.get("summary"):
            res["summary"] = container_patching.summarize_container_patch(res)
        snippet = json.dumps(res) if isinstance(res, dict) else str(res)
        _finish(audit_id, job_id, status, snippet, hostname, "container_patch")
    except Exception as e:
        try:
            container_patching.mark_container_patch_done(hostname, finished_ok=False)
            container_patching.append_container_log(hostname, f"[containers] ERROR: {e}")
        except Exception:
            pass
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps({"error": str(e), "summary": f"Failed: {str(e)[:120]}"}),
            hostname,
            "container_patch",
        )


def enqueue_os_update_check(server_id: int, user_id: int | None = None) -> Job | None:
    """Create pending Job + AuditLog, run SSH check on a worker thread (queued).

    Returns the existing active job if an OS check is already pending/running
    (does not start a second concurrent check on the same host).
    """
    with _get_fresh_session() as session:
        server = session.get(Server, server_id)
        if not server:
            return None
        active = _active_job_of_type(session, server_id, "os_update_check")
        if active:
            logger.info(
                f"[Jobs] OS check skip — job #{active.id} already active for server {server_id}"
            )
            return active
        job, audit = _create_queued_job_with_audit(
            session,
            server_id=server.id,
            job_type="os_update_check",
            queue_message="OS update check queued…",
            user_id=user_id,
            audit_details="Job #{job_id} queued",
        )
        jid, aid, sid = job.id, audit.id, server.id
    handoff_exclusive(
        job_id=jid,
        server_id=sid,
        audit_id=aid,
        job_type="os_update_check",
        pool=_update_check_pool,
        sync_fn=_execute_os_update_check,
        sync_args=(jid, sid, aid),
    )
    return job


def enqueue_container_update_check(
    server_id: int,
    user_id: int | None = None,
    *,
    details_extra: dict | None = None,
) -> Job | None:
    """Create pending Job + AuditLog, run fleet image check on a worker thread (queued).

    Returns the existing active job if a container check is already pending/running
    (does not start a second concurrent check on the same host).
    """
    with _get_fresh_session() as session:
        server = session.get(Server, server_id)
        if not server:
            return None
        active = _active_job_of_type(session, server_id, "container_update_check")
        if active:
            logger.info(
                f"[Jobs] Container check skip — job #{active.id} already active "
                f"for server {server_id}"
            )
            return active
        job, audit = _create_queued_job_with_audit(
            session,
            server_id=server.id,
            job_type="container_update_check",
            queue_message="Container update check queued…",
            user_id=user_id,
            audit_details="Job #{job_id} queued",
            **(details_extra or {}),
        )
        jid, aid, sid = job.id, audit.id, server.id
    handoff_exclusive(
        job_id=jid,
        server_id=sid,
        audit_id=aid,
        job_type="container_update_check",
        pool=_update_check_pool,
        sync_fn=_execute_container_update_check,
        sync_args=(jid, sid, aid),
    )
    return job


def run_os_update_check_now(session: Session, server: Server, user_id: int | None = None) -> Job:
    """Scheduler-friendly: enqueue and return pending job (does not block SSH)."""
    job = enqueue_os_update_check(server.id, user_id=user_id)
    if not job:
        raise RuntimeError(f"Could not enqueue OS check for server {server.id}")
    # Refresh from caller's session if same engine
    return session.get(Job, job.id) or job


def run_container_update_check_now(session: Session, server: Server, user_id: int | None = None) -> Job:
    """Scheduler-friendly: enqueue and return pending job (does not block SSH)."""
    job = enqueue_container_update_check(server.id, user_id=user_id)
    if not job:
        raise RuntimeError(f"Could not enqueue container check for server {server.id}")
    return session.get(Job, job.id) or job


def _execute_os_update_check(job_id: int, server_id: int, audit_id: int) -> None:
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        server = session.get(Server, server_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(
                job,
                current="checking",
                log_lines=["OS update check started…", "Refreshing apt lists & simulating upgrade…"],
                done=False,
            )
            session.add(job)
            session.commit()
        if not server:
            _finish(audit_id, job_id, "failed", "Server not found", "", "os_update_check")
            return
        hostname = server.hostname
        try:
            res = os_patching.check_os_updates(server)
            _apply_os_check_result(session, server.id, res)
            status = "failed" if res.get("error") and res.get("updates_count") is None else "success"
            _finish(audit_id, job_id, status, json.dumps(res), hostname, "os_update_check")
        except Exception as e:
            _finish(audit_id, job_id, "failed", str(e), hostname, "os_update_check")


def _execute_host_reboot(job_id: int, server_id: int, audit_id: int) -> None:
    """SSH a deferred reboot. Connection drop after accept is success."""
    from .. import ssh as ssh_service
    from ..host_reboot import send_deferred_reboot

    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        server = session.get(Server, server_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(
                job,
                current="rebooting",
                log_lines=["Host reboot started…"],
                done=False,
            )
            session.add(job)
            session.commit()
        if not server:
            _finish(audit_id, job_id, "failed", "Server not found", "", "host_reboot")
            return
        hostname = server.hostname or ""
        success = False
        details = "Reboot command failed to send"
        client = None
        try:
            client = ssh_service.get_ssh_client(server)
            success, details = send_deferred_reboot(client)
        except Exception as exc:
            details = f"Reboot command failed to send: {exc}"
        finally:
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass
        if success:
            server.reboot_pending = False
            session.add(server)
            try:
                from .. import notifications as notif_svc

                notif_svc.resolve_by_fingerprint(
                    session, f"reboot_pending:server:{server_id}"
                )
            except Exception:
                pass
            session.commit()
            _finish(audit_id, job_id, "success", details, hostname, "host_reboot")
            return
        _finish(audit_id, job_id, "failed", details, hostname, "host_reboot")


async def _run_host_reboot_job(job_id: int, server_id: int, audit_id: int):
    await run_in_threadpool(_execute_host_reboot, job_id, server_id, audit_id)


def _stamp_volume_prune_audit(audit_id: int, output: str) -> None:
    """Page job: the docker_prune audit row stores the same volume fields as the API."""
    from ..docker_management import volume_prune_audit_details

    payload = volume_prune_audit_details("ui", output)
    with _get_fresh_session() as session:
        audit = session.get(AuditLog, audit_id)
        if audit is None:
            return
        audit.details = json.dumps(payload)
        session.add(audit)
        session.commit()


def _execute_docker_prune(
    job_id: int, server_id: int, audit_id: int, prune_type: str = ""
) -> None:
    from ..docker_management import prune_unused

    kind = (prune_type or "both").strip().lower() or "both"
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        server = session.get(Server, server_id)
        if job and job.details:
            try:
                saved = json.loads(job.details or "{}")
                if isinstance(saved, dict) and saved.get("prune_type"):
                    kind = str(saved["prune_type"]).strip().lower() or kind
            except Exception:
                pass
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(
                job,
                current="pruning",
                prune_type=kind,
                log_lines=[f"Docker prune ({kind}) started…"],
                done=False,
            )
            session.add(job)
            session.commit()
        if not server:
            _finish(audit_id, job_id, "failed", "Server not found", "", "docker_prune")
            return
        hostname = server.hostname or ""
        try:
            res = prune_unused(server, prune_type=kind)
        except Exception as exc:
            _finish(audit_id, job_id, "failed", f"{kind}: {exc}", hostname, "docker_prune")
            return
        output = str(res.get("output") or "").strip() or "Nothing to prune."
        message = f"{kind}: {output}"
        status = "success" if res.get("success") else "failed"
        _finish(audit_id, job_id, status, message, hostname, "docker_prune")
        if kind == "volumes":
            _stamp_volume_prune_audit(audit_id, output)


async def _run_docker_prune_job(
    job_id: int, server_id: int, audit_id: int, prune_type: str = "both"
):
    await run_in_threadpool(
        _execute_docker_prune, job_id, server_id, audit_id, prune_type
    )


def _execute_host_bootstrap(
    job_id: int,
    server_id: int,
    audit_id: int,
    payload: dict | None = None,
) -> None:
    """Install missing host tools. Decrypt the sudo password here and do not log it."""
    from ...security import encryption as encmod
    from .. import ssh_onboarding

    body = dict(payload or {})
    confirm = bool(body.get("confirm_docker_bootstrap"))
    boot_user = str(body.get("bootstrap_username") or "").strip()
    enc_pw = str(body.get("sudo_password_encrypted") or "")
    password = ""
    if enc_pw:
        try:
            password = encmod.decrypt_str(enc_pw) or ""
        except Exception:
            password = ""
    server, hostname = _load_server_for_job(server_id)
    fleet = (getattr(server, "ssh_username", None) or "") if server else ""
    ssh_user = boot_user or fleet
    host_name = (getattr(server, "name", None) or hostname or "host") if server else "host"
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(
                job,
                current="bootstrapping",
                bootstrap_username=ssh_user,
                confirm_docker_bootstrap=confirm,
                log_line=(
                    f"Bootstrapping missing host tools on {host_name} "
                    f"(SSH user: {ssh_user}, fleet user: {fleet})…"
                ),
                done=False,
            )
            session.add(job)
            session.commit()
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, "host_bootstrap")
        return

    def _safe(text: str) -> str:
        cleaned = ssh_onboarding._redact_secret(text or "", password)
        if enc_pw:
            cleaned = cleaned.replace(enc_pw, "")
        return cleaned

    with _get_fresh_session() as session:
        live = session.get(Server, server_id)
        if not live:
            _finish(audit_id, job_id, "failed", "Server not found", hostname, "host_bootstrap")
            return
        try:
            result = ssh_onboarding.run_host_bootstrap(
                live,
                session,
                confirm_docker_bootstrap=confirm,
                sudo_password=password or None,
                bootstrap_username=boot_user or None,
            )
        except Exception as exc:
            _finish(
                audit_id,
                job_id,
                "failed",
                _safe(str(exc))[:800],
                hostname,
                "host_bootstrap",
            )
            return
        raw = dict(result.details or {})
        for secret_key in ("sudo_password", "sudo_password_encrypted"):
            raw.pop(secret_key, None)
        summary = {
            "ok": bool(result.ok),
            "message": _safe(result.message or "")[:500],
            "os_id": raw.get("os_id") or "",
            "codename": raw.get("codename") or "",
            "features": list(raw.get("features") or []),
            "bootstrap_username": raw.get("bootstrap_username") or ssh_user,
        }
    feats = ", ".join(str(item) for item in summary["features"]) or "none"
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        if job and job.status in ("pending", "running"):
            _merge_job_details(
                job,
                log_line=(
                    f"OS {summary['os_id']} {summary['codename']}. "
                    f"Features: {feats}. SSH user: {summary['bootstrap_username']}. "
                    f"{summary['message']}"
                )[:400],
                done=False,
            )
            session.add(job)
            session.commit()
    _finish(
        audit_id,
        job_id,
        "success" if result.ok else "failed",
        json.dumps(summary),
        hostname,
        "host_bootstrap",
    )


async def _run_host_bootstrap_job(
    job_id: int,
    server_id: int,
    audit_id: int,
    payload: dict | None = None,
):
    await run_in_threadpool(
        _execute_host_bootstrap, job_id, server_id, audit_id, payload
    )


def _execute_container_update_check(job_id: int, server_id: int, audit_id: int) -> None:
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        server = session.get(Server, server_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(
                job,
                current="checking",
                log_lines=["Container image check started…", "Scanning compose projects…"],
                done=False,
            )
            session.add(job)
            session.commit()
        if not server:
            _finish(audit_id, job_id, "failed", "Server not found", "", "container_update_check")
            return
        hostname = server.hostname
        try:
            res = container_patching.check_all_projects_updates(server)
            _apply_container_check_result(session, server.id, res)
            _finish(audit_id, job_id, "success", json.dumps(res), hostname, "container_update_check")
        except Exception as e:
            _finish(audit_id, job_id, "failed", str(e), hostname, "container_update_check")


def _apply_os_check_result(session: Session, server_id: int, res: dict) -> None:
    server = session.get(Server, server_id)
    if not server:
        return
    server.last_os_check_at = datetime.utcnow()
    if res.get("supported", True) and res.get("updates_count") is not None:
        # updates_count is actionable only (excludes Ubuntu phased-only packages)
        server.os_updates_count = int(res.get("updates_count") or 0)
    server.reboot_pending = bool(res.get("reboot_pending"))
    sample = res.get("packages_sample") or []
    phased_sample = res.get("phased_sample") or []
    # Auto-mark HAOS when SSH fingerprint / ha CLI path detected
    if res.get("auto_mark_haos") or (res.get("detected_os_type") or "").lower() == "haos":
        if (server.os_type or "").lower() != "haos":
            server.os_type = "haos"
    summary_payload = {
        "packages_sample": sample[:15],
        "phased_sample": phased_sample[:15],
        "actionable_count": res.get("actionable_count", res.get("updates_count")),
        "phased_count": res.get("phased_count") or 0,
        "total_upgradable": res.get("total_upgradable"),
        "error": res.get("error"),
        "backend": res.get("backend") or "apt",
    }
    if res.get("ha"):
        summary_payload["ha"] = res.get("ha")
    if res.get("identity"):
        summary_payload["identity"] = res.get("identity")
    server.os_updates_summary = json.dumps(summary_payload)
    session.add(server)
    session.commit()
    try:
        from ..notifications import notify_os_updates
        notify_os_updates(
            session,
            server_id=server.id,
            server_name=server.name,
            updates_count=server.os_updates_count or 0,
            reboot_pending=server.reboot_pending,
            phased_count=int(res.get("phased_count") or 0),
        )
    except Exception as e:
        logger.debug(f"notify_os_updates: {e}")


def _apply_container_check_result(session: Session, server_id: int, res: dict) -> None:
    server = session.get(Server, server_id)
    if not server:
        return
    projects = res.get("projects_with_updates") or []
    server.last_container_check_at = datetime.utcnow()
    server.container_updates_count = len(projects)
    server.container_updates_summary = json.dumps({
        "projects": projects,
        "project_details": res.get("project_details") or {},
        "failed": res.get("failed") or [],
        "checked": res.get("projects_checked") or [],
    })
    session.add(server)
    session.commit()
    try:
        from ..notifications import notify_container_updates
        notify_container_updates(
            session,
            server_id=server.id,
            server_name=server.name,
            projects=projects,
        )
    except Exception as e:
        logger.debug(f"notify_container_updates: {e}")


def _execute_host_facts(job_id: int, server_id: int, audit_id: int) -> None:
    _mark_housekeeping_running(
        job_id, current="refreshing", log_line="Host facts refresh started…"
    )
    server, hostname = _load_server_for_job(server_id)
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, "host_facts")
        return
    try:
        from .. import host_facts as facts_svc

        res = facts_svc.refresh_server_facts(server_id, force=True)
        status = "failed" if res.get("error") and res.get("status") == "error" else "success"
        _finish(
            audit_id,
            job_id,
            status,
            json.dumps(res, default=str)[:4000],
            hostname,
            "host_facts",
        )
    except Exception as e:
        _finish(audit_id, job_id, "failed", str(e), hostname, "host_facts")


async def _run_host_facts_job(job_id: int, server_id: int, audit_id: int):
    _stamp_web_worker(job_id)
    await run_in_threadpool(_execute_host_facts, job_id, server_id, audit_id)


async def _run_os_update_check_job(job_id: int, server_id: int, audit_id: int):
    server, hostname = _load_server_for_job(server_id)
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, "os_update_check")
        return
    try:
        res = await run_in_threadpool(os_patching.check_os_updates, server)
        with _get_fresh_session() as s:
            _apply_os_check_result(s, server_id, res)
        status = "failed" if res.get("error") and res.get("updates_count") is None else "success"
        _finish(audit_id, job_id, status, json.dumps(res), hostname, "os_update_check")
    except Exception as e:
        _finish(audit_id, job_id, "failed", str(e), hostname, "os_update_check")


async def _run_container_update_check_job(job_id: int, server_id: int, audit_id: int):
    server, hostname = _load_server_for_job(server_id)
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, "container_update_check")
        return
    try:
        res = await run_in_threadpool(container_patching.check_all_projects_updates, server)
        with _get_fresh_session() as s:
            _apply_container_check_result(s, server_id, res)
        _finish(audit_id, job_id, "success", json.dumps(res), hostname, "container_update_check")
    except Exception as e:
        _finish(audit_id, job_id, "failed", str(e), hostname, "container_update_check")


# ---------- B07: per-stack Docker check / deploy as Jobs + live log ----------


def _project_basename(project_path: str) -> str:
    import os

    return os.path.basename((project_path or "").rstrip("/")) or (project_path or "project")


def _active_docker_stack_job(
    session: Session, server_id: int, job_type: str, project_path: str
) -> Job | None:
    """Find active stack job for same host + project path (or any if path empty)."""
    want = (project_path or "").strip()
    want_base = _project_basename(want) if want else ""
    rows = session.exec(
        select(Job)
        .where(Job.server_id == server_id)
        .where(Job.job_type == job_type)
        .where(Job.status.in_(["pending", "running"]))
        .order_by(Job.created_at.desc())
    ).all()
    for job in rows:
        if not want:
            return job
        try:
            data = json.loads(job.details or "{}")
        except Exception:
            data = {}
        path = (data.get("project_path") or data.get("source_filter") or "").strip()
        if path == want or _project_basename(path) == want_base:
            return job
    return None


def enqueue_docker_stack_check(
    server_id: int,
    project_path: str,
    user_id: int | None = None,
    *,
    background_tasks: BackgroundTasks | None = None,
) -> Job:
    """Queue a per-project compose image check (B07).

    Raises JobAlreadyActive if a stack check is already pending/running on this host.
    """
    path = (project_path or "").strip()
    if not path:
        raise ValueError("project_path required")
    with _get_fresh_session() as session:
        server = session.get(Server, server_id)
        if not server:
            raise ValueError("server not found")
        active = _active_docker_stack_job(session, server_id, "docker_stack_check", path)
        if not active:
            active = _active_job_of_type(session, server_id, "docker_stack_check")
        if active:
            logger.info(
                f"[Jobs] docker_stack_check skip — job #{active.id} already active "
                f"for server {server_id}"
            )
            session.expunge(active)
            raise JobAlreadyActive(active)
        proj = _project_basename(path)
        job, audit = _create_queued_job_with_audit(
            session,
            server_id=server.id,
            job_type="docker_stack_check",
            queue_message=f"Stack check queued for {proj}…",
            user_id=user_id,
            audit_details=f"Job #{{job_id}} · check {proj}",
            project_path=path,
            project=proj,
        )
        jid, aid, sid = job.id, audit.id, server.id
    handoff_exclusive(
        job_id=jid,
        server_id=sid,
        audit_id=aid,
        job_type="docker_stack_check",
        payload={"project_path": path},
        background_tasks=background_tasks,
        bg_fn=_run_docker_stack_check_job,
        bg_args=(jid, sid, aid, path),
        pool=_update_check_pool,
        sync_fn=_execute_docker_stack_check,
        sync_args=(jid, sid, aid, path),
    )
    with _get_fresh_session() as session:
        job = session.get(Job, jid)
        if job:
            session.expunge(job)
        return job


def enqueue_docker_stack_deploy(
    server_id: int,
    project_path: str,
    *,
    pull: bool = True,
    compose_files: list[str] | None = None,
    user_id: int | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> Job:
    """Queue a per-project compose deploy (pull + up) as a Job (B07).

    ``compose_files`` — optional basenames for set-scoped deploy (same project).
    Raises JobAlreadyActive if a stack deploy is already pending/running on this host.
    """
    path = (project_path or "").strip()
    if not path:
        raise ValueError("project_path required")
    files = [str(f).strip() for f in (compose_files or []) if str(f).strip()]
    with _get_fresh_session() as session:
        server = session.get(Server, server_id)
        if not server:
            raise ValueError("server not found")
        active = _active_docker_stack_job(session, server_id, "docker_stack_deploy", path)
        if not active:
            active = _active_stack_mutating_job(session, server_id)
        if active:
            logger.info(
                f"[Jobs] docker_stack_deploy skip — job #{active.id} already active "
                f"for server {server_id}"
            )
            session.expunge(active)
            raise JobAlreadyActive(active)
        proj = _project_basename(path)
        set_note = f" · -f {','.join(files)}" if files else ""
        job, audit = _create_queued_job_with_audit(
            session,
            server_id=server.id,
            job_type="docker_stack_deploy",
            queue_message=f"Stack deploy queued for {proj}{set_note}…",
            user_id=user_id,
            audit_details=f"Job #{{job_id}} · deploy {proj}{set_note}",
            project_path=path,
            project=proj,
            pull=bool(pull),
            compose_files=files,
        )
        jid, aid, sid = job.id, audit.id, server.id
        do_pull = bool(pull)
        file_list = list(files)
    handoff_exclusive(
        job_id=jid,
        server_id=sid,
        audit_id=aid,
        job_type="docker_stack_deploy",
        payload={"project_path": path, "pull": do_pull, "compose_files": file_list},
        background_tasks=background_tasks,
        bg_fn=_run_docker_stack_deploy_job,
        bg_args=(jid, sid, aid, path, do_pull, file_list),
        pool=_update_check_pool,
        sync_fn=_execute_docker_stack_deploy,
        sync_args=(jid, sid, aid, path, do_pull, file_list),
    )
    with _get_fresh_session() as session:
        job = session.get(Job, jid)
        if job:
            session.expunge(job)
        return job


def _append_output_log_lines(job_id: int, current: str, output: str, *, prefix: str = "") -> None:
    """Split command output into a few progress log lines for JobHold."""
    text = (output or "").strip()
    if not text:
        return
    lines = [ln for ln in text.splitlines() if ln.strip()][-20:]
    for ln in lines:
        msg = f"{prefix}{ln}" if prefix else ln
        _flush_job_progress(job_id, current, msg[:300], default_current=current)


def _apply_single_project_check_result(
    session: Session, server_id: int, project_path: str, result: dict
) -> None:
    """Merge one-project check into Server.container_updates_summary (same as old route)."""
    import os

    server = session.get(Server, server_id)
    if not server:
        return
    proj_name = os.path.basename((project_path or "").rstrip("/")) or project_path
    summary: dict = {}
    if server.container_updates_summary:
        try:
            summary = json.loads(server.container_updates_summary) or {}
        except Exception:
            summary = {}
    projects = list(summary.get("projects") or [])
    details = dict(summary.get("project_details") or {})
    if result.get("has_updates"):
        if proj_name not in projects:
            projects.append(proj_name)
        details[proj_name] = {"images": list(result.get("updated_images") or [])}
    else:
        projects = [p for p in projects if p != proj_name]
        details.pop(proj_name, None)
    server.container_updates_summary = json.dumps(
        {
            "projects": projects,
            "project_details": details,
            "failed": summary.get("failed") or [],
            "checked": summary.get("checked") or [],
        }
    )
    server.container_updates_count = len(projects)
    server.last_container_check_at = datetime.utcnow()
    session.add(server)
    session.commit()
    try:
        from ..notifications import notify_container_updates

        notify_container_updates(
            session,
            server_id=server.id,
            server_name=server.name or proj_name,
            projects=projects,
        )
    except Exception as e:
        logger.debug(f"notify_container_updates after stack check: {e}")


def _apply_single_project_deploy_result(
    session: Session, server_id: int, project_path: str, ok: bool
) -> None:
    """Clear pending update badge for this stack after successful deploy."""
    if not ok:
        return
    import os

    server = session.get(Server, server_id)
    if not server:
        return
    proj_name = os.path.basename((project_path or "").rstrip("/")) or project_path
    summary: dict = {}
    if server.container_updates_summary:
        try:
            summary = json.loads(server.container_updates_summary) or {}
        except Exception:
            summary = {}
    remaining = [
        p
        for p in (summary.get("projects") or [])
        if str(p).strip() and str(p).strip() != str(proj_name).strip()
    ]
    details = dict(summary.get("project_details") or {})
    details.pop(proj_name, None)
    for k in list(details.keys()):
        if str(k).strip() == str(proj_name).strip() or os.path.basename(
            str(k).rstrip("/")
        ) == str(proj_name).strip():
            details.pop(k, None)
    server.container_updates_summary = json.dumps(
        {
            "projects": remaining,
            "project_details": details,
            "failed": summary.get("failed") or [],
            "checked": summary.get("checked") or [],
        }
    )
    server.container_updates_count = len(remaining)
    session.add(server)
    session.commit()
    try:
        from ..notifications import notify_container_updates

        notify_container_updates(
            session,
            server_id=server.id,
            server_name=server.name or proj_name,
            projects=remaining,
        )
    except Exception as e:
        logger.debug(f"notify_container_updates after stack deploy: {e}")


def _execute_docker_stack_check(
    job_id: int, server_id: int, audit_id: int, project_path: str
) -> None:
    from .. import docker_management as docker_svc

    server, hostname = _load_server_for_job(server_id)
    path = (project_path or "").strip()
    proj = _project_basename(path)
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(
                job,
                current="checking",
                log_line=f"Checking registry images for {proj}…",
                done=False,
            )
            session.add(job)
            session.commit()
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, "docker_stack_check")
        return
    try:
        _flush_job_progress(
            job_id, "pulling", f"docker compose pull in {path}…", default_current="checking"
        )
        result = docker_svc.check_compose_updates(server, path)
        pull_out = result.get("pull_output") or ""
        _append_output_log_lines(job_id, "checking", pull_out)
        with _get_fresh_session() as s:
            _apply_single_project_check_result(s, server_id, path, result)
        payload = {
            "project": proj,
            "project_path": path,
            "has_updates": bool(result.get("has_updates")),
            "updated_images": list(result.get("updated_images") or []),
            "success": bool(result.get("success")),
            "pull_output": (pull_out or "")[:800],
        }
        status = "success" if result.get("success") or result.get("has_updates") else "failed"
        if result.get("has_updates"):
            _flush_job_progress(
                job_id,
                "updates",
                f"Updates: {', '.join(payload['updated_images'][:8]) or 'yes'}",
                default_current="checking",
            )
        else:
            _flush_job_progress(
                job_id, "ok", "No newer registry images", default_current="checking"
            )
        _finish(audit_id, job_id, status, json.dumps(payload), hostname, "docker_stack_check")
    except Exception as e:
        logger.exception("docker_stack_check failed")
        _finish(audit_id, job_id, "failed", str(e), hostname, "docker_stack_check")


def _execute_docker_stack_deploy(
    job_id: int,
    server_id: int,
    audit_id: int,
    project_path: str,
    pull: bool = True,
    compose_files: list[str] | None = None,
) -> None:
    from .. import docker_management as docker_svc

    server, hostname = _load_server_for_job(server_id)
    path = (project_path or "").strip()
    proj = _project_basename(path)
    files = [str(f).strip() for f in (compose_files or []) if str(f).strip()]
    set_note = f" -f {','.join(files)}" if files else ""
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(
                job,
                current="deploying",
                log_line=f"Deploying {proj}{set_note} (pull={pull})…",
                done=False,
            )
            session.add(job)
            session.commit()
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, "docker_stack_deploy")
        return
    try:
        if pull:
            _flush_job_progress(
                job_id, "pulling", f"docker compose{set_note} pull…", default_current="deploying"
            )
        _flush_job_progress(
            job_id, "up", f"docker compose{set_note} up -d…", default_current="deploying"
        )
        result = (
            docker_svc.redeploy_project(
                server, path, pull=pull, compose_files=files or None
            )
            or {}
        )
        _append_output_log_lines(job_id, "deploying", result.get("output") or "")
        ok = bool(result.get("success"))
        with _get_fresh_session() as s:
            _apply_single_project_deploy_result(s, server_id, path, ok)
        payload = {
            "project": proj,
            "project_path": path,
            "pull": pull,
            "compose_files": files,
            "success": ok,
            "pull_status": result.get("pull_status"),
            "up_status": result.get("up_status"),
            "error": result.get("error"),
            "output": (result.get("output") or "")[:1500],
        }
        status = "success" if ok else "failed"
        _finish(audit_id, job_id, status, json.dumps(payload), hostname, "docker_stack_deploy")
    except Exception as e:
        logger.exception("docker_stack_deploy failed")
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps({"project": proj, "project_path": path, "error": str(e)}),
            hostname,
            "docker_stack_deploy",
        )


async def _run_docker_stack_check_job(
    job_id: int, server_id: int, audit_id: int, project_path: str
):
    await run_in_threadpool(
        _execute_docker_stack_check, job_id, server_id, audit_id, project_path
    )


async def _run_docker_stack_deploy_job(
    job_id: int,
    server_id: int,
    audit_id: int,
    project_path: str,
    pull: bool = True,
    compose_files: list[str] | None = None,
):
    await run_in_threadpool(
        _execute_docker_stack_deploy,
        job_id,
        server_id,
        audit_id,
        project_path,
        pull,
        compose_files,
    )


def enqueue_docker_stack_lifecycle(
    server_id: int,
    project_path: str,
    action: str,
    *,
    user_id: int | None = None,
    background_tasks: BackgroundTasks | None = None,
    remove_volumes: bool = False,
) -> Job:
    """Queue compose stop / start / restart / down for a whole project (H2.75 P1).

    Raises JobAlreadyActive if another stack mutation is pending/running on this host.
    ``remove_volumes`` is only used for ``down`` (``docker compose down -v``).
    """
    act = (action or "").strip().lower()
    if act not in _STACK_LIFECYCLE_ACTIONS:
        raise ValueError(f"invalid lifecycle action: {action!r}")
    path = (project_path or "").strip()
    if not path:
        raise ValueError("project_path required")
    drop_vols = bool(remove_volumes) and act == "down"
    job_type = f"docker_stack_{act}"
    with _get_fresh_session() as session:
        server = session.get(Server, server_id)
        if not server:
            raise ValueError("server not found")
        active = _active_docker_stack_job(session, server_id, job_type, path)
        if not active:
            active = _active_stack_mutating_job(session, server_id)
        if active:
            logger.info(
                f"[Jobs] {job_type} skip — job #{active.id} already active "
                f"for server {server_id}"
            )
            session.expunge(active)
            raise JobAlreadyActive(active)
        proj = _project_basename(path)
        act_label = "down -v" if drop_vols else act
        job, audit = _create_queued_job_with_audit(
            session,
            server_id=server.id,
            job_type=job_type,
            queue_message=f"Stack {act_label} queued for {proj}…",
            user_id=user_id,
            audit_details=f"Job #{{job_id}} · {act_label} · {proj}",
            project_path=path,
            project=proj,
            action=act_label,
            remove_volumes=drop_vols,
        )
        jid, aid, sid = job.id, audit.id, server.id
    handoff_exclusive(
        job_id=jid,
        server_id=sid,
        audit_id=aid,
        job_type=job_type,
        payload={"project_path": path, "action": act},
        background_tasks=background_tasks,
        bg_fn=_run_docker_stack_lifecycle_job,
        bg_args=(jid, sid, aid, path, act),
        pool=_update_check_pool,
        sync_fn=_execute_docker_stack_lifecycle,
        sync_args=(jid, sid, aid, path, act),
    )
    with _get_fresh_session() as session:
        job = session.get(Job, jid)
        if job:
            session.expunge(job)
        return job


def enqueue_docker_stack_remove(
    server_id: int,
    project_path: str,
    *,
    user_id: int | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> Job:
    """Queue ``compose down -v`` + delete jailed project dir.

    Raises JobAlreadyActive if another stack mutation is pending/running.
    """
    path = (project_path or "").strip()
    if not path:
        raise ValueError("project_path required")
    job_type = "docker_stack_remove"
    with _get_fresh_session() as session:
        server = session.get(Server, server_id)
        if not server:
            raise ValueError("server not found")
        from ..service_migrate.leftover import LeftoverError, assert_wipe_allowed

        try:
            assert_wipe_allowed(session, server, path)
        except LeftoverError as e:
            raise ValueError(str(e)) from e
        active = _active_docker_stack_job(session, server_id, job_type, path)
        if not active:
            active = _active_stack_mutating_job(session, server_id)
        if active:
            logger.info(
                f"[Jobs] {job_type} skip — job #{active.id} already active "
                f"for server {server_id}"
            )
            session.expunge(active)
            raise JobAlreadyActive(active)
        proj = _project_basename(path)
        job, audit = _create_queued_job_with_audit(
            session,
            server_id=server.id,
            job_type=job_type,
            queue_message=f"Delete project queued for {proj}…",
            user_id=user_id,
            audit_details=f"Job #{{job_id}} · delete project · {proj}",
            project_path=path,
            project=proj,
            action="remove",
        )
        jid, aid, sid = job.id, audit.id, server.id
    handoff_exclusive(
        job_id=jid,
        server_id=sid,
        audit_id=aid,
        job_type=job_type,
        payload={"project_path": path},
        background_tasks=background_tasks,
        bg_fn=_run_docker_stack_remove_job,
        bg_args=(jid, sid, aid, path),
        pool=_update_check_pool,
        sync_fn=_execute_docker_stack_remove,
        sync_args=(jid, sid, aid, path),
    )
    with _get_fresh_session() as session:
        job = session.get(Job, jid)
        if job:
            session.expunge(job)
        return job


from ..jobs_migrate import (  # noqa: E402
    enqueue_service_migrate,
    enqueue_service_migrate_undo,
    enqueue_service_migrate_dest_recover,
    fail_migrate_worker_restart,
)

def _execute_container_service(
    job_id: int,
    server_id: int,
    audit_id: int,
    project_path: str,
    service: str,
    action: str,
) -> None:
    """docker compose for one service. Never the rest of the project."""
    from .. import docker_management as docker_svc
    from .. import docker_inventory as inventory_svc

    raw = (action or "").strip().lower()
    act = raw if raw in ("start", "stop", "restart", "redeploy") else "stop"
    job_type = f"container_{act}"
    server, hostname = _load_server_for_job(server_id)
    path = (project_path or "").strip()
    svc = (service or "").strip()
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(
                job,
                current=act,
                log_line=f"docker compose {act} {svc}…",
                done=False,
            )
            session.add(job)
            session.commit()
    if not svc or not path:
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps({"error": "compose directory and service are required", "service": svc}),
            hostname,
            job_type,
        )
        return
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, job_type)
        return
    try:
        _flush_job_progress(
            job_id,
            act,
            f"Running docker compose {act} {svc} in {path}…",
            default_current=act,
        )
        if act == "redeploy":
            result = docker_svc.compose_service_redeploy(server, path, svc) or {}
        else:
            result = docker_svc.compose_action(server, path, act, service=svc) or {}
        _append_output_log_lines(job_id, act, result.get("output") or "")
        ok = bool(result.get("success"))
        if ok:
            try:
                with _get_fresh_session() as s:
                    srv = s.get(Server, server_id)
                    if srv:
                        inventory_svc.invalidate_after_mutation(s, srv, None)
            except Exception as inv_e:
                logger.debug("inventory invalidate after container %s: %s", act, inv_e)
            if act == "redeploy":
                _prune_dangling_images_after_update(server, job_id)
        payload = {
            "service": svc,
            "project_path": path,
            "action": act,
            "success": ok,
            "error": result.get("error"),
            "output": (result.get("output") or "")[:1500],
        }
        status = "success" if ok else "failed"
        _flush_job_progress(
            job_id,
            "done" if ok else "error",
            f"{svc} {act} {'ok' if ok else 'failed'}",
            default_current=act,
        )
        _finish(audit_id, job_id, status, json.dumps(payload), hostname, job_type)
    except Exception as e:
        logger.exception("container_%s failed", act)
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps({"service": svc, "project_path": path, "action": act, "error": str(e)}),
            hostname,
            job_type,
        )


async def _run_container_service_job(
    job_id: int,
    server_id: int,
    audit_id: int,
    project_path: str,
    service: str,
    action: str,
):
    await run_in_threadpool(
        _execute_container_service,
        job_id,
        server_id,
        audit_id,
        project_path,
        service,
        action,
    )


def _execute_docker_stack_lifecycle(
    job_id: int,
    server_id: int,
    audit_id: int,
    project_path: str,
    action: str,
) -> None:
    from .. import docker_management as docker_svc
    from .. import docker_inventory as inventory_svc

    act = (action or "").strip().lower()
    job_type = f"docker_stack_{act}"
    server, hostname = _load_server_for_job(server_id)
    path = (project_path or "").strip()
    proj = _project_basename(path)
    drop_vols = False
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        if job:
            try:
                det = json.loads(job.details or "{}") or {}
                drop_vols = bool(det.get("remove_volumes")) and act == "down"
            except Exception:
                drop_vols = False
            job.status = "running"
            job.started_at = datetime.utcnow()
            cmd = f"docker compose {act}" + (" -v" if drop_vols else "")
            _merge_job_details(
                job,
                current=act,
                log_line=f"{cmd} for {proj}…",
                done=False,
            )
            session.add(job)
            session.commit()
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, job_type)
        return
    try:
        cmd = f"docker compose {act}" + (" -v" if drop_vols else "")
        _flush_job_progress(
            job_id,
            act,
            f"Running {cmd} in {path}…",
            default_current=act,
        )
        result = docker_svc.compose_action(
            server, path, act, service=None, remove_volumes=drop_vols
        ) or {}
        _append_output_log_lines(job_id, act, result.get("output") or "")
        ok = bool(result.get("success"))
        if ok:
            try:
                with _get_fresh_session() as s:
                    srv = s.get(Server, server_id)
                    if srv:
                        inventory_svc.invalidate_after_mutation(s, srv, None)
            except Exception as inv_e:
                logger.debug("inventory invalidate after stack %s: %s", act, inv_e)
        payload = {
            "project": proj,
            "project_path": path,
            "action": f"{act} -v" if drop_vols else act,
            "success": ok,
            "error": result.get("error"),
            "output": (result.get("output") or "")[:1500],
            "remove_volumes": drop_vols,
        }
        status = "success" if ok else "failed"
        _flush_job_progress(
            job_id,
            "done" if ok else "error",
            f"{act} {'ok' if ok else 'failed'}",
            default_current=act,
        )
        _finish(audit_id, job_id, status, json.dumps(payload), hostname, job_type)
    except Exception as e:
        logger.exception("docker_stack_%s failed", act)
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps(
                {
                    "project": proj,
                    "project_path": path,
                    "action": act,
                    "error": str(e),
                }
            ),
            hostname,
            job_type,
        )


def _execute_docker_stack_remove(
    job_id: int,
    server_id: int,
    audit_id: int,
    project_path: str,
) -> None:
    from .. import docker_inventory as inventory_svc
    from ..service_migrate.leftover import LeftoverError, wipe_compose_project

    job_type = "docker_stack_remove"
    server, hostname = _load_server_for_job(server_id)
    path = (project_path or "").strip()
    proj = _project_basename(path)
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(
                job,
                current="remove",
                log_line=f"Deleting project {proj} ({path})…",
                done=False,
            )
            session.add(job)
            session.commit()
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, job_type)
        return

    def log_line(msg: str) -> None:
        _flush_job_progress(job_id, "remove", msg, default_current="remove")

    try:
        with _get_fresh_session() as session:
            srv = session.get(Server, server_id)
            if not srv:
                raise LeftoverError("Server not found")
            result = wipe_compose_project(
                session,
                server=srv,
                project_path=path,
                remove_volumes=True,
                delete_tree=True,
                log=log_line,
            )
        try:
            with _get_fresh_session() as s:
                srv = s.get(Server, server_id)
                if srv:
                    inventory_svc.invalidate_after_mutation(s, srv, None)
        except Exception as inv_e:
            logger.debug("inventory invalidate after stack remove: %s", inv_e)
        payload = {
            "project": proj,
            "project_path": path,
            "action": "remove",
            "success": True,
            "project_removed": bool((result or {}).get("project_removed")),
        }
        log_line("Project folder removed.")
        _finish(audit_id, job_id, "success", json.dumps(payload), hostname, job_type)
    except Exception as e:
        logger.exception("docker_stack_remove failed")
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps(
                {
                    "project": proj,
                    "project_path": path,
                    "action": "remove",
                    "error": str(e),
                }
            ),
            hostname,
            job_type,
        )


async def _run_docker_stack_remove_job(
    job_id: int,
    server_id: int,
    audit_id: int,
    project_path: str,
):
    await run_in_threadpool(
        _execute_docker_stack_remove,
        job_id,
        server_id,
        audit_id,
        project_path,
    )


async def _run_docker_stack_lifecycle_job(
    job_id: int,
    server_id: int,
    audit_id: int,
    project_path: str,
    action: str,
):
    await run_in_threadpool(
        _execute_docker_stack_lifecycle,
        job_id,
        server_id,
        audit_id,
        project_path,
        action,
    )


def _active_stack_mutating_job(session: Session, server_id: int) -> Job | None:
    """Any pending/running stack write/up job on this host."""
    for jt in _STACK_MUTATING_JOB_TYPES:
        active = _active_job_of_type(session, server_id, jt)
        if active:
            return active
    return None


def _active_migrate_as_dest(session: Session, server_id: int) -> Job | None:
    """Migrate jobs store Job.server_id = source; dest is in details JSON."""
    sid = int(server_id)
    rows = session.exec(
        select(Job)
        .where(
            Job.job_type.in_(
                [
                    "service_migrate",
                    "service_migrate_undo",
                    "service_migrate_dest_recover",
                ]
            )
        )
        .where(Job.status.in_(["pending", "running"]))
        .where(Job.server_id != sid)
    ).all()
    for job in rows:
        try:
            data = json.loads(job.details or "{}") or {}
            dest = data.get("dest_server_id")
            if dest is not None and int(dest) == sid:
                return job
        except Exception:
            continue
    return None


def enqueue_template_deploy(
    server_id: int,
    *,
    template_slug: str,
    values: dict,
    deploy_now: bool = True,
    user_id: int | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> Job:
    """Queue template apply (SSH write + optional compose up) as a Job (v0.6.0).

    Variable values (including secrets) are Fernet-encrypted in Job.details and
    cleared when the job finishes. Raises JobAlreadyActive if a stack mutation
    is already pending/running on this host.
    """
    from ...security.encryption import encrypt_str

    slug = (template_slug or "").strip()
    if not slug:
        raise ValueError("template_slug required")
    if not isinstance(values, dict):
        raise ValueError("values must be a dict")
    values_encrypted = encrypt_str(json.dumps(values))
    with _get_fresh_session() as session:
        server = session.get(Server, server_id)
        if not server:
            raise ValueError("server not found")
        active = _active_stack_mutating_job(session, server_id)
        if active:
            logger.info(
                f"[Jobs] template_deploy skip — job #{active.id} ({active.job_type}) "
                f"already active for server {server_id}"
            )
            session.expunge(active)
            raise JobAlreadyActive(active)
        job, audit = _create_queued_job_with_audit(
            session,
            server_id=server.id,
            job_type="template_deploy",
            queue_message=f"Template deploy queued ({slug})…",
            user_id=user_id,
            audit_details=f"Job #{{job_id}} · template deploy {slug}",
            template_slug=slug,
            deploy_now=bool(deploy_now),
            values_encrypted=values_encrypted,
        )
        jid, aid, sid = job.id, audit.id, server.id
        do_deploy = bool(deploy_now)
    handoff_exclusive(
        job_id=jid,
        server_id=sid,
        audit_id=aid,
        job_type="template_deploy",
        payload={"template_slug": slug, "deploy_now": do_deploy},
        background_tasks=background_tasks,
        bg_fn=_run_template_deploy_job,
        bg_args=(jid, sid, aid, slug, do_deploy),
        pool=_update_check_pool,
        sync_fn=_execute_template_deploy,
        sync_args=(jid, sid, aid, slug, do_deploy),
    )
    with _get_fresh_session() as session:
        job = session.get(Job, jid)
        if job:
            session.expunge(job)
        return job


def enqueue_template_redeploy(
    server_id: int,
    *,
    deployment_id: int,
    updated_public: dict | None = None,
    updated_secrets: dict | None = None,
    deploy_now: bool = True,
    user_id: int | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> Job:
    """Queue template redeploy from desired state as a Job (v0.6.0)."""
    from ...security.encryption import encrypt_str

    dep_id = int(deployment_id)
    pub = {k: str(v) for k, v in (updated_public or {}).items()}
    secs = {
        k: str(v)
        for k, v in (updated_secrets or {}).items()
        if v is not None and str(v) != ""
    }
    secrets_encrypted = encrypt_str(json.dumps(secs)) if secs else None
    with _get_fresh_session() as session:
        server = session.get(Server, server_id)
        if not server:
            raise ValueError("server not found")
        active = _active_stack_mutating_job(session, server_id)
        if active:
            logger.info(
                f"[Jobs] template_redeploy skip — job #{active.id} ({active.job_type}) "
                f"already active for server {server_id}"
            )
            session.expunge(active)
            raise JobAlreadyActive(active)
        job, audit = _create_queued_job_with_audit(
            session,
            server_id=server.id,
            job_type="template_redeploy",
            queue_message=f"Template redeploy queued (deployment #{dep_id})…",
            user_id=user_id,
            audit_details=f"Job #{{job_id}} · template redeploy deployment={dep_id}",
            deployment_id=dep_id,
            deploy_now=bool(deploy_now),
            updated_public=pub,
            secrets_encrypted=secrets_encrypted,
        )
        jid, aid, sid = job.id, audit.id, server.id
        do_deploy = bool(deploy_now)
    handoff_exclusive(
        job_id=jid,
        server_id=sid,
        audit_id=aid,
        job_type="template_redeploy",
        payload={"deployment_id": dep_id, "deploy_now": do_deploy},
        background_tasks=background_tasks,
        bg_fn=_run_template_redeploy_job,
        bg_args=(jid, sid, aid, dep_id, do_deploy),
        pool=_update_check_pool,
        sync_fn=_execute_template_redeploy,
        sync_args=(jid, sid, aid, dep_id, do_deploy),
    )
    with _get_fresh_session() as session:
        job = session.get(Job, jid)
        if job:
            session.expunge(job)
        return job


def enqueue_template_drift_check(
    server_id: int,
    *,
    deployment_id: int,
    user_id: int | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> Job:
    """Queue desired-state vs host drift compare as a Job (v0.7.0 stream C).

    Read-only SSH — not a stack mutation lane. Exclusive with other
    template_drift_check jobs on the same host.
    """
    dep_id = int(deployment_id)
    with _get_fresh_session() as session:
        server = session.get(Server, server_id)
        if not server:
            raise ValueError("server not found")
        active = _active_job_of_type(session, server_id, "template_drift_check")
        if active:
            logger.info(
                f"[Jobs] template_drift_check skip — job #{active.id} already active "
                f"for server {server_id}"
            )
            session.expunge(active)
            raise JobAlreadyActive(active)
        job, audit = _create_queued_job_with_audit(
            session,
            server_id=server.id,
            job_type="template_drift_check",
            queue_message=f"Template drift check queued (deployment #{dep_id})…",
            user_id=user_id,
            audit_details=f"Job #{{job_id}} · template drift check deployment={dep_id}",
            deployment_id=dep_id,
        )
        jid, aid, sid = job.id, audit.id, server.id
    handoff_exclusive(
        job_id=jid,
        server_id=sid,
        audit_id=aid,
        job_type="template_drift_check",
        payload={"deployment_id": dep_id},
        background_tasks=background_tasks,
        bg_fn=_run_template_drift_check_job,
        bg_args=(jid, sid, aid, dep_id),
        pool=_update_check_pool,
        sync_fn=_execute_template_drift_check,
        sync_args=(jid, sid, aid, dep_id),
    )
    with _get_fresh_session() as session:
        job = session.get(Job, jid)
        if job:
            session.expunge(job)
        return job


def _run_template_drift_check_job(
    job_id: int, server_id: int, audit_id: int, deployment_id: int
) -> None:
    try:
        _execute_template_drift_check(job_id, server_id, audit_id, deployment_id)
    except Exception as e:
        logger.exception("template drift check job %s", job_id)
        try:
            _finish(
                audit_id,
                job_id,
                "failed",
                json.dumps(
                    {
                        "success": False,
                        "error": str(e)[:200],
                        "deployment_id": deployment_id,
                    }
                ),
                "",
                "template_drift_check",
            )
        except Exception:
            pass


def _execute_template_drift_check(
    job_id: int,
    server_id: int,
    audit_id: int,
    deployment_id: int,
) -> None:
    from ..service_templates import check_deployment_drift, get_deployment

    server, hostname = _load_server_for_job(server_id)
    dep_id = int(deployment_id)
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(
                job,
                current="checking",
                log_line=f"Comparing host files to desired state (deployment #{dep_id})…",
                done=False,
            )
            session.add(job)
            session.commit()
    if not server:
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps(
                {
                    "success": False,
                    "error": "Server not found",
                    "deployment_id": dep_id,
                }
            ),
            hostname,
            "template_drift_check",
        )
        return

    try:
        _flush_job_progress(
            job_id,
            "ssh",
            "Reading compose/.env over SSH…",
            default_current="checking",
        )
        with _get_fresh_session() as session:
            srv = session.get(Server, server_id)
            dep = get_deployment(session, dep_id)
            if not srv:
                raise ValueError("Server not found")
            if not dep:
                raise ValueError("Deployment not found")
            if int(dep.server_id) != int(server_id):
                raise ValueError("Deployment is not on this server")
            result = check_deployment_drift(session, server=srv, deployment=dep)
            proj = dep.project_name or ""
            slug = dep.template_slug or ""

        st = (result or {}).get("status") or "unknown"
        diffs = (result or {}).get("diffs") or []
        lines = [f"Drift status: {st}"]
        if (result or {}).get("error"):
            lines.append(f"Error: {result.get('error')}")
        if (result or {}).get("reason"):
            lines.append(f"Reason: {result.get('reason')}")
        for d in diffs[:12]:
            lines.append(f"  {d.get('file')}: {d.get('detail')}")
        if len(diffs) > 12:
            lines.append(f"  … +{len(diffs) - 12} more")
        for ln in lines:
            _flush_job_progress(
                job_id,
                "compare",
                ln,
                default_current="checking",
            )

        payload = {
            "success": st != "unknown",
            "status": st,
            "drift_status": st,
            "diff_count": len(diffs),
            "diffs": diffs[:20],
            "deployment_id": dep_id,
            "project_name": proj,
            "template_slug": slug,
            "error": (result or {}).get("error"),
            "reason": (result or {}).get("reason"),
        }
        finish_status = "success" if st in ("in_sync", "drifted") else "failed"
        _finish(
            audit_id,
            job_id,
            finish_status,
            json.dumps(payload),
            hostname,
            "template_drift_check",
        )
    except Exception as e:
        logger.exception("template drift check execute job=%s", job_id)
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps(
                {
                    "success": False,
                    "error": str(e)[:200],
                    "deployment_id": dep_id,
                }
            ),
            hostname,
            "template_drift_check",
        )


def _load_job_details(job_id: int) -> dict:
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        if not job or not job.details:
            return {}
        try:
            data = json.loads(job.details)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}


def _clear_job_secret_blobs(job_id: int) -> None:
    """Remove encrypted variable/secret payloads from Job.details after finish."""
    try:
        with _get_fresh_session() as s:
            job = s.get(Job, job_id)
            if not job:
                return
            try:
                data = json.loads(job.details or "{}")
                if not isinstance(data, dict):
                    return
            except Exception:
                return
            changed = False
            for key in ("values_encrypted", "secrets_encrypted"):
                if key in data:
                    data.pop(key, None)
                    changed = True
            if changed:
                job.details = json.dumps(data)
                s.add(job)
                s.commit()
    except Exception as e:
        logger.debug(f"clear job secret blobs: {e}")


def _execute_template_deploy(
    job_id: int,
    server_id: int,
    audit_id: int,
    template_slug: str,
    deploy_now: bool = True,
) -> None:
    from ...security.encryption import decrypt_str
    from ..service_templates import TemplateError, apply_template_to_host

    server, hostname = _load_server_for_job(server_id)
    slug = (template_slug or "").strip()
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(
                job,
                current="deploying",
                log_line=f"Applying template {slug}…",
                done=False,
            )
            session.add(job)
            session.commit()
    if not server:
        _finish(audit_id, job_id, "failed", "Server not found", hostname, "template_deploy")
        _clear_job_secret_blobs(job_id)
        return

    details = _load_job_details(job_id)
    values: dict = {}
    try:
        blob = details.get("values_encrypted") or ""
        if blob:
            values = json.loads(decrypt_str(str(blob)))
            if not isinstance(values, dict):
                values = {}
    except Exception as e:
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps(
                {
                    "success": False,
                    "error": f"Could not load deploy values: {e}",
                    "template_slug": slug,
                }
            ),
            hostname,
            "template_deploy",
        )
        _clear_job_secret_blobs(job_id)
        return

    try:
        _flush_job_progress(
            job_id,
            "writing",
            "Rendering files and writing over SSH…",
            default_current="deploying",
        )
        with _get_fresh_session() as session:
            srv = session.get(Server, server_id)
            if not srv:
                raise TemplateError("Server not found")
            result = apply_template_to_host(
                session,
                server=srv,
                template_slug=slug,
                values=values,
                deploy_now=deploy_now,
                auto_generate=False,
            )
        dep_id = result.get("deployment_id")
        project = result.get("project_name") or slug
        _flush_job_progress(
            job_id,
            "done",
            f"Stored desired state V{result.get('config_version')} for {project}",
            default_current="deploying",
        )
        rd = result.get("redeploy") or {}
        ok_host = True
        if deploy_now and isinstance(rd, dict) and rd.get("success") is False:
            ok_host = False
        payload = {
            "success": ok_host,
            "template_slug": slug,
            "project_name": project,
            "deployment_id": dep_id,
            "config_version": result.get("config_version"),
            "project_path": result.get("project_path"),
            "secret_keys": result.get("secret_keys") or [],
            "redeploy": {
                "success": (rd.get("success") if isinstance(rd, dict) else None),
                "error": (rd.get("error") if isinstance(rd, dict) else None),
            }
            if isinstance(rd, dict)
            else None,
            "redirect_url": f"/templates/deployments/{dep_id}" if dep_id else None,
            "error": (rd.get("error") if isinstance(rd, dict) and not ok_host else None),
        }
        status = "success" if ok_host else "failed"
        _finish(audit_id, job_id, status, json.dumps(payload), hostname, "template_deploy")
    except TemplateError as e:
        logger.info("template_deploy TemplateError: %s", e)
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps(
                {"success": False, "error": str(e)[:400], "template_slug": slug}
            ),
            hostname,
            "template_deploy",
        )
    except Exception as e:
        logger.exception("template_deploy failed")
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps(
                {"success": False, "error": str(e)[:400], "template_slug": slug}
            ),
            hostname,
            "template_deploy",
        )
    finally:
        _clear_job_secret_blobs(job_id)


def _execute_template_redeploy(
    job_id: int,
    server_id: int,
    audit_id: int,
    deployment_id: int,
    deploy_now: bool = True,
) -> None:
    from ...security.encryption import decrypt_str
    from ..service_templates import TemplateError, get_deployment, redeploy_desired_state

    server, hostname = _load_server_for_job(server_id)
    dep_id = int(deployment_id)
    with _get_fresh_session() as session:
        job = session.get(Job, job_id)
        if job:
            job.status = "running"
            job.started_at = datetime.utcnow()
            _merge_job_details(
                job,
                current="redeploying",
                log_line=f"Redeploying deployment #{dep_id}…",
                done=False,
            )
            session.add(job)
            session.commit()
    if not server:
        _finish(
            audit_id, job_id, "failed", "Server not found", hostname, "template_redeploy"
        )
        _clear_job_secret_blobs(job_id)
        return

    details = _load_job_details(job_id)
    updated_public = (
        details.get("updated_public")
        if isinstance(details.get("updated_public"), dict)
        else {}
    )
    updated_secrets: dict = {}
    try:
        blob = details.get("secrets_encrypted")
        if blob:
            updated_secrets = json.loads(decrypt_str(str(blob)))
            if not isinstance(updated_secrets, dict):
                updated_secrets = {}
    except Exception as e:
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps(
                {
                    "success": False,
                    "error": f"Could not load secret updates: {e}",
                    "deployment_id": dep_id,
                }
            ),
            hostname,
            "template_redeploy",
        )
        _clear_job_secret_blobs(job_id)
        return

    try:
        _flush_job_progress(
            job_id,
            "writing",
            "Updating desired state and writing over SSH…",
            default_current="redeploying",
        )
        with _get_fresh_session() as session:
            srv = session.get(Server, server_id)
            dep = get_deployment(session, dep_id)
            if not srv or not dep:
                raise TemplateError("Server or deployment not found")
            if dep.server_id != server_id:
                raise TemplateError("Deployment does not belong to this server")
            result = redeploy_desired_state(
                session,
                server=srv,
                deployment=dep,
                updated_public=updated_public or None,
                updated_secrets=updated_secrets or None,
                deploy_now=deploy_now,
            )
        project = result.get("project_name") or f"deployment-{dep_id}"
        rd = result.get("redeploy") or {}
        ok_host = True
        if deploy_now and isinstance(rd, dict) and rd.get("success") is False:
            ok_host = False
        out_dep = result.get("deployment_id") or dep_id
        payload = {
            "success": ok_host,
            "deployment_id": out_dep,
            "project_name": project,
            "config_version": result.get("config_version"),
            "redirect_url": f"/templates/deployments/{out_dep}",
            "error": (rd.get("error") if isinstance(rd, dict) and not ok_host else None),
        }
        status = "success" if ok_host else "failed"
        _finish(
            audit_id, job_id, status, json.dumps(payload), hostname, "template_redeploy"
        )
    except TemplateError as e:
        logger.info("template_redeploy TemplateError: %s", e)
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps(
                {"success": False, "error": str(e)[:400], "deployment_id": dep_id}
            ),
            hostname,
            "template_redeploy",
        )
    except Exception as e:
        logger.exception("template_redeploy failed")
        _finish(
            audit_id,
            job_id,
            "failed",
            json.dumps(
                {"success": False, "error": str(e)[:400], "deployment_id": dep_id}
            ),
            hostname,
            "template_redeploy",
        )
    finally:
        _clear_job_secret_blobs(job_id)


async def _run_template_deploy_job(
    job_id: int,
    server_id: int,
    audit_id: int,
    template_slug: str,
    deploy_now: bool = True,
):
    await run_in_threadpool(
        _execute_template_deploy, job_id, server_id, audit_id, template_slug, deploy_now
    )


async def _run_template_redeploy_job(
    job_id: int,
    server_id: int,
    audit_id: int,
    deployment_id: int,
    deploy_now: bool = True,
):
    await run_in_threadpool(
        _execute_template_redeploy,
        job_id,
        server_id,
        audit_id,
        deployment_id,
        deploy_now,
    )
