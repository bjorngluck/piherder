"""Token-authenticated REST API for automation (n8n, HA, scripts).

Auth: Authorization: Bearer ph_…
Admin-managed instance tokens. See docs/API.md and GET /api/v1.
"""
from __future__ import annotations

import logging
from contextvars import ContextVar
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, func, select

from ..database import get_session
from ..models import ApiToken, Job, Notification, Server, User
from ..security.auth import get_admin_user
from ..services import api_summary as summary_svc
from ..services import api_tokens as tok_svc
from ..services.api_deprecation import CONFIRM_SENTENCE, SYNC_SENTENCE
from ..services import jobs as job_service
from ..services import os_patching
from ..services.server_audit import record_server_audit

router = APIRouter()
logger = logging.getLogger(__name__)
volume_prune_source: ContextVar[str] = ContextVar("volume_prune_source", default="rest")

ALLOWED_JOB_TYPES = frozenset(tok_svc.JOB_FEATURE_KEY.keys())


class ApiAuth:
    """Resolved API token + optional acting user id for audit."""

    def __init__(
        self,
        token: ApiToken,
        client_ip: str | None = None,
        owner: User | None = None,
    ):
        self.token = token
        self.user_id = token.created_by_user_id
        self.token_id = token.id
        self.token_name = token.name
        self.scopes = tok_svc.bound_scopes(token, owner)
        self.client_ip = client_ip

    def require(self, scope: str) -> None:
        """Enforce a capability scope (read, jobs, edit, files, admin, or destructive)."""
        if scope not in tok_svc.CAPABILITY_SCOPES:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Invalid capability scope check: {scope}",
            )
        if scope not in self.scopes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=tok_svc.missing_scope_message(scope),
            )

    def require_unrestricted_jobs(self, detail: str) -> None:
        """Jobs scope, and no feature:* allowlist. Used for work that is not one feature."""
        self.require(tok_svc.SCOPE_JOBS)
        if tok_svc.feature_keys_allowed(self.scopes) is not None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=detail,
            )

    def require_feature(self, feature_key: str) -> None:
        """Enforce optional feature:* allowlist on the token."""
        if feature_key not in tok_svc.FEATURE_SCOPE_BY_KEY:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown feature: {feature_key}",
            )
        if not tok_svc.token_allows_feature(self.scopes, feature_key):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=tok_svc.feature_scope_denied_message(feature_key),
            )

    def require_server_feature(self, server: Server, feature_key: str) -> None:
        """Server feature flag must be on (independent of token scopes)."""
        if not tok_svc.server_feature_enabled(server, feature_key):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=tok_svc.feature_disabled_message(feature_key),
            )

    def require_job_access(self, server: Server, job_type: str) -> str:
        """Validate jobs scope + token feature allowlist + server feature flag.

        Returns the feature key for the job type.
        """
        self.require(tok_svc.SCOPE_JOBS)
        if job_type not in tok_svc.JOB_FEATURE_KEY:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported job_type. Allowed: {sorted(ALLOWED_JOB_TYPES)}",
            )
        feature_key = tok_svc.JOB_FEATURE_KEY[job_type]
        self.require_feature(feature_key)
        self.require_server_feature(server, feature_key)
        return feature_key


def get_api_auth(
    request: Request,
    session: Session = Depends(get_session),
    authorization: Optional[str] = Header(None),
) -> ApiAuth:
    from ..services.demo import reject_if_demo

    demo_block = reject_if_demo("api_use")
    if demo_block:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=demo_block,
        )
    raw = authorization or ""
    if raw.lower().startswith("bearer "):
        plain = raw.split(" ", 1)[1].strip()
    else:
        plain = raw.strip() if raw.startswith(tok_svc.TOKEN_PREFIX) else ""
    if not plain:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization: Bearer ph_…",
            headers={"WWW-Authenticate": "Bearer"},
        )
    peer = request.client.host if request.client else None
    client_ip = tok_svc.extract_client_ip(dict(request.headers), peer)
    from ..services.mcp_oauth import ACCESS_PREFIX

    # Browser sign-in tokens are for POST /mcp. Hosted MCP sets this flag
    # on the request before calling here. A query parameter cannot set it.
    if plain.startswith(ACCESS_PREFIX) and not getattr(request.state, "allow_mcp_oauth_token", False):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This sign-in token is only valid for POST /mcp",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = tok_svc.lookup_active_token(session, plain)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    owner = None
    if token.created_by_user_id:
        owner = session.get(User, token.created_by_user_id)
        if owner is None or not owner.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="The person who owns this token is not active",
                headers={"WWW-Authenticate": "Bearer"},
            )
    cidrs = tok_svc.parse_allowed_cidrs(getattr(token, "allowed_cidrs", None))
    if cidrs and not tok_svc.client_ip_allowed(cidrs, client_ip):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Client IP not allowed for this API token",
        )
    tok_svc.touch_token_last_used(session, token)
    # Admin routes write their own row, deduped per token and path.
    if request.method in ("GET", "HEAD") and not request.url.path.startswith("/api/v1/admin"):
        from ..services.api_read_audit import record_api_read

        record_api_read(
            session,
            token_id=token.id,
            token_name=token.name,
            user_id=token.created_by_user_id,
            client_ip=client_ip,
            what=f"{request.method} {request.url.path}",
        )
    return ApiAuth(token, client_ip=client_ip, owner=owner)


def _container_count(s: Server) -> int | None:
    try:
        from ..services import docker_inventory as inventory_svc

        n = inventory_svc.inventory_meta(s).get("container_count")
        return int(n) if n is not None else None
    except (TypeError, ValueError, Exception):
        return None


def _api_utc_iso(dt: Any) -> str | None:
    if dt is None:
        return None
    try:
        s = dt.isoformat()
    except Exception:
        return None
    if s.endswith("Z") or (len(s) >= 6 and s[-6] in "+-" and s[-3] == ":"):
        return s
    return s + "Z"


def _open_alerts_by_server(session: Session) -> dict[int, list[dict[str, Any]]]:
    rows = session.exec(select(Notification).where(Notification.status == "open")).all()
    out: dict[int, list[dict[str, Any]]] = {}
    for n in rows:
        if not n.server_id:
            continue
        out.setdefault(int(n.server_id), []).append(
            {
                "severity": n.severity,
                "title": n.title,
                "type": n.type,
            }
        )
    return out


def _backup_schedule_fields(server) -> dict[str, Any]:
    """Saved cron, the cron that runs, its source, and the live next run.

    ``backup_scheduled`` is false only when the scheduler is running, backups
    are on, and no job is registered. Null means that state is unknown.
    ``next_backup_run`` is the live job's next run, or null. Older clients
    ignore the new keys.
    """
    from ..services.update_check_config import resolve_backup_schedule

    return resolve_backup_schedule(server)


def _host_posture_fields(server, alerts: list[dict[str, Any]]) -> dict[str, Any]:
    from datetime import datetime, timezone

    from ..services.host_posture import apply_open_alerts, host_posture

    moment = datetime.now(timezone.utc)
    posture = apply_open_alerts(host_posture(server, moment), alerts, moment)
    return {
        "host_status": posture["status"],
        "host_status_seconds": posture["duration_seconds"],
    }


def _server_public(
    s: Server, *, alerts: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    inv_status = getattr(s, "docker_inventory_status", None) or "never"
    alert_rows = list(alerts or [])
    last_backup = _api_utc_iso(s.last_backup_at)
    last_seen = _api_utc_iso(s.last_seen)
    return {
        "id": s.id,
        "name": s.name,
        "hostname": s.hostname,
        "ip_address": s.ip_address,
        "ssh_port": s.ssh_port,
        "ssh_username": s.ssh_username,
        "os_type": s.os_type,
        "os_id": getattr(s, "os_id", None),
        "os_pretty": getattr(s, "os_pretty", None),
        "os_display": summary_svc.os_display_label(
            s.os_type,
            s.os_updates_summary,
            os_pretty=getattr(s, "os_pretty", None),
            os_id=getattr(s, "os_id", None),
        ),
        "hardware": getattr(s, "hardware", None),
        "arch": getattr(s, "arch", None),
        "host_facts_at": _api_utc_iso(getattr(s, "host_facts_at", None)),
        "host_facts_status": getattr(s, "host_facts_status", None) or "never",
        "cpu_cores": getattr(s, "cpu_cores", None),
        "cpu_load": getattr(s, "cpu_load", None),
        "memory_total_bytes": getattr(s, "memory_total_bytes", None),
        "memory_used_bytes": getattr(s, "memory_used_bytes", None),
        "disk_total_bytes": getattr(s, "disk_total_bytes", None),
        "disk_used_bytes": getattr(s, "disk_used_bytes", None),
        "container_count": _container_count(s),
        "last_seen": last_seen,
        **_host_posture_fields(s, alert_rows),
        "features": {
            "backup": bool(s.backup_enabled),
            "os_patch": bool(s.os_patch_enabled),
            "docker": bool(s.container_patch_enabled),
        },
        "last_backup_at": last_backup,
        **_backup_schedule_fields(s),
        "os_updates_count": s.os_updates_count,
        "container_updates_count": s.container_updates_count,
        "reboot_pending": bool(s.reboot_pending),
        "last_os_check_at": s.last_os_check_at.isoformat() if s.last_os_check_at else None,
        "last_container_check_at": (
            s.last_container_check_at.isoformat() if s.last_container_check_at else None
        ),
        "docker_inventory_status": inv_status,
        "docker_inventory_at": (
            s.docker_inventory_at.isoformat() if s.docker_inventory_at else None
        ),
        "alerts_open": len(alert_rows),
        "alert_title": alert_rows[0]["title"] if alert_rows else None,
        "alert_severity": alert_rows[0]["severity"] if alert_rows else None,
        "alerts": alert_rows[:8],
    }


# ---------- Meta / health ----------


@router.get(
    "",
    summary="API catalog",
    description="Machine-readable scope and endpoint catalog (requires read).",
)
def api_root(auth: ApiAuth = Depends(get_api_auth)):
    auth.require(tok_svc.SCOPE_READ)
    meta = tok_svc.api_meta_dict()
    feat = tok_svc.feature_keys_allowed(auth.scopes)
    meta["token"] = {
        "scopes": sorted(auth.scopes),
        "allowed_features": sorted(feat) if feat is not None else None,
        "client_ip": auth.client_ip,
    }
    return meta


@router.get("/health", summary="Token health check")
def api_health(auth: ApiAuth = Depends(get_api_auth)):
    auth.require(tok_svc.SCOPE_READ)
    feat = tok_svc.feature_keys_allowed(auth.scopes)
    from ..services.service_migrate.host_lock import migrate_surface_allowed

    return {
        "ok": True,
        "scopes": sorted(auth.scopes),
        "allowed_features": sorted(feat) if feat is not None else None,
        "client_ip": auth.client_ip,
        "service_migrate": bool(migrate_surface_allowed()),
    }


@router.get(
    "/summary",
    summary="Fleet heartbeat",
    description="Cheap DB snapshot for HA coordinators (scope `read`). Never SSH.",
)
def api_summary(
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    auth.require(tok_svc.SCOPE_READ)
    servers = list(session.exec(select(Server)).all())
    jobs = job_service.list_jobs(session, active_only=True, limit=100)
    alert_n = len(session.exec(select(Notification).where(Notification.status == "open")).all())
    out = summary_svc.fleet_summary(servers, jobs, alerts_open=alert_n)
    out["containers"] = sum(_container_count(s) or 0 for s in servers)
    return out


@router.get(
    "/fleet/summary",
    summary="Fleet summary",
    description=(
        "Counts and states for hosts, open alerts, failed jobs, backups, "
        "Drive replication, and pending updates. since is ISO-8601. "
        "Omitted means the current snapshot. Scope read. Does not SSH."
    ),
)
def api_fleet_summary(
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
    since: str = "",
):
    auth.require(tok_svc.SCOPE_READ)
    from ..services.fleet_summary import build_fleet_summary, parse_since

    try:
        moment = parse_since(since)
    except (ValueError, OverflowError):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="since must be an ISO-8601 timestamp")
    return build_fleet_summary(session, since=moment)


# ---------- Fleet read ----------


@router.get("/servers", summary="List servers")
def list_servers(
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
    q: str = "",
    limit: int = 100,
    offset: int = 0,
):
    auth.require(tok_svc.SCOPE_READ)
    from ..services import list_query as lq

    rows = list(session.exec(select(Server).order_by(Server.sort_order, Server.name)).all())
    q = (q or "").strip()
    if q:
        rows = [s for s in rows if lq.match_server(s, q)]
    total = len(rows)
    lim = lq.clamp_api_limit(limit)
    off = lq.parse_offset(offset)
    page_rows = rows[off : off + lim]
    alert_map = _open_alerts_by_server(session)
    return {
        "servers": [
            _server_public(s, alerts=alert_map.get(int(s.id or 0), [])) for s in page_rows
        ],
        "total": total,
        "limit": lim,
        "offset": off,
        "q": q,
    }


def _inventory_public(server: Server) -> dict[str, Any]:
    from ..services import docker_inventory as inventory_svc

    containers = inventory_svc.snapshot_containers(server)
    return {
        "server_id": server.id,
        "name": server.name,
        "status": getattr(server, "docker_inventory_status", None) or "never",
        "at": _api_utc_iso(getattr(server, "docker_inventory_at", None)),
        "os_display": summary_svc.os_display_label(
            server.os_type,
            server.os_updates_summary,
            os_pretty=getattr(server, "os_pretty", None),
            os_id=getattr(server, "os_id", None),
        ),
        "os_pretty": getattr(server, "os_pretty", None),
        "hardware": getattr(server, "hardware", None),
        "disk_total_bytes": getattr(server, "disk_total_bytes", None),
        "disk_used_bytes": getattr(server, "disk_used_bytes", None),
        "containers": containers,
        "container_count": len(containers),
        "projects": inventory_svc.snapshot_update_targets(server),
    }


def _service_public(chip: dict[str, Any]) -> dict[str, Any]:
    checked = chip.get("checked_at")
    if hasattr(checked, "isoformat"):
        checked = _api_utc_iso(checked)
    return {
        "id": chip.get("id"),
        "server_id": chip.get("server_id"),
        "server_name": chip.get("server_name"),
        "label": chip.get("label") or "",
        "state": chip.get("state") or "unknown",
        "message": chip.get("message") or "",
        "scope": chip.get("scope") or "",
        "docker_project": chip.get("docker_project") or "",
        "docker_container": chip.get("docker_container") or "",
        "checked_at": checked,
    }


@router.get("/inventory", summary="Fleet Docker inventory snapshots")
def api_inventory(
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    """Last stored Docker inventory for every host. Never SSH."""
    auth.require(tok_svc.SCOPE_READ)
    servers = list(session.exec(select(Server).order_by(Server.sort_order, Server.name)).all())
    hosts = [_inventory_public(s) for s in servers]
    return {
        "hosts": hosts,
        "container_count": sum(h["container_count"] for h in hosts),
    }


def _restore_preview_public(server_id: int, result: dict[str, Any]) -> dict[str, Any]:
    changes = result.get("changes") or []
    return {
        "ok": result.get("rc") == 0 and not result.get("error"),
        "dry_run": True,
        "wrote": False,
        "server_id": server_id,
        "source": result.get("source") or "",
        "place": result.get("place"),
        "changes": changes,
        "change_count": result.get("change_count", len(changes)),
        "truncated": bool(result.get("truncated")),
        "summary": result.get("summary") or "",
        "error": result.get("error"),
        "note": result.get("note"),
        "ownership_step": bool(result.get("ownership_step")),
    }


@router.get(
    "/servers/{server_id}/backup/restore-preview",
    summary="Dry-run restore preview",
    description=(
        "Scope read. SSH rsync dry-run against the host. "
        "Without destination_id it diffs the local backup. "
        "With destination_id it diffs that chosen copy from a temporary folder that is removed. "
        "changes include create, update, delete, permission, and owner. "
        "ownership_step is true when that tree has an ownership manifest. The preview does not apply it. "
        "Times out after 120 seconds. One preview at a time per host. "
        "A busy host returns 409. feature:backup applies when the token is feature-restricted. "
        "Does not write to the host. Not a hosted MCP tool."
    ),
)
def api_restore_preview(
    server_id: int,
    source: str = "",
    destination_id: Optional[int] = None,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    auth.require(tok_svc.SCOPE_READ)
    auth.require_feature("backup")
    server = session.get(Server, server_id)
    if not server:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Server not found")
    auth.require_server_feature(server, "backup")
    if not (source or "").strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="source path required")
    pull_from = None
    if destination_id is not None:
        from ..models import BackupDestination
        from ..services import backup_restore as restore_svc

        allowed = {int(row["id"]) for row in restore_svc.restore_places(session, server)}
        pull_from = session.get(BackupDestination, destination_id) if destination_id in allowed else None
        if pull_from is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="That copy is not available for this host",
            )
    from ..services.backup_restore import preview_restore
    from ..services.server_job_lock import (
        LockUnavailable,
        RedisAuthFailed,
        release_server_lock,
        try_acquire_server_lock,
    )

    try:
        lock = try_acquire_server_lock(
            "backup", int(server.id), holder="restore-preview", ttl_sec=180
        )
    except RedisAuthFailed:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Redis authentication failed.",
        ) from None
    except LockUnavailable as locked:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": locked.code, "message": locked.message},
        ) from None
    if not lock:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="This host is busy")
    try:
        result = preview_restore(server, source.strip(), pull_from=pull_from)
    finally:
        release_server_lock("backup", int(server.id), lock)
    error = result.get("error") or ""
    if error and result.get("rc") != 0 and not result.get("changes"):
        lowered = error.lower()
        if (
            "policy" in lowered
            or "source path" in lowered
            or "no local backup" in lowered
            or "ssh key" in lowered
            or "private key" in lowered
            or "not available" in lowered
        ):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=error[:300])
    return _restore_preview_public(server_id, result)


@router.get("/servers/{server_id}/inventory", summary="Host Docker inventory snapshot")
def api_server_inventory(
    server_id: int,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    """Last stored Docker inventory for one host. Never SSH."""
    auth.require(tok_svc.SCOPE_READ)
    server = session.get(Server, server_id)
    if not server:
        raise HTTPException(404, detail="Server not found")
    return _inventory_public(server)


def _alert_public(
    row: Notification,
    session: Session,
    mute_index: tuple | None = None,
) -> dict[str, Any]:
    try:
        from ..services import alert_mute as mute_svc

        if mute_index is None:
            muted = mute_svc.is_muted(
                session, alert_type=row.type, server_id=row.server_id
            )
        else:
            muted = mute_svc.is_muted_index(
                mute_index, alert_type=row.type, server_id=row.server_id
            )
    except Exception:
        muted = False
    return {
        "id": row.id,
        "type": row.type,
        "severity": row.severity,
        "title": row.title,
        "body": row.body,
        "server_id": row.server_id,
        "link_url": row.link_url,
        "status": row.status,
        "muted": muted,
        "created_at": _api_utc_iso(row.created_at),
        "updated_at": _api_utc_iso(row.updated_at),
    }


@router.get(
    "/alerts",
    summary="Open alerts",
    description="Open in-app notifications (scope read). Does not include dismissed or resolved rows.",
)
def list_alerts(
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
    limit: int = 100,
    offset: int = 0,
):
    auth.require(tok_svc.SCOPE_READ)
    from ..services import list_query as lq
    from ..services.notifications import list_notifications

    lim = lq.clamp_api_limit(limit)
    off = lq.parse_offset(offset)
    from ..services import alert_mute as mute_svc

    rows = list_notifications(session, status="open", limit=lim, offset=off)
    try:
        mute_index = mute_svc.active_index(session)
    except Exception:
        mute_index = None
    total = session.exec(
        select(func.count()).select_from(Notification).where(Notification.status == "open")
    ).one()
    try:
        total_n = int(total)
    except (TypeError, ValueError):
        total_n = len(rows)
    return {
        "alerts": [_alert_public(row, session, mute_index) for row in rows],
        "total": total_n,
        "limit": lim,
        "offset": off,
    }


class AlertMuteBody(BaseModel):
    kind: str
    server_id: Optional[int] = None
    alert_type: Optional[str] = None
    starts_at: Optional[str] = None
    ends_at: Optional[str] = None


class AlertMuteWindowBody(BaseModel):
    starts_at: Optional[str] = None
    ends_at: Optional[str] = None


def _mute_public(row) -> dict[str, Any]:
    from ..services import alert_mute as mute_svc

    return {
        "id": row.id,
        "kind": row.kind,
        "server_id": row.server_id,
        "alert_type": row.alert_type,
        "starts_at": _api_utc_iso(row.starts_at),
        "ends_at": _api_utc_iso(row.ends_at),
        "active": mute_svc.is_active(row),
    }


def _mute_instants(starts_at: Optional[str], ends_at: Optional[str]):
    from ..services import alert_mute as mute_svc

    try:
        return mute_svc.parse_instant(starts_at), mute_svc.parse_instant(ends_at)
    except (ValueError, OverflowError) as exc:
        raise HTTPException(status_code=400, detail="Enter a valid time") from exc


def _mute_rejected(exc: Exception) -> HTTPException:
    from ..services.alert_mute import MuteRejected

    if isinstance(exc, MuteRejected) and str(exc) == "Rule not found":
        return HTTPException(status_code=404, detail="Rule not found")
    return HTTPException(status_code=400, detail=str(exc)[:200])


def _audit_mute(session: Session, auth: ApiAuth, action: str, row) -> None:
    from ..services import alert_mute as mute_svc
    from ..services.audit_write import make_audit_log

    session.add(
        make_audit_log(
            action=action,
            status="success",
            user_id=auth.user_id,
            api_token_id=auth.token_id,
            api_token_name=auth.token_name,
            client_ip=auth.client_ip,
            details=mute_svc.audit_details(row),
            finished_at=datetime.utcnow(),
        )
    )
    session.commit()


@router.get(
    "/alert-mutes",
    summary="Alert mute rules",
    description=(
        "Scope read. One rule is one host or one alert type. "
        "active is true when the window is in force, or the rule has no window."
    ),
)
def list_alert_mutes(
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services import alert_mute as mute_svc

    auth.require(tok_svc.SCOPE_READ)
    rows = mute_svc.list_rules(session)
    return {"rules": [_mute_public(row) for row in rows]}


@router.post(
    "/alert-mutes",
    status_code=201,
    summary="Create an alert mute rule",
    description=(
        "Scope edit. kind is host or type. A window with a start must have an end. "
        "Auth failures, OAuth problems, and backup failures cannot be muted."
    ),
)
def create_alert_mute(
    body: AlertMuteBody,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services import alert_mute as mute_svc
    from ..services.demo import http_403_if_demo

    http_403_if_demo("settings_write")
    auth.require(tok_svc.SCOPE_EDIT)
    starts_at, ends_at = _mute_instants(body.starts_at, body.ends_at)
    try:
        row = mute_svc.create_rule(
            session,
            kind=(body.kind or "").strip(),
            server_id=body.server_id,
            alert_type=body.alert_type,
            starts_at=starts_at,
            ends_at=ends_at,
        )
    except mute_svc.MuteRejected as exc:
        raise _mute_rejected(exc) from exc
    _audit_mute(session, auth, "alert_mute_created", row)
    return _mute_public(row)


@router.patch(
    "/alert-mutes/{rule_id}",
    summary="Change a mute rule window",
    description="Scope edit. Kind and target stay as they were created. Omit a field to leave it.",
)
def update_alert_mute(
    rule_id: int,
    body: AlertMuteWindowBody,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services import alert_mute as mute_svc
    from ..services.demo import http_403_if_demo

    http_403_if_demo("settings_write")
    auth.require(tok_svc.SCOPE_EDIT)
    starts_set = "starts_at" in body.model_fields_set
    ends_set = "ends_at" in body.model_fields_set
    starts_at = ends_at = None
    if starts_set or ends_set:
        starts_at, ends_at = _mute_instants(
            body.starts_at if starts_set else None,
            body.ends_at if ends_set else None,
        )
    try:
        row = mute_svc.update_window(
            session,
            rule_id,
            starts_at=starts_at,
            ends_at=ends_at,
            starts_set=starts_set,
            ends_set=ends_set,
        )
    except mute_svc.MuteRejected as exc:
        raise _mute_rejected(exc) from exc
    _audit_mute(session, auth, "alert_mute_updated", row)
    return _mute_public(row)


@router.delete(
    "/alert-mutes/{rule_id}",
    summary="Delete an alert mute rule",
    description="Scope edit. The inbox row is left as it is.",
)
def delete_alert_mute(
    rule_id: int,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services import alert_mute as mute_svc
    from ..services.demo import http_403_if_demo

    http_403_if_demo("settings_write")
    auth.require(tok_svc.SCOPE_EDIT)
    try:
        row = mute_svc.delete_rule(session, rule_id)
    except mute_svc.MuteRejected as exc:
        raise _mute_rejected(exc) from exc
    _audit_mute(session, auth, "alert_mute_deleted", row)
    return {"ok": True, "id": rule_id}


@router.get("/services", summary="Fleet service monitor snapshots")
def api_services(
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    """Service up/down from stored integration bindings. Never polls Kuma/NPM here."""
    auth.require(tok_svc.SCOPE_READ)
    from ..services.integrations import registry as integ_reg

    chips = integ_reg.fleet_service_chips(session)
    services = [_service_public(c) for c in chips]
    return {"services": services, "count": len(services)}


@router.get("/servers/{server_id}", summary="Get server")
def get_server(
    server_id: int,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    auth.require(tok_svc.SCOPE_READ)
    server = session.get(Server, server_id)
    if not server:
        raise HTTPException(404, detail="Server not found")
    alert_map = _open_alerts_by_server(session)
    return _server_public(server, alerts=alert_map.get(int(server.id or 0), []))


class ServerFeaturesBody(BaseModel):
    """Toggle server feature flags. Omitted fields are left unchanged."""

    backup: Optional[bool] = Field(None, description="Enable backups feature")
    os_patch: Optional[bool] = Field(None, description="Enable OS patch feature")
    docker: Optional[bool] = Field(None, description="Enable Docker / containers feature")


@router.patch(
    "/servers/{server_id}/features",
    summary="Update server feature flags",
    description="Requires scope `edit`. Optional feature:* scopes further restrict which flags may change.",
)
def patch_server_features(
    server_id: int,
    body: ServerFeaturesBody,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    auth.require(tok_svc.SCOPE_EDIT)
    server = session.get(Server, server_id)
    if not server:
        raise HTTPException(404, detail="Server not found")

    # Map body field → feature key used by token allowlist
    pending: list[tuple[str, str, bool]] = []
    if body.backup is not None:
        pending.append(("backup", "backup", bool(body.backup)))
    if body.os_patch is not None:
        pending.append(("os_patch", "os", bool(body.os_patch)))
    if body.docker is not None:
        pending.append(("docker", "docker", bool(body.docker)))

    if not pending:
        raise HTTPException(400, detail="No feature fields provided (backup, os_patch, docker)")

    # Validate every feature scope before applying any change
    for _field, feature_key, _val in pending:
        auth.require_feature(feature_key)

    changed: dict[str, bool] = {}
    for field, feature_key, val in pending:
        if feature_key == "backup":
            server.backup_enabled = val
            changed["backup"] = server.backup_enabled
        elif feature_key == "os":
            server.os_patch_enabled = val
            changed["os_patch"] = server.os_patch_enabled
        elif feature_key == "docker":
            server.container_patch_enabled = val
            changed["docker"] = server.container_patch_enabled

    session.add(server)
    record_server_audit(
        session,
        server_id=server.id,
        user_id=auth.user_id,
        action="server_features_updated",
        message=f"API feature flags: {', '.join(f'{k}={v}' for k, v in changed.items())}",
        details={"changed": changed, "via": "api"},
        api_token_id=auth.token_id,
        api_token_name=auth.token_name,
    )
    session.commit()
    session.refresh(server)
    if "backup" in changed:
        try:
            from .server_patch import sync_server_schedules

            sync_server_schedules(server)
        except Exception:
            logger.warning("Could not sync backup schedule for server %s", server.id)
    return {"ok": True, "changed": changed, "server": _server_public(server)}


def _api_files_server(session: Session, server_id: int) -> Server:
    from ..services import host_files as hf
    from ..services.demo import demo_mode

    if demo_mode() or not hf.files_enabled():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Host Files is disabled")
    server = session.get(Server, server_id)
    if not server:
        raise HTTPException(404, detail="Server not found")
    if not hf.files_supported(server):
        raise HTTPException(400, detail="Host has no SSH identity for Files")
    return server


def _api_files_http(err) -> HTTPException:
    code = getattr(err, "code", "") or ""
    status_map = {"not_found": 404, "ssh": 502, "denied": 403, "escape": 400, "jail": 400}
    return HTTPException(status_map.get(code, 400), detail=getattr(err, "message", str(err)))


@router.get("/servers/{server_id}/files", summary="List a jail-relative directory (fleet)")
def api_files_list(
    server_id: int,
    p: str = "",
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services import host_files as hf
    from ..services.audit_write import make_audit_log
    from datetime import datetime as _dt

    auth.require(tok_svc.SCOPE_FILES)
    server = _api_files_server(session, server_id)
    try:
        listing = hf.list_dir(server, p, role=hf.ROLE_FLEET, identity=None)
    except hf.FilesError as e:
        raise _api_files_http(e) from e
    session.add(
        make_audit_log(
            user_id=auth.user_id,
            server_id=server.id,
            api_token_id=auth.token_id,
            api_token_name=auth.token_name,
            action="host_file_list",
            details=f"identity=fleet via=api dir={listing.get('rel') or '.'} count={len(listing.get('entries') or [])}",
            started_at=_dt.utcnow(),
            finished_at=_dt.utcnow(),
        )
    )
    session.commit()
    entries = []
    for e in listing.get("entries") or []:
        entries.append(
            {
                "name": e.get("name"),
                "rel": e.get("rel"),
                "kind": e.get("kind"),
                "size": e.get("size"),
                "secretish": e.get("secretish"),
                "escaped": e.get("escaped"),
            }
        )
    return {
        "jail": listing.get("jail"),
        "rel": listing.get("rel"),
        "truncated": listing.get("truncated"),
        "entries": entries,
    }


@router.get("/servers/{server_id}/files/download", summary="Download one file (fleet)")
def api_files_download(
    server_id: int,
    p: str = "",
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    import hashlib as _hashlib
    from datetime import datetime as _dt

    from ..services import host_files as hf
    from ..services.audit_write import make_audit_log

    auth.require(tok_svc.SCOPE_FILES)
    server = _api_files_server(session, server_id)
    if hf.is_secretish(p):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="secret_file")
    try:
        info = hf.stat_file(server, p, role=hf.ROLE_FLEET)
    except hf.FilesError as e:
        raise _api_files_http(e) from e
    hasher = _hashlib.sha256()
    nbytes = 0

    def gen():
        nonlocal nbytes
        try:
            for chunk in hf.iter_file(server, p, role=hf.ROLE_FLEET):
                hasher.update(chunk)
                nbytes += len(chunk)
                yield chunk
        finally:
            try:
                session.add(
                    make_audit_log(
                        user_id=auth.user_id,
                        server_id=server.id,
                        api_token_id=auth.token_id,
                        api_token_name=auth.token_name,
                        action="host_file_get",
                        details=f"identity=fleet via=api path={info.get('rel')} bytes={nbytes} sha256={hasher.hexdigest()}",
                        started_at=_dt.utcnow(),
                        finished_at=_dt.utcnow(),
                    )
                )
                session.commit()
            except Exception:
                pass

    filename = (info.get("rel") or "download").rsplit("/", 1)[-1]
    return StreamingResponse(
        gen(),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/servers/{server_id}/files", summary="Upload one file (fleet)")
async def api_files_upload(
    server_id: int,
    file: UploadFile = File(...),
    p: str = Form(""),
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from datetime import datetime as _dt

    from ..services import host_files as hf
    from ..services.audit_write import make_audit_log

    auth.require(tok_svc.SCOPE_FILES)
    server = _api_files_server(session, server_id)
    name = hf.sanitize_basename(file.filename or "upload.bin")
    try:
        result = hf.put_file(server, p, name, file.file, size=getattr(file, "size", None), role=hf.ROLE_FLEET)
    except hf.FilesError as e:
        raise _api_files_http(e) from e
    session.add(
        make_audit_log(
            user_id=auth.user_id,
            server_id=server.id,
            api_token_id=auth.token_id,
            api_token_name=auth.token_name,
            action="host_file_put",
            details=(
                f"identity=fleet via=api path={result['rel']} bytes={result['bytes']} "
                f"sha256={result['sha256']} overwrite={int(result['overwrite'])}"
            ),
            started_at=_dt.utcnow(),
            finished_at=_dt.utcnow(),
        )
    )
    session.commit()
    return {"ok": True, "rel": result["rel"], "bytes": result["bytes"], "sha256": result["sha256"], "overwrite": result["overwrite"]}


class FilesMkdirBody(BaseModel):
    p: str = ""
    name: str


class FilesRenameBody(BaseModel):
    p: str = ""
    src: str
    dest: str


@router.post("/servers/{server_id}/files/mkdir", summary="Create a directory (fleet)")
def api_files_mkdir(
    server_id: int,
    body: FilesMkdirBody,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from datetime import datetime as _dt

    from ..services import host_files as hf
    from ..services.audit_write import make_audit_log

    auth.require(tok_svc.SCOPE_FILES)
    server = _api_files_server(session, server_id)
    try:
        result = hf.mkdir(server, body.p, body.name, role=hf.ROLE_FLEET)
    except hf.FilesError as e:
        raise _api_files_http(e) from e
    session.add(
        make_audit_log(
            user_id=auth.user_id,
            server_id=server.id,
            api_token_id=auth.token_id,
            api_token_name=auth.token_name,
            action="host_file_mkdir",
            details=f"identity=fleet via=api path={result['rel']}",
            started_at=_dt.utcnow(),
            finished_at=_dt.utcnow(),
        )
    )
    session.commit()
    return {"ok": True, "rel": result["rel"]}


@router.post("/servers/{server_id}/files/rename", summary="Rename in the current directory (fleet)")
def api_files_rename(
    server_id: int,
    body: FilesRenameBody,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from datetime import datetime as _dt

    from ..services import host_files as hf
    from ..services.audit_write import make_audit_log

    auth.require(tok_svc.SCOPE_FILES)
    server = _api_files_server(session, server_id)
    try:
        result = hf.rename(server, body.p, body.src, body.dest, role=hf.ROLE_FLEET)
    except hf.FilesError as e:
        raise _api_files_http(e) from e
    session.add(
        make_audit_log(
            user_id=auth.user_id,
            server_id=server.id,
            api_token_id=auth.token_id,
            api_token_name=auth.token_name,
            action="host_file_rename",
            details=f"identity=fleet via=api from={result['from']} to={result['to']}",
            started_at=_dt.utcnow(),
            finished_at=_dt.utcnow(),
        )
    )
    session.commit()
    return {"ok": True, "from": result["from"], "to": result["to"]}


@router.delete("/servers/{server_id}/files", summary="Delete a file or empty directory (fleet)")
def api_files_delete(
    server_id: int,
    p: str = "",
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from datetime import datetime as _dt

    from ..services import host_files as hf
    from ..services.audit_write import make_audit_log

    auth.require(tok_svc.SCOPE_FILES)
    server = _api_files_server(session, server_id)
    try:
        result = hf.remove(server, p, role=hf.ROLE_FLEET)
    except hf.FilesError as e:
        raise _api_files_http(e) from e
    session.add(
        make_audit_log(
            user_id=auth.user_id,
            server_id=server.id,
            api_token_id=auth.token_id,
            api_token_name=auth.token_name,
            action="host_file_delete",
            details=f"identity=fleet via=api path={result['rel']}",
            started_at=_dt.utcnow(),
            finished_at=_dt.utcnow(),
        )
    )
    session.commit()
    return {"ok": True, "rel": result["rel"]}


@router.get("/servers/{server_id}/jobs", summary="List jobs for a server")
def list_server_jobs(
    server_id: int,
    limit: int = 25,
    status_filter: Optional[str] = None,
    job_type: Optional[str] = None,
    active_only: bool = False,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    auth.require(tok_svc.SCOPE_READ)
    server = session.get(Server, server_id)
    if not server:
        raise HTTPException(404, detail="Server not found")
    jobs = job_service.list_jobs_for_server(
        session,
        server_id,
        limit=limit,
        status=status_filter,
        job_type=job_type,
        active_only=active_only,
    )
    return {
        "server_id": server_id,
        "jobs": [job_service.job_public_dict(j) for j in jobs],
    }


@router.get("/jobs/{job_id}", summary="Get job")
def get_job(
    job_id: int,
    detail: bool = False,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    auth.require(tok_svc.SCOPE_READ)
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(404, detail="Job not found")
    return job_service.job_public_dict(job, detail=detail)


@router.get("/jobs", summary="List fleet jobs")
def list_jobs(
    server_id: Optional[int] = None,
    status_filter: Optional[str] = None,
    job_type: Optional[str] = None,
    active_only: bool = False,
    limit: int = 50,
    offset: int = 0,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    auth.require(tok_svc.SCOPE_READ)
    jobs = job_service.list_jobs(
        session,
        server_id=server_id,
        status=status_filter,
        job_type=job_type,
        active_only=active_only,
        limit=limit,
        offset=offset,
    )
    return {"jobs": [job_service.job_public_dict(j) for j in jobs]}


# ---------- Job triggers ----------


class JobCreateBody(BaseModel):
    job_type: str = Field(
        ...,
        description=(
            "backup | retention | os_patch | os_update_check | host_reboot | "
            "container_patch | container_update_check | container_start | container_stop | "
            "container_restart | container_redeploy | "
            "docker_stack_check | "
            "docker_stack_deploy | docker_stack_stop | docker_stack_start | "
            "docker_stack_restart | template_deploy | template_redeploy"
        ),
    )
    source_filter: Optional[str] = Field(
        None,
        description=(
            "Backup source name for backup. Compose project path for docker_stack_* jobs "
            "and for container_start, container_stop, container_restart, and container_redeploy."
        ),
    )
    service: Optional[str] = Field(
        None,
        description="Compose service name. Required for one-service start, stop, restart, and redeploy.",
    )
    os_steps: Optional[list[str]] = None


@router.post(
    "/servers/{server_id}/jobs",
    status_code=202,
    summary="Trigger a job",
    description="Requires scope `jobs` and matching feature:* if the token is feature-restricted.",
)
async def create_server_job(
    server_id: int,
    body: JobCreateBody,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    job_type = (body.job_type or "").strip().lower()
    server = session.get(Server, server_id)
    if not server:
        raise HTTPException(404, detail="Server not found")

    # Capability scope + token feature allowlist + server feature flag
    auth.require_job_access(server, job_type)

    os_steps = None
    if job_type == "os_patch":
        os_steps = os_patching.normalize_os_patch_steps(body.os_steps or None)
        if not os_steps:
            os_steps = ["update", "upgrade", "autoremove"]

    try:
        job = job_service.create_job_and_run(
            background_tasks,
            session,
            server,
            job_type,
            user_id=auth.user_id,
            source_filter=body.source_filter,
            os_steps=os_steps,
            service=body.service,
            api_token_id=auth.token_id,
            api_token_name=auth.token_name,
        )
    except ValueError as e:
        raise HTTPException(400, detail=str(e)[:200]) from e
    except job_service.BackupAlreadyRunning as e:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Backup already running",
                "job": job_service.job_public_dict(e.job),
            },
        )
    except job_service.JobAlreadyActive as e:
        blocking = (getattr(e.job, "job_type", None) or job_type)
        detail = (
            f"{blocking} already active for this server"
            if blocking != job_type
            else f"{job_type} already active for this server"
        )
        return JSONResponse(
            status_code=409,
            content={
                "detail": detail,
                "job": job_service.job_public_dict(e.job),
                "already_active": True,
            },
        )
    except RuntimeError as e:
        raise HTTPException(503, detail=str(e)[:200]) from e

    return JSONResponse(
        status_code=202,
        content={
            "job_id": job.id,
            "status": job.status,
            "job_type": job.job_type,
            "job": job_service.job_public_dict(job),
        },
    )


class DockerPruneBody(BaseModel):
    """Host Docker prune. Volumes are not accepted on this route."""

    prune_type: str = "both"


@router.post(
    "/servers/{server_id}/docker/prune",
    status_code=202,
    summary="Start a Docker prune job",
    description=(
        "Requires scope `edit`. prune_type is images, containers, both, or networks. "
        "both is dangling images and exited containers. Unused volumes are "
        "POST /docker/volumes with confirm true, not this job."
    ),
)
async def prune_docker(
    server_id: int,
    body: DockerPruneBody,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services.input_validation import PRUNE_API_TYPES, ValidationError, allowlist

    server = session.get(Server, server_id)
    if not server:
        raise HTTPException(404, detail="Server not found")
    auth.require(tok_svc.SCOPE_EDIT)
    auth.require_feature("docker")
    auth.require_server_feature(server, "docker")
    kind = (body.prune_type or "both").strip().lower()
    if kind == "volumes":
        raise HTTPException(
            status_code=400,
            detail=(
                "Volume prune is POST /api/v1/servers/{id}/docker/volumes "
                "with confirm true"
            ),
        )
    try:
        kind = allowlist(kind, PRUNE_API_TYPES, field="prune_type")
    except ValidationError as e:
        raise HTTPException(400, detail=str(e)) from e
    try:
        job = job_service.create_job_and_run(
            background_tasks,
            session,
            server,
            "docker_prune",
            user_id=auth.user_id,
            source_filter=kind,
            api_token_id=auth.token_id,
            api_token_name=auth.token_name,
        )
    except job_service.JobAlreadyActive as e:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "docker_prune already active for this server",
                "job": job_service.job_public_dict(e.job),
                "already_active": True,
            },
        )
    except ValueError as e:
        raise HTTPException(400, detail=str(e)[:200]) from e
    except RuntimeError as e:
        raise HTTPException(503, detail=str(e)[:200]) from e
    return JSONResponse(
        status_code=202,
        content={
            "job_id": job.id,
            "status": job.status,
            "job_type": job.job_type,
            "prune_type": kind,
            "job": job_service.job_public_dict(job),
        },
    )


def _exclusive_job(session: Session, server_id: int):
    from ..services.jobs_exclusive import EXCLUSIVE_CELERY_TYPES

    kinds = tuple(sorted(set(EXCLUSIVE_CELERY_TYPES) | {"backup"}))
    return session.exec(
        select(Job)
        .where(Job.server_id == int(server_id))
        .where(Job.status.in_(("pending", "running")))
        .where(Job.job_type.in_(kinds))
    ).first()


def _refuse_if_host_busy(session: Session, server_id: int) -> None:
    if _exclusive_job(session, server_id) is not None:
        raise HTTPException(
            status_code=409,
            detail="An exclusive job is already active on this host",
        )


@router.post(
    "/servers/{server_id}/docker/build-cache",
    summary="Prune Docker build cache",
    deprecated=True,
    description=(
        "Requires scope `edit`. Runs docker builder prune and docker buildx prune "
        "on the host. One audit row. Not a docker_prune job and not scheduled. "
        + SYNC_SENTENCE
    ),
)
def prune_build_cache(
    server_id: int,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services import docker_management as docker_svc
    from ..services.demo import http_403_if_demo
    from ..services.server_audit import record_server_audit

    server = session.get(Server, server_id)
    if not server:
        raise HTTPException(404, detail="Server not found")
    auth.require(tok_svc.SCOPE_EDIT)
    auth.require_feature("docker")
    auth.require_server_feature(server, "docker")
    http_403_if_demo("docker_write")
    _refuse_if_host_busy(session, server.id)
    try:
        result = docker_svc.prune_build_cache(server)
    except Exception as exc:
        result = {"success": False, "output": str(exc)[:500]}
    ok = bool(result.get("success"))
    output = str(result.get("output") or "")[:1500]
    audit = record_server_audit(
        session,
        server_id=server.id,
        user_id=auth.user_id,
        action="docker_build_cache_prune",
        status="success" if ok else "failed",
        message=output or ("Build cache pruned" if ok else "Build cache prune failed"),
        api_token_id=auth.token_id,
        api_token_name=auth.token_name,
        client_ip=auth.client_ip,
    )
    session.commit()
    return {
        "ok": ok,
        "audit_id": audit.id,
        "output": output,
    }


class VolumePruneBody(BaseModel):
    """Unused Docker volumes. Not a docker_prune job and not scheduled."""

    confirm: bool = Field(False, deprecated=True, description=CONFIRM_SENTENCE)
    dry_run: bool = False


@router.post(
    "/servers/{server_id}/docker/volumes",
    summary="Prune unused Docker volumes",
    deprecated=True,
    description=(
        "A dry run needs scope `edit`. It lists dangling volumes and sizes and deletes nothing. "
        "That set can differ slightly from what docker volume prune -f removes "
        "on newer Docker versions, and there is a small time gap between the dry run and the delete. "
        "It is not an exact match. confirm is not required for a dry run. "
        "confirm true also needs scopes `destructive` and `approval_skip`, then runs docker volume prune -f. "
        "edit does not include destructive. destructive does not include approval_skip. "
        "A confirm without those scopes is HTTP 403 and does not name the volumes. "
        "Without approval_skip, POST /destructive-jobs creates a pending job and does not delete. "
        "The delete writes one audit row with source, deleted names, bytes reclaimed, and the scope. "
        "Not a docker_prune job and not scheduled. "
        "The host page queues a separate docker_prune job. Hosted prune_volumes "
        "calls this route. Adapter 0.4.4 does not list that tool. "
        "The unreleased 0.4.5 line does. "
        "Agents should dry-run first and get a human's OK before confirm true. "
        + SYNC_SENTENCE
        + " "
        + CONFIRM_SENTENCE
    ),
)
def prune_volumes(
    server_id: int,
    body: VolumePruneBody,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services import docker_management as docker_svc
    from ..services.demo import http_403_if_demo
    from ..services.server_audit import record_server_audit

    server = session.get(Server, server_id)
    if not server:
        raise HTTPException(404, detail="Server not found")
    auth.require(tok_svc.SCOPE_EDIT)
    auth.require_feature("docker")
    auth.require_server_feature(server, "docker")
    http_403_if_demo("docker_write")
    _refuse_if_host_busy(session, server.id)
    if body.dry_run:
        try:
            listed = docker_svc.list_dangling_volumes(server)
        except Exception as exc:
            listed = {"success": False, "output": str(exc)[:500], "volumes": []}
        return {
            "ok": bool(listed.get("success")),
            "dry_run": True,
            "volumes": listed.get("volumes") or [],
            "output": str(listed.get("output") or "")[:1500],
        }
    if body.confirm is not True:
        raise HTTPException(status_code=400, detail="confirm must be true")
    auth.require(tok_svc.SCOPE_DESTRUCTIVE)
    auth.require(tok_svc.SCOPE_APPROVAL_SKIP)
    try:
        result = docker_svc.prune_unused(server, prune_type="volumes")
    except Exception as exc:
        result = {"success": False, "output": str(exc)[:500]}
    ok = bool(result.get("success"))
    output = str(result.get("output") or "")[:1500]
    source = volume_prune_source.get()
    details = docker_svc.volume_prune_audit_details(source, output)
    details["scope"] = tok_svc.SCOPE_DESTRUCTIVE
    names = details["volumes"]
    reclaimed = details["bytes_reclaimed"]
    audit = record_server_audit(
        session,
        server_id=server.id,
        user_id=auth.user_id,
        action="docker_volume_prune",
        status="success" if ok else "failed",
        message=output or ("Unused volumes pruned" if ok else "Volume prune failed"),
        details=details,
        api_token_id=auth.token_id,
        api_token_name=auth.token_name,
        client_ip=auth.client_ip,
    )
    session.commit()
    return {
        "ok": ok,
        "dry_run": False,
        "audit_id": audit.id,
        "output": output,
        "volumes": names,
        "bytes_reclaimed": reclaimed,
    }


class DestructiveJobBody(BaseModel):
    """A proposal. Does not delete. A person approves the job."""

    action: str = "volume_prune"
    idempotency_key: str | None = None


@router.post(
    "/servers/{server_id}/destructive-jobs",
    summary="Propose a destructive job",
    description=(
        "Requires scope edit. Creates a pending job and does not delete. "
        "A person approves it on the Jobs page. "
        "action is volume_prune. "
        "An optional idempotency_key returns the same job instead of starting another. "
        "Immediate delete stays on POST /docker/volumes and needs destructive and approval_skip."
    ),
)
def create_destructive_job(
    server_id: int,
    body: DestructiveJobBody,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services import destructive_jobs
    from ..services.demo import http_403_if_demo

    server = session.get(Server, server_id)
    if not server:
        raise HTTPException(404, detail="Server not found")
    auth.require(tok_svc.SCOPE_EDIT)
    auth.require_feature("docker")
    auth.require_server_feature(server, "docker")
    http_403_if_demo("docker_write")
    try:
        job, created = destructive_jobs.create_proposal(
            session,
            server,
            action=body.action,
            idempotency_key=body.idempotency_key,
            token_id=auth.token_id,
            token_name=auth.token_name,
        )
    except destructive_jobs.DestructiveJobError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    payload = destructive_jobs.public_job(job)
    if created:
        return JSONResponse(status_code=202, content=payload)
    return payload


class MoveCreateBody(BaseModel):
    """Stop-first Move. Leftover on the source is always stopped. No undo."""

    dest_server_id: int
    project: str = Field(..., description="Compose project name. Not a filesystem path.")
    confirm: bool = Field(False, deprecated=True, description=CONFIRM_SENTENCE)


@router.post(
    "/servers/{server_id}/moves",
    status_code=202,
    summary="Start a Move",
    description=(
        "Requires scope jobs, feature:docker when the token is feature-restricted, "
        "and the docker flag on source and destination. confirm must be true. "
        "The herder Move flag still gates this route. Hosted MCP start_move calls "
        "this route. There is no undo. "
        + CONFIRM_SENTENCE
    ),
)
def create_server_move(
    server_id: int,
    body: MoveCreateBody,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services.service_migrate import host_lock as host_lock_svc

    if not host_lock_svc.migrate_surface_allowed():
        raise HTTPException(status_code=404, detail="Service migration is off")
    if body.confirm is not True:
        raise HTTPException(status_code=400, detail="confirm must be true")

    source = session.get(Server, server_id)
    dest = session.get(Server, int(body.dest_server_id))
    if not source or not dest:
        raise HTTPException(status_code=404, detail="Server not found")

    auth.require(tok_svc.SCOPE_JOBS)
    auth.require_feature("docker")
    auth.require_server_feature(source, "docker")
    auth.require_server_feature(dest, "docker")
    try:
        project = host_lock_svc.compose_project_name(body.project)
    except host_lock_svc.HostLockError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    if int(source.id) == int(dest.id):
        raise HTTPException(status_code=400, detail="destination must differ from source")

    try:
        job = job_service.enqueue_service_migrate(
            int(source.id),
            int(dest.id),
            project,
            user_id=auth.user_id,
            leftover="stopped",
            api_token_id=auth.token_id,
            api_token_name=auth.token_name,
            client_ip=auth.client_ip,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)[:200]) from exc
    except host_lock_svc.HostLockError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except job_service.JobAlreadyActive as exc:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "A stack or backup job is already running on source or dest",
                "job": job_service.job_public_dict(exc.job),
                "already_active": True,
            },
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)[:200]) from exc

    return JSONResponse(
        status_code=202,
        content={
            "job_id": job.id,
            "status": job.status,
            "job_type": "service_migrate",
            "project": project,
            "leftover": "stopped",
            "job": job_service.job_public_dict(job),
            "already_active": False,
        },
    )


# ---------- LAN Discovery (saved ranges only) ----------


class DiscoveryScanBody(BaseModel):
    """Start a scan of the ranges saved on this LAN Discovery integration."""

    confirm: bool = Field(False, deprecated=True, description=CONFIRM_SENTENCE)
    intensity: str = "discovery"

    model_config = {"extra": "forbid"}


def _discovery_or_404(session: Session, integration_id: int):
    from ..services.nmap.public_api import load_nmap

    row = load_nmap(session, integration_id)
    if row is None:
        raise HTTPException(status_code=404, detail="LAN Discovery integration not found")
    return row


@router.get(
    "/discovery",
    summary="List LAN Discovery integrations",
    description=(
        "Saved ranges and the latest scan for each LAN Discovery integration. "
        "Scope read. No credentials and no script output."
    ),
)
def list_discovery(
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services.nmap.public_api import list_payload

    auth.require(tok_svc.SCOPE_READ)
    return list_payload(session)


@router.get(
    "/discovery/{integration_id}",
    summary="Read one LAN Discovery integration",
    description="Recent scans and a short device list. Scope read.",
)
def get_discovery(
    integration_id: int,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services.nmap.public_api import detail_payload

    auth.require(tok_svc.SCOPE_READ)
    row = _discovery_or_404(session, integration_id)
    return detail_payload(session, row)


@router.get(
    "/discovery/{integration_id}/runs/{run_id}",
    summary="Read one LAN Discovery scan",
    description="One scan row. Scope read. No artifact path and no script output.",
)
def get_discovery_run(
    integration_id: int,
    run_id: int,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..models import NmapScanRun
    from ..services.nmap.public_api import run_public

    auth.require(tok_svc.SCOPE_READ)
    _discovery_or_404(session, integration_id)
    run = session.get(NmapScanRun, int(run_id))
    if run is None or int(run.integration_id) != int(integration_id):
        raise HTTPException(status_code=404, detail="Scan not found")
    return {"run": run_public(run)}


@router.post(
    "/discovery/{integration_id}/scans",
    status_code=202,
    summary="Start a LAN Discovery scan",
    description=(
        "Scope jobs. confirm must be true. Targets are the ranges saved on "
        "this integration. The body cannot set targets or vulnerability scripts. "
        "Hosted MCP start_discovery calls this route. "
        + CONFIRM_SENTENCE
    ),
)
def create_discovery_scan(
    integration_id: int,
    body: DiscoveryScanBody,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services.audit_write import make_audit_log
    from ..services.demo import http_403_if_demo
    from ..services.nmap.argv import INTENSITIES
    from ..services.nmap.public_api import queue_saved_scan, run_public

    http_403_if_demo("nmap")
    auth.require_unrestricted_jobs(
        "LAN Discovery scans need a jobs token with no feature:* limit."
    )
    if body.confirm is not True:
        raise HTTPException(status_code=400, detail="confirm must be true")
    row = _discovery_or_404(session, integration_id)
    try:
        job, run, cidrs = queue_saved_scan(
            session,
            row,
            intensity=body.intensity,
            user_id=auth.user_id,
        )
    except ValueError as exc:
        code = str(exc)
        if code == "disabled":
            raise HTTPException(status_code=400, detail="LAN Discovery is off") from exc
        if code == "no_ranges":
            raise HTTPException(
                status_code=400,
                detail="No scan ranges are saved",
            ) from exc
        if code == "bad_intensity":
            allowed = ", ".join(INTENSITIES)
            raise HTTPException(
                status_code=400,
                detail=f"intensity must be one of {allowed}",
            ) from exc
        raise HTTPException(status_code=400, detail=code[:200]) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)[:200]) from exc
    except Exception as exc:
        logger.error("discovery scan enqueue failed: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail=str(exc)[:200]) from exc

    session.add(
        make_audit_log(
            action="nmap_scan_queued",
            user_id=auth.user_id,
            api_token_id=auth.token_id,
            api_token_name=auth.token_name,
            client_ip=auth.client_ip,
            details=(
                f"job={job.id} run={run.id} intensity={run.intensity} "
                f"integration={row.id}"
            ),
        )
    )
    session.commit()
    return JSONResponse(
        status_code=202,
        content={
            "job_id": job.id,
            "run_id": run.id,
            "status": job.status,
            "job_type": job.job_type,
            "intensity": run.intensity,
            "targets": cidrs,
            "run": run_public(run),
            "job": job_service.job_public_dict(job),
        },
    )


class DiscoveryDevicePatch(BaseModel):
    """Rename a device, or set known, new, or ignored."""

    display_name: str | None = None
    state: str | None = None

    model_config = {"extra": "forbid"}


class ReplaceStaleMacBody(BaseModel):
    """Ignore one stale MAC row and copy its custom fields onto this device."""

    stale_device_id: int

    model_config = {"extra": "forbid"}


class DiscoveryLinkBody(BaseModel):
    """Link a discovery device to a fleet server."""

    server_id: int

    model_config = {"extra": "forbid"}


class DiscoveryDeviceScanBody(BaseModel):
    """Scan one device that already sits inside the saved ranges."""

    confirm: bool = Field(False, deprecated=True, description=CONFIRM_SENTENCE)
    intensity: str = "deep"

    model_config = {"extra": "forbid"}


def _device_error(exc: ValueError) -> HTTPException:
    code = str(exc)
    table = {
        "missing": (404, "Device not found"),
        "linked": (400, "Unlink from the fleet server before purging"),
        "unlink_first": (400, "unlink before marking new"),
        "bad_state": (400, "state must be one of known, new, ignored"),
        "bad_filter": (400, "state must be one of new, known, linked, ignored, stale"),
        "bad_limit": (400, "limit must be from 1 to 200"),
        "bad_offset": (400, "offset must be 0 or greater"),
        "server": (400, "server not found"),
        "disabled": (400, "LAN Discovery is off"),
        "no_ranges": (400, "No scan ranges are saved"),
        "outside_ranges": (400, "This device is outside the saved ranges"),
        "not_a_nic_change": (400, "That row is not a stale MAC for this device"),
    }
    if code == "bad_intensity":
        from ..services.nmap.argv import INTENSITIES

        allowed = ", ".join(INTENSITIES)
        return HTTPException(status_code=400, detail=f"intensity must be one of {allowed}")
    status_code, detail = table.get(code, (400, code[:200]))
    return HTTPException(status_code=status_code, detail=detail)


def _device_caller(auth: ApiAuth) -> dict[str, Any]:
    return {
        "user_id": auth.user_id,
        "api_token_id": auth.token_id,
        "api_token_name": auth.token_name,
        "client_ip": auth.client_ip,
    }


@router.get(
    "/discovery/{integration_id}/devices",
    summary="List LAN Discovery devices",
    description=(
        "Paged device list. state is new, known, linked, ignored, or stale. "
        "Scope read. No MAC, notes, or script output."
    ),
)
def list_discovery_devices(
    integration_id: int,
    state: str | None = None,
    limit: int = 50,
    offset: int = 0,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services.nmap.public_api import devices_page

    auth.require(tok_svc.SCOPE_READ)
    row = _discovery_or_404(session, integration_id)
    try:
        return devices_page(session, row, state=state, limit=limit, offset=offset)
    except ValueError as exc:
        raise _device_error(exc) from exc


@router.patch(
    "/discovery/{integration_id}/devices/{device_id}",
    summary="Rename a LAN Discovery device or set its state",
    description=(
        "Scope edit. display_name sets the operator name and leaves kind and "
        "map role alone. state is known, new, or ignored. A linked device "
        "cannot be marked new."
    ),
)
def patch_discovery_device(
    integration_id: int,
    device_id: int,
    body: DiscoveryDevicePatch,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services.nmap.public_api import rename_device, set_device_operator_state

    auth.require(tok_svc.SCOPE_EDIT)
    if "display_name" not in body.model_fields_set and "state" not in body.model_fields_set:
        raise HTTPException(status_code=400, detail="Pass display_name or state")
    row = _discovery_or_404(session, integration_id)
    who = _device_caller(auth)
    try:
        payload: dict[str, Any] = {}
        if "display_name" in body.model_fields_set:
            payload = rename_device(
                session,
                row,
                device_id,
                body.display_name or "",
                **who,
            )
        if "state" in body.model_fields_set:
            payload = set_device_operator_state(
                session,
                row,
                device_id,
                body.state or "",
                **who,
            )
    except ValueError as exc:
        raise _device_error(exc) from exc
    return payload


@router.post(
    "/discovery/{integration_id}/devices/{device_id}/replace-stale-mac",
    summary="Replace a stale MAC with this device",
    description=(
        "Scope edit. Marks the stale row ignored and copies its display name, "
        "kind override, and notes onto this MAC. One audit row. "
        "Does not merge the rows by itself."
    ),
)
def replace_discovery_stale_mac(
    integration_id: int,
    device_id: int,
    body: ReplaceStaleMacBody,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services.nmap.public_api import replace_stale_mac_action

    auth.require(tok_svc.SCOPE_EDIT)
    row = _discovery_or_404(session, integration_id)
    try:
        return replace_stale_mac_action(
            session,
            row,
            device_id,
            int(body.stale_device_id),
            **_device_caller(auth),
        )
    except ValueError as exc:
        raise _device_error(exc) from exc


@router.post(
    "/discovery/{integration_id}/devices/{device_id}/ignore",
    summary="Hide a LAN Discovery device",
    description="Scope edit. Sets state ignored.",
)
def ignore_discovery_device(
    integration_id: int,
    device_id: int,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services.nmap.public_api import ignore_device

    auth.require(tok_svc.SCOPE_EDIT)
    row = _discovery_or_404(session, integration_id)
    try:
        return ignore_device(session, row, device_id, **_device_caller(auth))
    except ValueError as exc:
        raise _device_error(exc) from exc


@router.post(
    "/discovery/{integration_id}/devices/{device_id}/unignore",
    summary="Show a LAN Discovery device again",
    description="Scope edit. Marks the device known. A linked device stays linked.",
)
def unignore_discovery_device(
    integration_id: int,
    device_id: int,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services.nmap.public_api import unignore_device

    auth.require(tok_svc.SCOPE_EDIT)
    row = _discovery_or_404(session, integration_id)
    try:
        return unignore_device(session, row, device_id, **_device_caller(auth))
    except ValueError as exc:
        raise _device_error(exc) from exc


@router.post(
    "/discovery/{integration_id}/devices/{device_id}/link",
    summary="Link a LAN Discovery device to a fleet server",
    description="Scope edit. Body is server_id.",
)
def link_discovery_device(
    integration_id: int,
    device_id: int,
    body: DiscoveryLinkBody,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services.nmap.public_api import link_device_to_server

    auth.require(tok_svc.SCOPE_EDIT)
    row = _discovery_or_404(session, integration_id)
    try:
        return link_device_to_server(
            session,
            row,
            device_id,
            body.server_id,
            **_device_caller(auth),
        )
    except ValueError as exc:
        raise _device_error(exc) from exc


@router.post(
    "/discovery/{integration_id}/devices/{device_id}/unlink",
    summary="Unlink a LAN Discovery device",
    description="Scope edit. The device becomes known.",
)
def unlink_discovery_device(
    integration_id: int,
    device_id: int,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services.nmap.public_api import unlink_device_from_server

    auth.require(tok_svc.SCOPE_EDIT)
    row = _discovery_or_404(session, integration_id)
    try:
        return unlink_device_from_server(session, row, device_id, **_device_caller(auth))
    except ValueError as exc:
        raise _device_error(exc) from exc


@router.delete(
    "/discovery/{integration_id}/devices/{device_id}",
    summary="Purge one LAN Discovery device",
    description=(
        "Scope edit. confirm=true is required. A linked device is refused. "
        "There is no undo. "
        + CONFIRM_SENTENCE
    ),
)
def delete_discovery_device(
    integration_id: int,
    device_id: int,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
    confirm: bool = Query(False, deprecated=True, description=CONFIRM_SENTENCE),
):
    from ..services.nmap.public_api import purge_one_device

    auth.require(tok_svc.SCOPE_EDIT)
    if confirm is not True:
        raise HTTPException(status_code=400, detail="confirm must be true")
    row = _discovery_or_404(session, integration_id)
    try:
        return purge_one_device(session, row, device_id, **_device_caller(auth))
    except ValueError as exc:
        raise _device_error(exc) from exc


@router.post(
    "/discovery/{integration_id}/devices/purge-stale",
    summary="Purge offline LAN Discovery devices",
    description=(
        "Scope edit. confirm=true is required. Removes devices in the stale "
        "state. Linked devices stay. There is no undo. "
        + CONFIRM_SENTENCE
    ),
)
def purge_stale_discovery_devices(
    integration_id: int,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
    confirm: bool = Query(False, deprecated=True, description=CONFIRM_SENTENCE),
):
    from ..services.nmap.public_api import purge_stale_devices

    auth.require(tok_svc.SCOPE_EDIT)
    if confirm is not True:
        raise HTTPException(status_code=400, detail="confirm must be true")
    row = _discovery_or_404(session, integration_id)
    try:
        return purge_stale_devices(session, row, **_device_caller(auth))
    except ValueError as exc:
        raise _device_error(exc) from exc


@router.post(
    "/discovery/{integration_id}/devices/{device_id}/scans",
    status_code=202,
    summary="Scan one LAN Discovery device",
    description=(
        "Scope jobs. confirm must be true. The device address must sit inside "
        "the ranges saved on this integration. Vulnerability scripts stay off. "
        "Hosted MCP scan_discovery_device calls this route. "
        + CONFIRM_SENTENCE
    ),
)
def create_discovery_device_scan(
    integration_id: int,
    device_id: int,
    body: DiscoveryDeviceScanBody,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services.audit_write import make_audit_log
    from ..services.demo import http_403_if_demo
    from ..services.nmap.public_api import queue_device_scan, run_public

    http_403_if_demo("nmap")
    auth.require_unrestricted_jobs(
        "LAN Discovery scans need a jobs token with no feature:* limit."
    )
    if body.confirm is not True:
        raise HTTPException(status_code=400, detail="confirm must be true")
    row = _discovery_or_404(session, integration_id)
    try:
        job, run, ip = queue_device_scan(
            session,
            row,
            device_id,
            intensity=body.intensity,
            user_id=auth.user_id,
        )
    except ValueError as exc:
        raise _device_error(exc) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)[:200]) from exc
    except Exception as exc:
        logger.error("discovery device scan enqueue failed: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail=str(exc)[:200]) from exc

    session.add(
        make_audit_log(
            action="nmap_device_scan_queued",
            user_id=auth.user_id,
            api_token_id=auth.token_id,
            api_token_name=auth.token_name,
            client_ip=auth.client_ip,
            details=(
                f"device={device_id} ip={ip[:64]} job={job.id} "
                f"run={run.id} intensity={run.intensity} integration={row.id}"
            ),
        )
    )
    session.commit()
    return JSONResponse(
        status_code=202,
        content={
            "job_id": job.id,
            "run_id": run.id,
            "status": job.status,
            "job_type": job.job_type,
            "intensity": run.intensity,
            "targets": [ip],
            "run": run_public(run),
            "job": job_service.job_public_dict(job),
        },
    )


# ---------- Fleet maintenance ----------


class StaleCleanupBody(BaseModel):
    dry_run: bool = False


@router.post(
    "/maintenance/stale-data-cleanup",
    status_code=202,
    summary="Queue stale data cleanup",
    description=(
        "Fleet purge of old jobs, audit rows, and optional nmap runs. "
        "Requires scope admin. A jobs token is not enough. "
        "A feature-restricted token is refused. "
        "Not an MCP tool. The audit row records this token and the client IP."
    ),
)
def api_queue_stale_data_cleanup(
    body: StaleCleanupBody,
    session: Session = Depends(get_session),
    auth: ApiAuth = Depends(get_api_auth),
):
    from ..services import stale_data_cleanup as sdc

    auth.require(tok_svc.SCOPE_ADMIN)
    if tok_svc.feature_keys_allowed(auth.scopes) is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Stale data cleanup needs an admin token with no feature:* limit. "
                "Feature-restricted tokens cannot purge fleet history."
            ),
        )
    try:
        job = sdc.enqueue_stale_data_cleanup(
            session,
            user_id=auth.user_id,
            api_token_id=auth.token_id,
            api_token_name=auth.token_name,
            client_ip=auth.client_ip,
            dry_run=bool(body.dry_run),
        )
    except Exception as e:
        raise HTTPException(503, detail=str(e)[:200]) from e
    return {
        "job_id": job.id,
        "status": job.status,
        "job_type": job.job_type,
        "dry_run": bool(body.dry_run),
    }


# ---------- Token admin (session cookie / JWT, admin only) ----------


class TokenCreateBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    scopes: Optional[list[str]] = Field(
        None,
        description="read, jobs, edit, files, feature:backup, feature:os, feature:docker",
    )
    allowed_cidrs: Optional[list[str]] = Field(
        None,
        description="Optional IP/CIDR allowlist, e.g. [\"10.0.0.0/8\", \"192.168.1.10\"]",
    )
    expires_at: Optional[datetime] = Field(
        None,
        description="Optional UTC expiry (ISO-8601). Omit or null = never expires.",
    )
    expires_preset: Optional[str] = Field(
        None,
        description="Optional relative expiry: none | 30d | 90d | custom (uses expires_at).",
    )


@router.get("/tokens", summary="List API tokens (admin session)")
def admin_list_tokens(
    status: Optional[str] = "all",
    session: Session = Depends(get_session),
    user: User = Depends(get_admin_user),
):
    """List tokens. status: active | revoked | all (default all for API completeness).

    Soft-revoked rows are retained for audit trail; they never disappear from the DB.
    """
    filt = tok_svc.normalize_token_list_status(status)
    # API default historically returned everything; keep that when status omitted
    if status is None or str(status).strip() == "":
        filt = "all"
    rows = tok_svc.list_api_tokens(session, status=filt)
    counts = tok_svc.count_api_tokens_by_status(session)
    return {
        "status": filt,
        "counts": counts,
        "tokens": [tok_svc.token_public_dict(t) for t in rows],
    }


@router.post("/tokens", status_code=201, summary="Create API token (admin session)")
def admin_create_token(
    body: TokenCreateBody,
    session: Session = Depends(get_session),
    user: User = Depends(get_admin_user),
):
    from ..services.demo import DemoBlocked, http_403_if_demo

    http_403_if_demo("api_token")
    try:
        expires = tok_svc.resolve_expires_at(
            expires_preset=body.expires_preset,
            expires_at=body.expires_at,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    try:
        row, plain = tok_svc.create_api_token(
            session,
            name=body.name,
            created_by=user,
            scopes=body.scopes,
            allowed_cidrs=body.allowed_cidrs,
            expires_at=expires,
        )
    except DemoBlocked as e:
        raise HTTPException(status_code=403, detail=e.message) from e
    except tok_svc.ScopeExceedsRole as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    from ..services.admin_alerts import notify_api_token_created

    notify_api_token_created(
        session,
        actor=user,
        token_id=int(row.id),
        name=row.name,
    )
    from ..services.password_reset import configured_public_origin

    return {
        "token": tok_svc.token_public_dict(row),
        "secret": plain,
        "mcp_snippet": tok_svc.mcp_client_snippet(
            public_url=configured_public_origin(),
            token_secret=plain,
        ),
        "warning": "Store this secret now; it cannot be retrieved again.",
    }


@router.delete("/tokens/{token_id}", summary="Revoke API token (admin session)")
def admin_revoke_token(
    token_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_admin_user),
):
    row = tok_svc.get_api_token(session, token_id)
    if not row:
        raise HTTPException(404, detail="Token not found")
    tok_svc.revoke_api_token(session, row)
    return {"ok": True, "token": tok_svc.token_public_dict(row)}
