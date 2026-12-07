"""Settings UI: general · fleet · PiHerder backup · API tokens.

HTTP layer only. Persistence: app_settings; archives: herder_backup; fleet apply: update_check_config.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from urllib.parse import urlencode, urlparse

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlmodel import Session
from starlette.concurrency import run_in_threadpool

from .. import templates as templates_mod
from ..database import get_session
from ..models import User
from ..security.auth import (
    ROLE_ADMIN,
    cookie_auth_kwargs,
    cookie_delete_kwargs,
    create_access_token,
    decode_token_payload,
    get_admin_user,
    get_current_user,
    user_role,
)
from ..services import api_tokens as tok_svc
from ..services import app_settings as app_cfg
from ..services import password_policy as pwpol
from ..services import herder_backup as hb
from ..services import stack_health as stack_svc
from ..services import update_check_config as ucc
from ..services.audit_write import make_audit_log
from ..services.markdown_lite import load_repo_markdown, markdown_to_html
from ..services.scheduler import (
    HERDER_SCHEDULE_JOB_ID,
    STACK_HEALTH_INTERVAL_MIN,
    STALE_DATA_CLEANUP_JOB_ID,
    sync_all_server_cron_jobs,
    sync_herder_backup_schedule,
    sync_stale_data_cleanup_schedule,
)
from ..services import stale_data_cleanup as sdc

router = APIRouter(tags=["settings"])

_TABS = frozenset({"general", "fleet", "backup", "status", "api", "alerts", "demo"})


def _backup_copy_rows(
    *,
    drive_saved: bool,
    smb_saved: bool,
    drive_email: str,
    drive_folder: str,
    drive_schedule: str,
    drive_kind: str,
    drive_has_token: bool,
    smb_host: str,
    smb_share: str,
    smb_path: str,
    smb_user: str,
    smb_guest: bool,
    smb_has_password: bool,
    smb_schedule: str,
    onedrive_saved: bool = False,
    onedrive_email: str = "",
    onedrive_folder: str = "",
    onedrive_schedule: str = "",
    onedrive_kind: str = "",
    onedrive_has_token: bool = False,
) -> list[dict]:
    """One card row per destination that is actually saved."""
    rows: list[dict] = []
    if drive_saved:
        who = drive_email or ("signed in" if drive_has_token else "not connected")
        rows.append({
            "provider": "drive",
            "title": "Google Drive",
            "who": who,
            "where": "folder " + (drive_folder or "PiHerder"),
            "schedule": drive_schedule,
            "label": drive_email or drive_folder or "Google Drive",
            "can_test": drive_kind == "oauth" and drive_has_token,
            "can_remove": True,
        })
    if smb_saved:
        where = f"{smb_host}/{smb_share}"
        if smb_path:
            where = f"{where}/{smb_path}"
        rows.append({
            "provider": "smb",
            "title": "LAN NAS / SMB",
            "who": "no login" if smb_guest else (smb_user or "account missing"),
            "where": where,
            "schedule": smb_schedule,
            "label": where,
            "can_test": bool(smb_guest or smb_has_password),
            "can_remove": True,
        })
    if onedrive_saved:
        who = onedrive_email or ("signed in" if onedrive_has_token else "not connected")
        rows.append({
            "provider": "onedrive",
            "title": "OneDrive",
            "who": who,
            "where": "folder " + (onedrive_folder or "PiHerder"),
            "schedule": onedrive_schedule,
            "label": onedrive_email or onedrive_folder or "OneDrive",
            "can_test": onedrive_kind == "oauth" and onedrive_has_token,
            "can_remove": True,
        })
    return rows


def _form_on(value: Optional[str]) -> bool:
    return value in ("1", "on", "true")


def _oidc_redirect_uri() -> str:
    from ..services import oidc_svc as oidc

    return oidc.public_redirect_uri()


def _oidc_role_map_rows(cfg: dict) -> list[dict[str, str]]:
    """Parse stored role map JSON into sorted rows for Settings UI."""
    raw = (cfg or {}).get("oidc_role_map") or "{}"
    if isinstance(raw, dict):
        data = raw
    else:
        try:
            data = json.loads(raw) if str(raw).strip() else {}
        except json.JSONDecodeError:
            data = {}
    if not isinstance(data, dict):
        return []
    rows: list[dict[str, str]] = []
    for k, v in data.items():
        group = str(k).strip()
        role = str(v).strip().lower()
        if not group:
            continue
        if role not in ("admin", "operator", "viewer"):
            role = "viewer"
        rows.append({"group": group, "role": role})
    rows.sort(key=lambda r: r["group"].lower())
    return rows


def _scopes_from_form(
    scope_read: Optional[str],
    scope_jobs: Optional[str],
    scope_edit: Optional[str],
    scope_files: Optional[str],
    scope_admin: Optional[str],
    scope_feature_backup: Optional[str],
    scope_feature_os: Optional[str],
    scope_feature_docker: Optional[str],
    scope_destructive: Optional[str] = None,
    scope_approval_skip: Optional[str] = None,
) -> list[str]:
    scopes: list[str] = []
    for flag, scope in (
        (scope_read, "read"),
        (scope_jobs, "jobs"),
        (scope_edit, "edit"),
        (scope_files, "files"),
        (scope_admin, "admin"),
        (scope_destructive, "destructive"),
        (scope_approval_skip, "approval_skip"),
        (scope_feature_backup, "feature:backup"),
        (scope_feature_os, "feature:os"),
        (scope_feature_docker, "feature:docker"),
    ):
        if _form_on(flag):
            scopes.append(scope)
    return scopes or ["read", "jobs"]


TOKEN_SECRET_COOKIE = "api_token_once"
TOKEN_SECRET_FLASH_MINUTES = 5


def _set_token_secret_flash(response: RedirectResponse, user_id: int, secret: str) -> None:
    """HttpOnly one-shot cookie. The secret never goes on the redirect URL."""
    token = create_access_token(
        {"sub": str(user_id), "ats": True, "secret": secret},
        expires_delta=timedelta(minutes=TOKEN_SECRET_FLASH_MINUTES),
    )
    response.set_cookie(
        TOKEN_SECRET_COOKIE,
        token,
        **cookie_auth_kwargs(max_age=TOKEN_SECRET_FLASH_MINUTES * 60),
    )


def _read_token_secret_flash(request: Request, user: User) -> Optional[str]:
    raw = request.cookies.get(TOKEN_SECRET_COOKIE)
    if not raw:
        return None
    payload = decode_token_payload(raw)
    if not payload or not payload.get("ats"):
        return None
    try:
        if int(payload.get("sub")) != int(user.id):
            return None
    except (TypeError, ValueError):
        return None
    secret = str(payload.get("secret") or "").strip()
    return secret or None


def _settings_url(tab: str = "general", **params) -> str:
    t = (tab or "general").strip().lower()
    if t not in _TABS:
        t = "general"
    q = {"tab": t}
    for k, v in params.items():
        if v is not None:
            q[k] = str(v)
    return f"/herder-backups?{urlencode(q)}"


def _scheduler():
    """Lazy import avoids circular deps with main lifespan."""
    from ..main import HAS_SCHEDULER, scheduler

    return scheduler, HAS_SCHEDULER


@router.get("/herder-backups", response_class=HTMLResponse)
async def settings_page(
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    scheduler, has_sched = _scheduler()
    backups = hb.list_backups()
    cfg = app_cfg.load_settings()
    schedule_status = "disabled"
    next_run = None
    if has_sched and scheduler and cfg.get("schedule_enabled"):
        job = scheduler.get_job(HERDER_SCHEDULE_JOB_ID)
        if job:
            schedule_status = "enabled"
            nr = getattr(job, "next_run_time", None)
            if nr:
                next_run = app_cfg.format_datetime_in_app_tz(nr)

    is_admin = user_role(user) == ROLE_ADMIN
    api_token_rows = []
    api_token_counts = {"active": 0, "revoked": 0, "all": 0}
    api_token_status = tok_svc.normalize_token_list_status(
        request.query_params.get("token_status")
    )
    api_docs_html = ""
    api_meta = None
    if is_admin:
        try:
            api_token_counts = tok_svc.count_api_tokens_by_status(session)
            api_token_rows = []
            for t in tok_svc.list_api_tokens(session, status=api_token_status):
                d = tok_svc.token_public_dict(t)
                d["last_used_display"] = (
                    app_cfg.format_datetime_in_app_tz(t.last_used_at)
                    if t.last_used_at
                    else None
                )
                d["created_display"] = (
                    app_cfg.format_datetime_in_app_tz(t.created_at)
                    if t.created_at
                    else None
                )
                d["revoked_display"] = (
                    app_cfg.format_datetime_in_app_tz(t.revoked_at)
                    if t.revoked_at
                    else None
                )
                d["expires_display"] = (
                    app_cfg.format_datetime_in_app_tz(t.expires_at)
                    if t.expires_at
                    else None
                )
                api_token_rows.append(d)
        except Exception:
            api_token_rows = []
            api_token_counts = {"active": 0, "revoked": 0, "all": 0}
        try:
            api_docs_html = markdown_to_html(load_repo_markdown("docs/API.md"))
        except Exception as e:
            api_docs_html = f'<p class="text-sm text-muted">Could not load API docs: {e}</p>'
        try:
            api_meta = tok_svc.api_meta_dict()
        except Exception:
            api_meta = None

    from ..services.demo import demo_mode

    tab = (request.query_params.get("tab") or "general").strip().lower()
    if tab not in _TABS:
        tab = "general"
    if tab == "api" and not is_admin:
        tab = "general"
    if tab == "status" and not is_admin:
        tab = "general"
    # Instance DR + fleet/security policy writes are admin-only
    if tab in ("backup", "fleet", "alerts") and not is_admin:
        tab = "general"
    # Demo seed tab removed from UI (ops restore via CLI only)
    if tab == "demo":
        tab = "general"
    qp = request.query_params
    if (
        qp.get("token_created")
        or qp.get("token_revoked")
        or qp.get("token_updated")
        or qp.get("token_rotated")
        or qp.get("test_ok") is not None
    ):
        tab = "api" if is_admin else tab
    if qp.get("backup_ok") or qp.get("restored") or qp.get("deleted"):
        tab = "backup"
    if qp.get("update_checks_saved"):
        tab = "fleet"
    if (
        qp.get("security_saved")
        or qp.get("console_saved")
        or qp.get("files_saved")
        or qp.get("jobs_wait_saved")
        or qp.get("instance_saved")
        or qp.get("data_cleanup_saved")
        or qp.get("data_cleanup_queued")
    ):
        tab = "general"
    if qp.get("demo_restored") or qp.get("demo_error"):
        tab = "general"
    if qp.get("stack_checked"):
        tab = "status" if is_admin else tab
    if (
        qp.get("webhook_saved")
        or qp.get("webhook_test")
        or qp.get("smtp_saved")
        or qp.get("smtp_test")
        or qp.get("alerts_error")
        or qp.get("mute_saved")
    ):
        tab = "alerts" if is_admin else tab

    stack_report = None
    data_cleanup = sdc.cleanup_config(cfg)
    data_cleanup_preview = None
    data_cleanup_schedule_status = "disabled"
    data_cleanup_next_run = None
    if is_admin:
        stack_report = stack_svc.load_last_report()
        try:
            data_cleanup_preview = sdc.preview_cleanup(session, data_cleanup)
        except Exception:
            data_cleanup_preview = None
        if has_sched and scheduler and data_cleanup.get("enabled"):
            cjob = scheduler.get_job(STALE_DATA_CLEANUP_JOB_ID)
            if cjob:
                data_cleanup_schedule_status = "enabled"
                nr = getattr(cjob, "next_run_time", None)
                if nr:
                    data_cleanup_next_run = app_cfg.format_datetime_in_app_tz(nr)

    # Compact hero pulse (tab-aware primary + dual lines)
    n_backups = len(backups or [])
    tok_active = int(api_token_counts.get("active") or 0)
    tok_revoked = int(api_token_counts.get("revoked") or 0)
    tok_all = int(api_token_counts.get("all") or 0)
    stack_overall = (stack_report or {}).get("overall") if stack_report else None
    from ..services import account_stepup as _step

    force_2fa = _step.force_2fa_required()
    sched_on = schedule_status == "enabled"
    tz_info = app_cfg.describe_timezone(cfg.get("timezone") or "UTC")
    tz_short = tz_info.get("city") or (cfg.get("timezone") or "UTC").split("/")[-1]
    tz_iana = tz_info.get("iana") or (cfg.get("timezone") or "UTC")
    if stack_overall in ("fail", "error", "failed"):
        health = "hot"
    elif stack_overall == "warn" or (is_admin and not stack_report):
        health = "warn"
    else:
        health = "ok"

    os_on = cfg.get("os_check_global_enabled") is not False
    cont_on = cfg.get("container_check_global_enabled") is not False
    fleet_checks_on = int(os_on) + int(cont_on)

    # Per-tab hero: general uses a timezone identity card; other tabs use the orb.
    settings_hero_by_tab = {
        "general": {
            "title": "Settings",
            "sub": "Timezone, security policy, console limits, and platform defaults.",
            "viz": "tz",
            "primary": tz_info["local"],
            "primary_label": "local",
            "primary_cls": "",
            "caption": tz_info["caption"],
            "tz": {
                "region": tz_info["region"],
                "area": tz_info["area"],
                "city": tz_info["city"],
                "offset_utc": tz_info["offset_utc"],
                "local": tz_info["local"],
                "iana": tz_info["iana"],
            },
        },
        "fleet": {
            "title": "Fleet defaults",
            "sub": "Global OS, container, and backup schedule defaults for the fleet.",
            "viz": "orb",
            "primary": fleet_checks_on,
            "primary_label": "checks on",
            "primary_cls": "",
            "caption": f"{tz_iana} · fleet update checks",
        },
        "alerts": {
            "title": "Alerts",
            "sub": "Alert policy, outbound webhook and SMTP, password recovery.",
            "viz": "orb",
            "primary": int(bool(cfg.get("webhook_enabled") or cfg.get("smtp_enabled"))),
            "primary_label": "channels",
            "primary_cls": "",
            "caption": "Policy · webhook · SMTP · recovery",
        },
        "backup": {
            "title": "PiHerder backup",
            "sub": "Self-backup schedule, archives, and restore.",
            "viz": "orb",
            "primary": n_backups,
            "primary_label": "archives",
            "primary_cls": "",
            "caption": f"{tz_iana} · self-backup",
        },
        "status": {
            "title": "Stack status",
            "sub": "Web, DB, Redis, Celery, mounts — checked on an interval.",
            "viz": "orb",
            "primary": stack_overall or "—",
            "primary_label": "stack",
            "primary_cls": "",
            "caption": f"{tz_iana} · stack health",
        },
        "api": {
            "title": "API management",
            "sub": "Instance-wide Bearer tokens, scopes, docs, and endpoint catalog.",
            "viz": "orb",
            "primary": tok_active,
            "primary_label": "tokens",
            "primary_cls": "",
            "caption": f"{tz_iana} · API tokens",
        },
        "demo": {
            "title": "Demo sandbox",
            "sub": "Restore the shared synthetic fleet after invitees rearrange it.",
            "viz": "orb",
            "primary": "seed",
            "primary_label": "demo",
            "primary_cls": "",
            "caption": "Public demo · shared admin",
        },
    }
    hero_tab = settings_hero_by_tab.get(tab) or settings_hero_by_tab["general"]
    primary = hero_tab["primary"]
    primary_label = hero_tab["primary_label"]

    settings_pulse = {
        "health": health,
        "primary": primary,
        "primary_label": primary_label,
        "bar": [
            {
                "n": tok_active or 0.001,
                "cls": "ops-bar--ok",
                "title": f"{tok_active} active tokens",
            },
            {
                "n": tok_revoked or 0.001,
                "cls": "ops-bar--mute",
                "title": f"{tok_revoked} revoked",
            },
            {
                "n": n_backups or 0.001,
                "cls": "ops-bar--run",
                "title": f"{n_backups} self-backups",
            },
        ]
        if is_admin
        else [
            {
                "n": n_backups or 0.001,
                "cls": "ops-bar--ok",
                "title": f"{n_backups} self-backups",
            },
            {
                "n": 1 if sched_on else 0.001,
                "cls": "ops-bar--run" if sched_on else "ops-bar--mute",
                "title": "schedule",
            },
        ],
        "line1": [
            {
                "n": "on" if force_2fa else "off",
                "l": "force 2fa",
                "cls": "text-accent" if force_2fa else "text-warning",
            },
            {
                "n": "on" if sched_on else "off",
                "l": "schedule",
                "cls": "text-accent" if sched_on else "",
            },
            {"n": n_backups, "l": "archives", "cls": ""},
            {
                "n": tok_active if is_admin else "—",
                "l": "tokens",
                "cls": "text-info" if is_admin and tok_active else "",
            },
        ],
        "line2": [
            {
                "n": (stack_overall or "—") if is_admin else "—",
                "l": "stack",
                "cls": (
                    "text-danger"
                    if stack_overall in ("fail", "error", "failed")
                    else (
                        "text-warning"
                        if stack_overall == "warn"
                        else ("text-accent" if stack_overall == "ok" else "")
                    )
                ),
            },
            {
                "n": "on" if os_on else "off",
                "l": "os chk",
                "cls": "",
            },
            {
                "n": "on" if cont_on else "off",
                "l": "img chk",
                "cls": "",
            },
            {"n": cfg.get("keep") or 10, "l": "keep", "cls": ""},
        ],
        "caption": hero_tab.get("caption") or f"{tz_short} · settings overview",
        "tok_active": tok_active,
        "tok_revoked": tok_revoked,
        "tok_all": tok_all,
    }

    from ..services import alert_channels as alert_ch
    from ..services import alert_policy as apol
    from ..services import host_files as hf
    from ..services import settings_hub as shub
    from ..services import ssh_console as cons

    webhook_cfg = alert_ch.webhook_config()
    smtp_cfg = alert_ch.smtp_config()
    webhook_cfg = dict(webhook_cfg)
    smtp_cfg = dict(smtp_cfg)
    webhook_cfg["notify_cats"] = apol.checked_categories(
        apol.parse_allowlist(webhook_cfg.get("notify_categories"))
    )
    smtp_cfg["notify_cats"] = apol.checked_categories(
        apol.parse_allowlist(smtp_cfg.get("notify_categories"))
    )
    alert_policy_ui = apol.ui_state()
    from ..services.host_posture import host_unreachable_form

    host_unreachable = host_unreachable_form()
    mute_rules: list = []
    mute_hosts: list = []
    mute_types: list = []
    if is_admin:
        from ..models import Server
        from ..services import alert_mute as mute_svc
        from sqlmodel import select as sql_select

        try:
            hosts = list(
                session.exec(sql_select(Server).order_by(Server.name, Server.id)).all()
            )
        except Exception:
            hosts = []
        mute_hosts = [{"id": h.id, "hostname": h.hostname} for h in hosts]
        mute_types = [
            {"id": type_id, "label": label} for type_id, label in mute_svc.mutable_types()
        ]
        names = {h.id: h.hostname for h in hosts}
        labels = {type_id: label for type_id, label in mute_svc.mutable_types()}
        try:
            stored = mute_svc.list_rules(session)
        except Exception:
            stored = []
        for rule in stored:
            mute_rules.append(
                {
                    "id": rule.id,
                    "kind": rule.kind,
                    "server_id": rule.server_id,
                    "hostname": names.get(rule.server_id) or "",
                    "alert_type": rule.alert_type or "",
                    "type_label": labels.get(rule.alert_type or "") or (rule.alert_type or ""),
                    "starts_local": mute_svc.local_input_value(rule.starts_at),
                    "ends_local": mute_svc.local_input_value(rule.ends_at),
                    "window_label": _mute_window_label(rule),
                    "state": _mute_state(rule),
                }
            )
    console_pol = cons.effective_console_policy()
    files_max_bytes = hf.max_upload_bytes()
    files_max_locked = hf.files_max_env_locked()
    from ..services.jobs_exclusive import host_wait_env_locked, host_wait_limit_sec

    host_wait_sec = host_wait_limit_sec()
    host_wait_minutes = max(1, int(round(host_wait_sec / 60)))
    host_wait_locked = host_wait_env_locked()
    from ..services.instance_brand import DEFAULT_ACCENT, effective_brand
    from ..services.password_reset import configured_public_origin

    brand = effective_brand()
    public_url = configured_public_origin()
    copy_dest = None
    copy_provider = "drive"
    copy_has_token = False
    copy_account_email = ""
    copy_account_kind = ""
    copy_drive_folder = "PiHerder"
    copy_shared = False
    copy_client_id = ""
    copy_has_secret = False
    copy_redirect_uri = ""
    drive_schedule = ""
    drive_after = False
    copy_smb_host = ""
    copy_smb_share = ""
    copy_smb_path = ""
    copy_smb_user = ""
    copy_smb_domain = ""
    copy_smb_has_password = False
    smb_schedule = ""
    smb_after = False
    copy_can_test = False
    copy_can_remove = False
    copy_rows: list[dict] = []
    copy_early: dict[str, str] = {}
    drive_saved = False
    smb_saved = False
    onedrive_saved = False
    od_email = ""
    od_kind = ""
    od_folder = "PiHerder"
    od_client_id = ""
    od_has_secret = False
    od_has_token = False
    od_schedule = ""
    od_after = False
    od_herder = False
    od_redirect_uri = ""
    drive_herder = False
    drive_testing = False
    smb_herder = False
    herder_copy_ready = False
    smb_guest = False
    folder_provider = ""
    copy_form_error = False
    copy_draft_password = ""
    copy_draft_secret = ""
    clear_copy_draft = False
    if is_admin:
        try:
            from ..routers.backup_copies import FORM_ERRORS, read_copy_draft
            from ..services import backup_replicate as copies

            requested = (qp.get("copy_provider") or "").strip().lower()
            if requested not in ("drive", "smb", "onedrive"):
                requested = ""
            copy_provider = requested or "drive"
            drive_row = copies.find_destination(session, "drive")
            smb_row = copies.find_destination(session, "smb")
            od_row = copies.find_destination(session, "onedrive")
            drive_saved = copies.has_saved_destination(drive_row)
            smb_saved = copies.has_saved_destination(smb_row)
            onedrive_saved = copies.has_saved_destination(od_row)
            copy_dest = True
            if drive_row is not None:
                account = copies.credential_public(drive_row)
                copy_has_token = bool(account.get("saved"))
                copy_account_email = account.get("email") or ""
                copy_account_kind = account.get("kind") or ""
                copy_drive_folder = copies.drive_folder(drive_row)
                copy_shared = copies.shared_with_me(drive_row)
                copy_oauth = copies.oauth_client(drive_row)
                copy_client_id = copy_oauth.get("client_id") or ""
                copy_has_secret = bool(copy_oauth.get("client_secret"))
                drive_schedule = drive_row.schedule or ""
                drive_after = bool(drive_row.after_host_backup)
                drive_herder = copies.copies_herder_backup(drive_row)
                drive_testing = copies.google_app_testing(drive_row)
            if smb_row is not None:
                smb_view = copies.smb_public(smb_row)
                copy_smb_host = smb_view["host"]
                copy_smb_share = smb_view["share"]
                copy_smb_path = smb_view["path"]
                copy_smb_user = smb_view["username"]
                copy_smb_domain = smb_view["domain"]
                copy_smb_has_password = bool(smb_view["password_saved"])
                smb_guest = bool(smb_view.get("guest"))
                smb_schedule = smb_row.schedule or ""
                smb_after = bool(smb_row.after_host_backup)
                smb_herder = copies.copies_herder_backup(smb_row)
            if od_row is not None:
                od_account = copies.credential_public(od_row)
                od_has_token = bool(od_account.get("saved"))
                od_email = od_account.get("email") or ""
                od_kind = od_account.get("kind") or ""
                od_folder = copies.drive_folder(od_row)
                od_oauth = copies.oauth_client(od_row)
                od_client_id = od_oauth.get("client_id") or ""
                od_has_secret = bool(od_oauth.get("client_secret"))
                od_schedule = od_row.schedule or ""
                od_after = bool(od_row.after_host_backup)
                od_herder = copies.copies_herder_backup(od_row)
            try:
                from ..services.copy_schedule_order import early_text_by_provider

                copy_early = early_text_by_provider(session)
            except Exception:
                copy_early = {}
            copy_rows = _backup_copy_rows(
                drive_saved=drive_saved,
                smb_saved=smb_saved,
                drive_email=copy_account_email,
                drive_folder=copy_drive_folder if drive_saved else "",
                drive_schedule=drive_schedule if drive_saved else "",
                drive_kind=copy_account_kind,
                drive_has_token=copy_has_token,
                smb_host=copy_smb_host if smb_saved else "",
                smb_share=copy_smb_share if smb_saved else "",
                smb_path=copy_smb_path if smb_saved else "",
                smb_user=copy_smb_user if smb_saved else "",
                smb_guest=smb_guest if smb_saved else False,
                smb_has_password=copy_smb_has_password if smb_saved else False,
                smb_schedule=smb_schedule if smb_saved else "",
                onedrive_saved=onedrive_saved,
                onedrive_email=od_email,
                onedrive_folder=od_folder if onedrive_saved else "",
                onedrive_schedule=od_schedule if onedrive_saved else "",
                onedrive_kind=od_kind,
                onedrive_has_token=od_has_token,
            )
            draft = read_copy_draft(request)
            if draft:
                clear_copy_draft = True
                if draft.get("provider") in ("drive", "smb", "onedrive"):
                    copy_provider = draft["provider"]
                if copy_provider == "smb":
                    copy_smb_host = draft.get("host") or ""
                    copy_smb_share = draft.get("share") or ""
                    copy_smb_path = draft.get("smb_path") or ""
                    copy_smb_user = draft.get("username") or ""
                    copy_smb_domain = draft.get("domain") or ""
                    smb_schedule = draft.get("schedule_cron") or ""
                    smb_after = draft.get("after_host_backup") == "1"
                    smb_herder = draft.get("copy_herder_backup") == "1"
                    copy_draft_password = draft.get("password") or ""
                elif copy_provider == "drive":
                    copy_client_id = draft.get("client_id") or ""
                    copy_drive_folder = draft.get("drive_folder") or ""
                    drive_schedule = draft.get("schedule_cron") or ""
                    drive_after = draft.get("after_host_backup") == "1"
                    drive_herder = draft.get("copy_herder_backup") == "1"
                    copy_draft_secret = draft.get("client_secret") or ""
                if copy_provider == "onedrive":
                    od_client_id = draft.get("client_id") or ""
                    od_folder = draft.get("drive_folder") or ""
                    od_schedule = draft.get("schedule_cron") or ""
                    od_after = draft.get("after_host_backup") == "1"
                    od_herder = draft.get("copy_herder_backup") == "1"
                    copy_draft_secret = draft.get("client_secret") or ""
            herder_copy_ready = bool(
                (drive_saved and drive_herder and copies.credentials_saved(drive_row))
                or (smb_saved and smb_herder and copies.credentials_saved(smb_row))
                or (onedrive_saved and od_herder and copies.credentials_saved(od_row))
            )
            copy_error_code = (qp.get("copy_error") or "").strip()
            copy_form_error = copy_error_code in FORM_ERRORS
            if requested == "smb" and smb_saved:
                folder_provider = "smb"
            elif requested == "drive" and drive_saved:
                folder_provider = "drive"
            elif requested == "onedrive" and onedrive_saved:
                folder_provider = "onedrive"
            elif drive_saved:
                folder_provider = "drive"
            elif smb_saved:
                folder_provider = "smb"
            elif onedrive_saved:
                folder_provider = "onedrive"
            folders_q = (qp.get("folders") or "").strip().lower()
            if folders_q == "smb" and smb_saved:
                folder_provider = "smb"
            elif folders_q == "drive" and drive_saved:
                folder_provider = "drive"
            elif folders_q == "onedrive" and onedrive_saved:
                folder_provider = "onedrive"
            origin = public_url or ""
            if not origin:
                parsed = urlparse(str(request.base_url))
                if parsed.scheme in ("http", "https") and parsed.netloc:
                    origin = f"{parsed.scheme}://{parsed.netloc}"
            if origin:
                copy_redirect_uri = copies.google_redirect_uri(origin)
                od_redirect_uri = copies.onedrive_redirect_uri(origin)
        except Exception:
            copy_dest = None
            copy_provider = "drive"
            copy_has_token = False
            copy_account_email = ""
            copy_account_kind = ""
            copy_drive_folder = "PiHerder"
            copy_shared = False
            copy_client_id = ""
            copy_has_secret = False
            drive_schedule = ""
            drive_after = False
            copy_smb_host = ""
            copy_smb_share = ""
            copy_smb_path = ""
            copy_smb_user = ""
            copy_smb_domain = ""
            copy_smb_has_password = False
            smb_schedule = ""
            smb_after = False
            copy_can_test = False
            copy_can_remove = False
            copy_rows = []
            copy_early = {}
            drive_saved = False
            smb_saved = False
            onedrive_saved = False
            od_email = ""
            od_kind = ""
            od_folder = "PiHerder"
            od_client_id = ""
            od_has_secret = False
            od_has_token = False
            od_schedule = ""
            od_after = False
            od_herder = False
            od_redirect_uri = ""
            drive_herder = False
            drive_testing = False
            smb_herder = False
            herder_copy_ready = False
            smb_guest = False
            folder_provider = ""
            copy_form_error = False
            copy_draft_password = ""
            copy_draft_secret = ""
            clear_copy_draft = False

    flashed_secret = _read_token_secret_flash(request, user)
    show_new_token = bool(qp.get("token_created") or qp.get("token_rotated"))
    new_api_token_secret = flashed_secret if show_new_token else None

    response = templates_mod.templates.TemplateResponse(
        request=request,
        name="herder_backups.html",
        context={
            "title": "Settings",
            "user": user,
            "backups": backups,
            "herder_backup_dir": str(hb.HERDER_BACKUP_DIR),
            "copy_dest": copy_dest,
            "copy_provider": copy_provider,
            "copy_has_token": copy_has_token,
            "copy_can_test": copy_can_test,
            "copy_can_remove": copy_can_remove,
            "drive_schedule": drive_schedule,
            "drive_after": drive_after,
            "drive_herder": drive_herder,
            "drive_testing": drive_testing,
            "smb_herder": smb_herder,
            "herder_copy_ready": herder_copy_ready,
            "herder_copy": qp.get("herder_copy"),
            "copy_smb_host": copy_smb_host,
            "copy_smb_share": copy_smb_share,
            "copy_smb_path": copy_smb_path,
            "copy_smb_user": copy_smb_user,
            "copy_smb_domain": copy_smb_domain,
            "copy_smb_has_password": copy_smb_has_password,
            "smb_schedule": smb_schedule,
            "smb_after": smb_after,
            "copy_account_email": copy_account_email,
            "copy_account_kind": copy_account_kind,
            "copy_drive_folder": copy_drive_folder,
            "copy_shared": copy_shared,
            "copy_client_id": copy_client_id,
            "copy_has_secret": copy_has_secret,
            "copy_redirect_uri": copy_redirect_uri,
            "copy_error": qp.get("copy_error"),
            "copy_saved": qp.get("copy_saved"),
            "copy_removed": qp.get("copy_removed"),
            "copy_test": qp.get("copy_test"),
            "copy_rows": copy_rows,
            "copy_early": copy_early,
            "drive_saved": drive_saved,
            "smb_saved": smb_saved,
            "onedrive_saved": onedrive_saved,
            "od_email": od_email,
            "od_folder": od_folder,
            "od_client_id": od_client_id,
            "od_has_secret": od_has_secret,
            "od_schedule": od_schedule,
            "od_after": od_after,
            "od_herder": od_herder,
            "od_redirect_uri": od_redirect_uri,
            "smb_guest": smb_guest,
            "folder_provider": folder_provider,
            "copy_form_error": copy_form_error,
            "copy_draft_password": copy_draft_password,
            "copy_draft_secret": copy_draft_secret,
            "herder_config": cfg,
            "tz_choices": app_cfg.get_available_timezones(),
            "schedule_status": schedule_status,
            "schedule_next_run": next_run,
            "api_tokens": api_token_rows,
            "api_token_status": api_token_status,
            "api_token_counts": api_token_counts,
            "is_admin": is_admin,
            "settings_tab": tab,
            "webhook_cfg": webhook_cfg,
            "smtp_cfg": smtp_cfg,
            "alert_policy_ui": alert_policy_ui,
            "host_unreachable": host_unreachable,
            "mute_rules": mute_rules,
            "mute_hosts": mute_hosts,
            "mute_types": mute_types,
            "alert_categories": apol.CATEGORIES,
            "api_docs_html": api_docs_html,
            "api_meta": api_meta,
            "new_api_token_secret": new_api_token_secret,
            "new_api_token_name": qp.get("token_name"),
            "new_api_token_mcp_snippet": (
                tok_svc.mcp_hosted_client_snippet(
                    public_url=public_url,
                    token_secret=new_api_token_secret or "",
                )
                if new_api_token_secret
                and (qp.get("token_created") or qp.get("token_rotated"))
                else None
            ),
            "new_api_token_mcp_local_snippet": (
                tok_svc.mcp_stdio_client_snippet(
                    public_url=public_url,
                    token_secret=new_api_token_secret or "",
                )
                if new_api_token_secret
                and (qp.get("token_created") or qp.get("token_rotated"))
                else None
            ),
            "mcp_token_name_suggest": tok_svc.suggest_mcp_token_name(),
            "public_url": public_url,
            "stack_report": stack_report,
            "stack_health_interval_min": STACK_HEALTH_INTERVAL_MIN,
            "settings_pulse": settings_pulse,
            "settings_hero_by_tab": settings_hero_by_tab,
            "data_cleanup": data_cleanup,
            "data_cleanup_preview": data_cleanup_preview,
            "data_cleanup_schedule_status": data_cleanup_schedule_status,
            "data_cleanup_next_run": data_cleanup_next_run,
            "oidc_redirect_uri": _oidc_redirect_uri(),
            "oidc_role_map_rows": _oidc_role_map_rows(cfg),
            "demo_mode_on": demo_mode(),
            "password_policy_text": pwpol.policy_rules_text(),
            "console_pol": console_pol,
            "console_locks": cons.console_env_locks(),
            "files_enabled": hf.files_enabled(),
            "files_max_bytes": files_max_bytes,
            "files_max_gib": hf.files_max_gib(files_max_bytes),
            "files_max_h": hf.human_size(files_max_bytes),
            "files_max_locked": files_max_locked,
            "files_max_ceiling_h": hf.human_size(hf.MAX_UPLOAD_CEILING),
            "host_wait_minutes": host_wait_minutes,
            "host_wait_locked": host_wait_locked,
            "instance_brand": brand,
            "instance_accent_value": brand.get("accent") or DEFAULT_ACCENT,
            "settings_hub": shub.hub_context(
                cfg=cfg,
                console_pol=console_pol,
                data_cleanup=data_cleanup,
                alert_policy_ui=alert_policy_ui,
                files_enabled=hf.files_enabled(),
                files_max_h=hf.human_size(files_max_bytes),
                files_max_locked=files_max_locked,
                jobs_wait_minutes=host_wait_minutes,
                jobs_wait_locked=host_wait_locked,
                instance_name=brand.get("name") or "",
                instance_accent=brand.get("accent") or "",
                instance_demo=bool(brand.get("demo")),
                instance_locked=bool(brand.get("name_locked") or brand.get("accent_locked")),
                catalog_hidden=bool(brand.get("catalog_hidden")),
            ),
        },
    )
    if clear_copy_draft:
        from ..routers.backup_copies import COPY_DRAFT_COOKIE

        response.delete_cookie(COPY_DRAFT_COOKIE, **cookie_delete_kwargs())
    if flashed_secret:
        response.delete_cookie(TOKEN_SECRET_COOKIE, **cookie_delete_kwargs())
    return response


@router.post("/herder-backups/demo-restore")
async def demo_restore_seed(
    confirm: str = Form(""),
    session: Session = Depends(get_session),
    user: User = Depends(get_admin_user),
):
    """In-app seed restore is disabled (shared demo vandalism).

    Operators re-seed on the VPS only::

        docker compose exec web python scripts/demo_seed/seed.py --force
    """
    from ..services.demo import http_403_if_demo, demo_mode

    # Always refuse in the browser — even if DEMO_MODE is on.
    if demo_mode():
        http_403_if_demo("seed_restore")
    raise HTTPException(404, detail="Not a demo instance")


@router.post("/herder-backups/status/check")
async def stack_status_check_now(
    user: User = Depends(get_admin_user),
    session: Session = Depends(get_session),
):
    """Admin: run stack health probes now and refresh Status tab.

    Fast path only (no full backup-tree ``du``). Folder breakdown is lazy via
    ``GET /herder-backups/status/backup-usage``.
    """
    scheduler, has_sched = _scheduler()
    try:
        report = await run_in_threadpool(
            lambda: stack_svc.run_stack_health_check(
                session,
                scheduler=scheduler,
                has_scheduler=has_sched,
                notify=True,
            )
        )
        overall = (report or {}).get("overall") or "unknown"
        return RedirectResponse(
            _settings_url("status", stack_checked="1", overall=overall),
            status_code=303,
        )
    except Exception as e:
        return RedirectResponse(
            _settings_url("status", stack_error=str(e)[:120]),
            status_code=303,
        )


@router.get("/herder-backups/status/backup-usage")
async def stack_status_backup_usage(
    user: User = Depends(get_admin_user),
):
    """Admin: expensive backup-tree size + top-level host folders (lazy Status UI)."""
    try:
        data = await run_in_threadpool(stack_svc.collect_backup_tree_usage)
        return JSONResponse(content=data)
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={
                "ok": False,
                "error": str(e)[:200],
                "children": [],
                "tree_bytes": None,
            },
        )


class ApiTokenTestBody(BaseModel):
    """Plaintext secret for one-shot admin test (shown only at create/rotate)."""

    token: str = Field(..., min_length=8, max_length=200)


@router.post("/herder-backups/api-tokens/test")
async def test_api_token(
    request: Request,
    session: Session = Depends(get_session),
    user: User = Depends(get_admin_user),
):
    """Validate a freshly shown API secret (admin session). Does not require `read` scope.

    Checks hash / revoked / expiry and whether *this browser’s* client IP would
    pass the token allowlist. Updates last_used_at on success.

    Accepts JSON ``{\"token\":\"ph_…\"}`` or form field ``token`` (Settings UI).
    Form posts redirect back to Settings → API with flash result.
    """
    from fastapi.responses import RedirectResponse
    from urllib.parse import urlencode

    token_plain = ""
    wants_html = False
    ctype = (request.headers.get("content-type") or "").lower()
    if "application/json" in ctype:
        try:
            data = await request.json()
            token_plain = str((data or {}).get("token") or "")
        except Exception:
            token_plain = ""
    else:
        wants_html = True
        form = await request.form()
        token_plain = str(form.get("token") or "")

    peer = request.client.host if request.client else None
    client_ip = tok_svc.extract_client_ip(dict(request.headers), peer)
    result = tok_svc.diagnose_plaintext_token(
        session,
        token_plain,
        client_ip=client_ip,
        touch_last_used=True,
    )
    if wants_html:
        # Compact query flash for Settings UI (no secret echoed)
        q: dict[str, str] = {
            "tab": "api",
            "api_panel": "tokens",
            "test_ok": "1" if result.get("ok") else "0",
        }
        if result.get("ok"):
            tok = result.get("token") or {}
            q["test_name"] = str(
                tok.get("name") or result.get("name") or result.get("token_name") or "token"
            )[:80]
            scopes = result.get("scopes") or []
            if isinstance(scopes, list) and scopes:
                q["test_scopes"] = ",".join(str(s) for s in scopes[:12])
        else:
            q["test_detail"] = str(
                result.get("detail")
                or result.get("error")
                or result.get("message")
                or "rejected"
            )[:160]
        return RedirectResponse(
            f"/herder-backups?{urlencode(q)}",
            status_code=303,
        )
    status = 200 if result.get("ok") else 400
    if result.get("error") == "invalid_or_revoked":
        status = 401
    return JSONResponse(status_code=status, content=result)


@router.post("/herder-backups/api-tokens")
async def create_api_token_form(
    name: str = Form(...),
    scope_read: Optional[str] = Form(None),
    scope_jobs: Optional[str] = Form(None),
    scope_edit: Optional[str] = Form(None),
    scope_files: Optional[str] = Form(None),
    scope_admin: Optional[str] = Form(None),
    scope_destructive: Optional[str] = Form(None),
    scope_approval_skip: Optional[str] = Form(None),
    scope_feature_backup: Optional[str] = Form(None),
    scope_feature_os: Optional[str] = Form(None),
    scope_feature_docker: Optional[str] = Form(None),
    allowed_cidrs: Optional[str] = Form(None),
    expires_preset: Optional[str] = Form("none"),
    expires_at: Optional[str] = Form(None),
    session: Session = Depends(get_session),
    user: User = Depends(get_admin_user),
):
    from ..services.demo import DemoBlocked, demo_message, reject_if_demo

    if reject_if_demo("api_token"):
        return RedirectResponse(
            _settings_url(
                "api",
                error=demo_message("api_token")[:120],
                api_panel="tokens",
            ),
            status_code=303,
        )
    scopes = _scopes_from_form(
        scope_read,
        scope_jobs,
        scope_edit,
        scope_files,
        scope_admin,
        scope_feature_backup,
        scope_feature_os,
        scope_feature_docker,
        scope_destructive,
        scope_approval_skip,
    )
    try:
        expires = tok_svc.resolve_expires_at(
            expires_preset=expires_preset,
            expires_at=expires_at,
        )
    except ValueError as e:
        return RedirectResponse(
            _settings_url("api", error=str(e)[:120], api_panel="tokens"),
            status_code=303,
        )
    try:
        row, plain = tok_svc.create_api_token(
            session,
            name=name,
            created_by=user,
            scopes=scopes,
            allowed_cidrs=allowed_cidrs or None,
            expires_at=expires,
        )
    except DemoBlocked as e:
        return RedirectResponse(
            _settings_url("api", error=str(e.message)[:120], api_panel="tokens"),
            status_code=303,
        )
    except tok_svc.ScopeExceedsRole as e:
        return RedirectResponse(
            _settings_url("api", error=str(e)[:120], api_panel="tokens"),
            status_code=303,
        )
    try:
        session.add(
            make_audit_log(
                user_id=user.id,
                action="api_token_created",
                status="success",
                details=f"Token #{row.id} {row.name!r}",
                finished_at=datetime.utcnow(),
            )
        )
        session.commit()
    except Exception:
        session.rollback()
    from ..services.admin_alerts import notify_api_token_created

    notify_api_token_created(
        session,
        actor=user,
        token_id=int(row.id),
        name=row.name,
    )
    resp = RedirectResponse(
        _settings_url(
            "api",
            token_created="1",
            token_name=row.name,
            api_panel="tokens",
            token_status="active",
        ),
        status_code=303,
    )
    _set_token_secret_flash(resp, int(user.id), plain)
    return resp


@router.post("/herder-backups/api-tokens/{token_id}/update")
async def update_api_token_form(
    token_id: int,
    name: str = Form(...),
    scope_read: Optional[str] = Form(None),
    scope_jobs: Optional[str] = Form(None),
    scope_edit: Optional[str] = Form(None),
    scope_files: Optional[str] = Form(None),
    scope_admin: Optional[str] = Form(None),
    scope_destructive: Optional[str] = Form(None),
    scope_approval_skip: Optional[str] = Form(None),
    scope_feature_backup: Optional[str] = Form(None),
    scope_feature_os: Optional[str] = Form(None),
    scope_feature_docker: Optional[str] = Form(None),
    allowed_cidrs: Optional[str] = Form(None),
    session: Session = Depends(get_session),
    user: User = Depends(get_admin_user),
):
    row = tok_svc.get_api_token(session, token_id)
    if not row:
        return RedirectResponse(
            _settings_url("api", error="Token not found", api_panel="tokens"),
            status_code=303,
        )
    old_scopes = tok_svc.parse_scopes(row.scopes)
    new_scopes = _scopes_from_form(
        scope_read,
        scope_jobs,
        scope_edit,
        scope_files,
        scope_admin,
        scope_feature_backup,
        scope_feature_os,
        scope_feature_docker,
        scope_destructive,
        scope_approval_skip,
    )
    gained = sorted(set(new_scopes) - old_scopes)
    try:
        tok_svc.update_api_token(
            session,
            row,
            name=name,
            scopes=new_scopes,
            allowed_cidrs=allowed_cidrs or "",
            update_cidrs=True,
        )
    except ValueError as e:
        return RedirectResponse(
            _settings_url("api", error=str(e)[:120], api_panel="tokens"),
            status_code=303,
        )
    try:
        session.add(
            make_audit_log(
                user_id=user.id,
                action="api_token_updated",
                status="success",
                details=f"Token #{row.id} {row.name!r}",
                finished_at=datetime.utcnow(),
            )
        )
        session.commit()
    except Exception:
        session.rollback()
    if gained:
        from ..services.admin_alerts import notify_api_token_scopes_gained

        notify_api_token_scopes_gained(
            session,
            actor=user,
            token_id=int(row.id),
            name=row.name,
            gained=gained,
        )
    return RedirectResponse(
        _settings_url(
            "api",
            token_updated="1",
            token_name=row.name,
            api_panel="tokens",
            token_status="active",
        ),
        status_code=303,
    )


@router.post("/herder-backups/api-tokens/{token_id}/rotate")
async def rotate_api_token_form(
    token_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_admin_user),
):
    row = tok_svc.get_api_token(session, token_id)
    if not row:
        return RedirectResponse(
            _settings_url("api", error="Token not found", api_panel="tokens"),
            status_code=303,
        )
    try:
        row, plain = tok_svc.rotate_api_token(session, row)
    except ValueError as e:
        return RedirectResponse(
            _settings_url("api", error=str(e)[:120], api_panel="tokens"),
            status_code=303,
        )
    try:
        session.add(
            make_audit_log(
                user_id=user.id,
                action="api_token_rotated",
                status="success",
                details=f"Token #{row.id} {row.name!r}",
                finished_at=datetime.utcnow(),
            )
        )
        session.commit()
    except Exception:
        session.rollback()
    resp = RedirectResponse(
        _settings_url(
            "api",
            token_rotated="1",
            token_name=row.name,
            api_panel="tokens",
            token_status="active",
        ),
        status_code=303,
    )
    _set_token_secret_flash(resp, int(user.id), plain)
    return resp


@router.post("/herder-backups/api-tokens/{token_id}/revoke")
async def revoke_api_token_form(
    token_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_admin_user),
):
    row = tok_svc.get_api_token(session, token_id)
    if row:
        tok_svc.revoke_api_token(session, row)
        try:
            session.add(
                make_audit_log(
                    user_id=user.id,
                    action="api_token_revoked",
                    status="success",
                    details=f"Token #{row.id} {row.name!r}",
                    finished_at=datetime.utcnow(),
                )
            )
            session.commit()
        except Exception:
            session.rollback()
    # Soft-revoke keeps the row — land on Revoked filter for traceability
    return RedirectResponse(
        _settings_url(
            "api",
            token_revoked="1",
            api_panel="tokens",
            token_status="revoked",
        ),
        status_code=303,
    )


@router.post("/herder-backups/run")
async def trigger_herder_backup(
    background_tasks: BackgroundTasks,
    backup_mode: str = Form("config_only"),
    user: User = Depends(get_admin_user),
):
    from ..services import jobs as js
    from ..services.demo import http_403_if_demo

    http_403_if_demo("settings_write")
    mode = backup_mode if backup_mode in ("config_only", "full") else "config_only"
    include_audit = mode == "full"
    config_only = mode != "full"
    try:
        with next(get_session()) as s:
            job = js.enqueue_herder_backup_job(
                s,
                user.id,
                include_audit=include_audit,
                config_only=config_only,
                background_tasks=background_tasks,
            )
        return RedirectResponse(f"/jobs?highlight={job.id}", status_code=303)
    except Exception as e:
        return RedirectResponse(
            _settings_url("backup", error=str(e)[:120]), status_code=303
        )


@router.post("/herder-backups/copy")
async def copy_herder_archive(
    name: str = Form(""),
    user: User = Depends(get_admin_user),
    session: Session = Depends(get_session),
):
    """Send one local self-backup to destinations that opted in."""
    from ..services import backup_replicate as copies
    from ..services.demo import http_403_if_demo
    from ..services.herder_backup import is_safe_archive_basename, resolve_archive_in_roots

    http_403_if_demo("settings_write")
    filename = (name or "").strip()
    if not is_safe_archive_basename(filename) or resolve_archive_in_roots(name=filename) is None:
        return RedirectResponse(_settings_url("backup", herder_copy="missing"), status_code=303)
    jobs = copies.enqueue_after_herder_backup(session, filename)
    if not jobs:
        return RedirectResponse(_settings_url("backup", herder_copy="none"), status_code=303)
    failed = [job for job in jobs if job.status == "failed"]
    if len(failed) == len(jobs):
        return RedirectResponse(_settings_url("backup", herder_copy="failed"), status_code=303)
    del user
    return RedirectResponse(f"/jobs?highlight={jobs[0].id}", status_code=303)


@router.post("/herder-backups/restore")
async def restore_herder_backup(
    archive: str = Form(""),
    restore_file: UploadFile = File(None),
    restore_audit: Optional[str] = Form(None),
    dry_run: Optional[str] = Form(None),
    user: User = Depends(get_admin_user),
):
    from ..services.demo import http_403_if_demo
    http_403_if_demo("herder_restore")
    tmp_path = None
    try:
        archive_to_use = archive
        if restore_file and restore_file.filename:
            orig = Path(restore_file.filename).name
            ts = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
            if not orig.endswith((".tar.gz", ".tgz", ".tar")):
                safe_name = f".upload-piherder-{ts}-restore.tar.gz"
            else:
                safe_name = f".upload-{orig}"
            tmp_path = Path("/tmp") / safe_name
            with tmp_path.open("wb") as f:
                shutil.copyfileobj(restore_file.file, f)
            archive_to_use = str(tmp_path)

        if not archive_to_use:
            raise ValueError("Provide a server path or upload a file")
        resolved = hb.resolve_archive_in_roots(
            path=archive_to_use,
            allow_tmp_upload=True,
        )
        if resolved is None:
            raise ValueError("Archive path is not a PiHerder backup under the backup directory")
        archive_to_use = str(resolved)

        preview = _form_on(dry_run)
        res = hb.restore_herder_backup(
            archive_to_use,
            restore_audit=_form_on(restore_audit),
            dry_run=preview,
        )

        with next(get_session()) as s:
            s.add(
                make_audit_log(
                    user_id=user.id,
                    server_id=None,
                    action="herder_restore",
                    status="success",
                    details=json.dumps(res),
                    output_snippet=json.dumps(res),
                    started_at=datetime.utcnow(),
                    finished_at=datetime.utcnow(),
                )
            )
            s.commit()

        servers_n = (
            res.get("would_restore_servers") if preview else res.get("restored_servers", 0)
        )
        audit_n = (
            res.get("would_restore_audit") if preview else res.get("restored_audit", 0)
        )
        return RedirectResponse(
            _settings_url(
                "backup",
                restored="1",
                dry=str(int(preview)),
                servers=str(servers_n),
                audit=str(audit_n),
            ),
            status_code=303,
        )
    except Exception as e:
        return RedirectResponse(
            _settings_url("backup", error=str(e)[:120]), status_code=303
        )
    finally:
        if tmp_path and tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass


@router.get("/herder-backups/download")
async def download_herder_backup(
    path: str = "",
    name: str = "",
    user: User = Depends(get_admin_user),
):
    p = hb.resolve_archive_in_roots(path=path, name=name)
    if p is None:
        raise HTTPException(404)
    return FileResponse(p, filename=p.name)


@router.post("/herder-backups/config")
async def save_backup_schedule(
    keep: int = Form(10),
    schedule_mode: str = Form("config_only"),
    schedule_enabled: Optional[str] = Form(None),
    schedule_cron: str = Form("0 3 * * *"),
    user: User = Depends(get_admin_user),
):
    from ..services.demo import http_403_if_demo
    http_403_if_demo("settings_write")
    enabled = _form_on(schedule_enabled)
    cron = (schedule_cron or "").strip() or "0 3 * * *"
    if enabled:
        try:
            app_cfg.validate_cron_expression(cron)
        except ValueError as e:
            return RedirectResponse(
                _settings_url("backup", error=str(e)[:120]), status_code=303
            )
    try:
        app_cfg.save_settings(
            {
                "keep": max(1, min(100, keep)),
                "schedule_mode": schedule_mode
                if schedule_mode in ("config_only", "full")
                else "config_only",
                "schedule_enabled": enabled,
                "schedule_cron": cron,
            }
        )
        sched, has = _scheduler()
        sync_herder_backup_schedule(sched, has)
    except Exception as e:
        return RedirectResponse(
            _settings_url("backup", error=str(e)[:120]), status_code=303
        )
    return RedirectResponse(_settings_url("backup", config_saved="1"), status_code=303)


@router.post("/herder-backups/security")
async def save_security_policy(
    force_2fa: Optional[str] = Form(None),
    force_2fa_scope: str = Form("off"),
    force_2fa_grace_days: int = Form(0),
    force_2fa_trusted_skip_enroll: Optional[str] = Form(None),
    login_trusted_skip_2fa: Optional[str] = Form(None),
    template_require_2fa: Optional[str] = Form(None),
    password_min_length: int = Form(10),
    password_max_length: int = Form(72),
    password_require_upper: Optional[str] = Form(None),
    password_require_lower: Optional[str] = Form(None),
    password_require_digit: Optional[str] = Form(None),
    password_require_special: Optional[str] = Form(None),
    stepup_account_minutes: int = Form(5),
    stepup_secrets_minutes: int = Form(10),
    stepup_console_minutes: int = Form(10),
    factor_login_totp: Optional[str] = Form(None),
    factor_login_passkey: Optional[str] = Form(None),
    factor_login_backup: Optional[str] = Form(None),
    factor_account_totp: Optional[str] = Form(None),
    factor_account_passkey: Optional[str] = Form(None),
    factor_account_backup: Optional[str] = Form(None),
    factor_secrets_totp: Optional[str] = Form(None),
    factor_secrets_passkey: Optional[str] = Form(None),
    factor_secrets_backup: Optional[str] = Form(None),
    factor_console_totp: Optional[str] = Form(None),
    factor_console_passkey: Optional[str] = Form(None),
    factor_console_backup: Optional[str] = Form(None),
    console_require_2fa_every_shell: Optional[str] = Form(None),
    console_allow_backup_codes: Optional[str] = Form(None),
    console_prefer_passkey: Optional[str] = Form(None),
    console_require_passkey: Optional[str] = Form(None),
    oidc_idp_mfa_satisfies_login_2fa: Optional[str] = Form(None),
    oidc_idp_mfa_claim: str = Form("amr"),
    audit_api_reads: Optional[str] = Form(None),
    audit_read_retention_days: int = Form(7),
    user: User = Depends(get_admin_user),
    session: Session = Depends(get_session),
):
    from ..services import account_stepup as step
    from ..services.demo import http_403_if_demo

    # Shared demo: force-2FA would lock every visitor out of the shared account
    http_403_if_demo("settings_security")
    before_pw = pwpol.policy_summary()
    prev = app_cfg.load_settings()
    before_t = step.policy_audit_summary(prev)
    policy_keys = pwpol.settings_from_policy(
        {
            "password_min_length": password_min_length,
            "password_max_length": password_max_length,
            "password_require_upper": _form_on(password_require_upper),
            "password_require_lower": _form_on(password_require_lower),
            "password_require_digit": _form_on(password_require_digit),
            "password_require_special": _form_on(password_require_special),
        }
    )
    # Legacy checkbox still accepted if scope omitted
    scope = (force_2fa_scope or "").strip().lower()
    if scope not in step.FORCE_SCOPES:
        scope = "all" if _form_on(force_2fa) else "off"
    prev_scope = step.force_2fa_scope(prev)
    grace_days = max(
        step.GRACE_DAYS_MIN, min(step.GRACE_DAYS_MAX, int(force_2fa_grace_days or 0))
    )
    grace_since = str(prev.get("force_2fa_grace_since") or "").strip()
    if scope == "off":
        grace_since = ""
    elif prev_scope == "off":
        grace_since = datetime.utcnow().isoformat() + "Z"
    claim = (oidc_idp_mfa_claim or "amr").strip()[:64] or "amr"
    from ..services.api_read_audit import (
        RETENTION_DEFAULT,
        RETENTION_MAX,
        RETENTION_MIN,
        reads_enabled,
        record_flag_change,
    )

    read_flag = _form_on(audit_api_reads)
    try:
        read_days = int(audit_read_retention_days)
    except (TypeError, ValueError):
        read_days = RETENTION_DEFAULT
    read_days = max(RETENTION_MIN, min(RETENTION_MAX, read_days))
    flag_was = reads_enabled(prev)

    def _win(raw, default):
        return max(step.WINDOW_MIN, min(step.WINDOW_MAX, int(raw if raw is not None else default)))

    t_keys = {
        "force_2fa": scope == "all",
        "force_2fa_scope": scope,
        "force_2fa_grace_days": grace_days,
        "force_2fa_grace_since": grace_since,
        "force_2fa_trusted_skip_enroll": _form_on(force_2fa_trusted_skip_enroll),
        "login_trusted_skip_2fa": _form_on(login_trusted_skip_2fa),
        "template_require_2fa": _form_on(template_require_2fa),
        "stepup_account_minutes": _win(stepup_account_minutes, 5),
        "stepup_secrets_minutes": _win(stepup_secrets_minutes, 10),
        "stepup_console_minutes": _win(stepup_console_minutes, 10),
        "factor_login_totp": _form_on(factor_login_totp),
        "factor_login_passkey": _form_on(factor_login_passkey),
        "factor_login_backup": _form_on(factor_login_backup),
        "factor_account_totp": _form_on(factor_account_totp),
        "factor_account_passkey": _form_on(factor_account_passkey),
        "factor_account_backup": _form_on(factor_account_backup),
        "factor_secrets_totp": _form_on(factor_secrets_totp),
        "factor_secrets_passkey": _form_on(factor_secrets_passkey),
        "factor_secrets_backup": _form_on(factor_secrets_backup),
        "factor_console_totp": _form_on(factor_console_totp),
        "factor_console_passkey": _form_on(factor_console_passkey),
        "factor_console_backup": _form_on(factor_console_backup),
        "console_require_2fa_every_shell": _form_on(console_require_2fa_every_shell),
        "console_allow_backup_codes": _form_on(console_allow_backup_codes),
        "console_prefer_passkey": _form_on(console_prefer_passkey),
        "console_require_passkey": _form_on(console_require_passkey),
        "oidc_idp_mfa_satisfies_login_2fa": _form_on(oidc_idp_mfa_satisfies_login_2fa),
        "oidc_idp_mfa_claim": claim,
        "audit_api_reads": read_flag,
        "audit_read_retention_days": read_days,
    }
    try:
        saved = app_cfg.save_settings({**t_keys, **policy_keys})
    except Exception as e:
        return RedirectResponse(
            _settings_url("general", error=str(e)[:120]), status_code=303
        )
    after_pw = pwpol.policy_summary()
    after_t = step.policy_audit_summary(saved)
    bits = []
    if after_pw != before_pw:
        bits.append(f"password {before_pw} → {after_pw}")
    if after_t != before_t:
        bits.append(f"2fa {before_t} → {after_t}")
    if bits:
        session.add(
            make_audit_log(
                user_id=user.id,
                action="security_policy_changed",
                status="success",
                details="; ".join(bits),
                finished_at=datetime.utcnow(),
            )
        )
        if after_pw != before_pw:
            session.add(
                make_audit_log(
                    user_id=user.id,
                    action="password_policy_changed",
                    status="success",
                    details=f"{before_pw} → {after_pw}",
                    finished_at=datetime.utcnow(),
                )
            )
        session.commit()
    if flag_was != read_flag:
        record_flag_change(session, user_id=user.id, enabled=read_flag)
    from ..services.admin_alerts import notify_2fa_setting_change

    notify_2fa_setting_change(
        session,
        actor=user,
        prev_scope=prev_scope,
        new_scope=scope,
        prev_template=bool(prev.get("template_require_2fa")),
        new_template=_form_on(template_require_2fa),
    )
    return RedirectResponse(
        _settings_url("general", security_saved="1"), status_code=303
    )


@router.post("/herder-backups/console")
async def save_console_policy(
    console_idle_sec: int = Form(900),
    console_max_sec: int = Form(3600),
    console_max_per_user: int = Form(4),
    console_max_global: int = Form(20),
    console_ticket_sec: int = Form(60),
    console_hold_sec: int = Form(0),
    console_revalidate_sec: int = Form(10),
    console_scrollback: int = Form(2000),
    console_bind_ip: Optional[str] = Form(None),
    console_bind_device: Optional[str] = Form(None),
    console_privileged_role: str = Form("admin"),
    console_audit_mode: str = Form("off"),
    console_audit_retention_days: int = Form(14),
    console_audit_required: Optional[str] = Form(None),
    user: User = Depends(get_admin_user),
    session: Session = Depends(get_session),
):
    from ..services import ssh_console as cons
    from ..services.demo import http_403_if_demo

    http_403_if_demo("settings_console")
    before = cons.console_policy_summary()
    posted = cons.clamp_console_policy(
        {
            "console_idle_sec": console_idle_sec,
            "console_max_sec": console_max_sec,
            "console_max_per_user": console_max_per_user,
            "console_max_global": console_max_global,
            "console_ticket_sec": console_ticket_sec,
            "console_hold_sec": console_hold_sec,
            "console_revalidate_sec": console_revalidate_sec,
            "console_scrollback": console_scrollback,
            "console_bind_ip": _form_on(console_bind_ip),
            "console_bind_device": _form_on(console_bind_device),
            "console_privileged_role": console_privileged_role,
            "console_audit_mode": console_audit_mode,
            "console_audit_retention_days": console_audit_retention_days,
            "console_audit_required": _form_on(console_audit_required),
        }
    )
    locks = cons.console_env_locks()
    to_save = {k: v for k, v in posted.items() if not locks.get(k)}
    try:
        if to_save:
            app_cfg.save_settings(to_save)
    except Exception as e:
        return RedirectResponse(
            _settings_url("general", error=str(e)[:120]), status_code=303
        )
    after = cons.console_policy_summary()
    if after != before:
        session.add(
            make_audit_log(
                user_id=user.id,
                action="console_policy_changed",
                status="success",
                details=f"{before} → {after}",
                finished_at=datetime.utcnow(),
            )
        )
        session.commit()
    return RedirectResponse(
        _settings_url("general", console_saved="1"), status_code=303
    )


@router.post("/herder-backups/files")
async def save_files_policy(
    files_max_gib: str = Form("0.5"),
    user: User = Depends(get_admin_user),
    session: Session = Depends(get_session),
):
    from ..services import host_files as hf
    from ..services.demo import http_403_if_demo

    http_403_if_demo("settings_files")
    if hf.files_max_env_locked():
        return RedirectResponse(
            _settings_url("general", files_saved="1"), status_code=303
        )
    try:
        gib = float(str(files_max_gib).strip() or "0.5")
    except (TypeError, ValueError):
        gib = 0.5
    n = hf.clamp_files_max_bytes(int(gib * (1024 ** 3)))
    before = hf.human_size(hf.max_upload_bytes())
    try:
        app_cfg.save_settings({"files_max_bytes": n})
    except Exception as e:
        return RedirectResponse(
            _settings_url("general", error=str(e)[:120]), status_code=303
        )
    after = hf.human_size(hf.max_upload_bytes())
    if after != before:
        session.add(
            make_audit_log(
                user_id=user.id,
                action="files_policy_changed",
                status="success",
                details=f"max {before} → {after}",
                finished_at=datetime.utcnow(),
            )
        )
        session.commit()
    return RedirectResponse(
        _settings_url("general", files_saved="1"), status_code=303
    )


@router.post("/herder-backups/instance")
async def save_instance_brand(
    instance_name: str = Form(""),
    instance_accent: str = Form(""),
    show_catalog: Optional[str] = Form(None),
    user: User = Depends(get_admin_user),
    session: Session = Depends(get_session),
):
    """Brand-1: instance wordmark and one accent. Demo and env locks do not save."""
    from ..services.demo import http_403_if_demo
    from ..services.instance_brand import (
        accent_env_locked,
        clean_instance_name,
        name_env_locked,
        normalize_accent,
    )

    http_403_if_demo("settings_instance")
    partial: dict = {}
    if not name_env_locked():
        partial["instance_name"] = clean_instance_name(instance_name)
    if not accent_env_locked():
        try:
            partial["instance_accent"] = normalize_accent(instance_accent)
        except ValueError as e:
            return RedirectResponse(
                _settings_url("general", error=str(e)[:120]), status_code=303
            )
    partial["catalog_nav_hidden"] = (show_catalog or "").strip().lower() not in (
        "1",
        "on",
        "true",
        "yes",
    )
    if not partial:
        return RedirectResponse(
            _settings_url("general", instance_saved="1"), status_code=303
        )
    try:
        app_cfg.save_settings(partial)
    except Exception as e:
        return RedirectResponse(
            _settings_url("general", error=str(e)[:120]), status_code=303
        )
    session.add(
        make_audit_log(
            user_id=user.id,
            action="instance_brand_changed",
            status="success",
            details=(
                f"name={partial.get('instance_name', '(locked)')} "
                f"accent={partial.get('instance_accent', '(locked)') or 'official'}"
            )[:240],
            finished_at=datetime.utcnow(),
        )
    )
    session.commit()
    return RedirectResponse(
        _settings_url("general", instance_saved="1"), status_code=303
    )


@router.post("/herder-backups/jobs-wait")
async def save_jobs_wait(
    host_wait_minutes: str = Form("30"),
    user: User = Depends(get_admin_user),
    session: Session = Depends(get_session),
):
    """Jr-2: how long a patch/stack/template job stays pending while SSH fails."""
    from ..services.demo import http_403_if_demo
    from ..services.jobs_exclusive import clamp_host_wait_sec, host_wait_env_locked, host_wait_limit_sec

    http_403_if_demo("settings_jobs")
    if host_wait_env_locked():
        return RedirectResponse(
            _settings_url("general", jobs_wait_saved="1"), status_code=303
        )
    try:
        minutes = int(str(host_wait_minutes).strip() or "30")
    except (TypeError, ValueError):
        minutes = 30
    minutes = max(1, min(minutes, 1440))
    seconds = clamp_host_wait_sec(minutes * 60)
    before = host_wait_limit_sec()
    try:
        app_cfg.save_settings({"exclusive_host_wait_sec": seconds})
    except Exception as e:
        return RedirectResponse(
            _settings_url("general", error=str(e)[:120]), status_code=303
        )
    after = host_wait_limit_sec()
    if after != before:
        session.add(
            make_audit_log(
                user_id=user.id,
                action="jobs_wait_changed",
                status="success",
                details=f"host wait {before}s → {after}s",
                finished_at=datetime.utcnow(),
            )
        )
        session.commit()
    return RedirectResponse(
        _settings_url("general", jobs_wait_saved="1"), status_code=303
    )


@router.post("/herder-backups/oidc")
async def save_oidc_settings(
    oidc_enabled: Optional[str] = Form(None),
    oidc_display_name: str = Form("SSO"),
    oidc_issuer: str = Form(""),
    oidc_client_id: str = Form(""),
    oidc_client_secret: str = Form(""),
    oidc_scopes: str = Form("openid email profile"),
    oidc_role_claim: str = Form("groups"),
    oidc_role_map: str = Form("{}"),
    oidc_default_role: str = Form("viewer"),
    oidc_allowed_email_domains: str = Form(""),
    oidc_sync_roles_on_login: Optional[str] = Form(None),
    oidc_auto_link_by_email: Optional[str] = Form(None),
    oidc_require_email_verified: Optional[str] = Form(None),
    oidc_require_sso: Optional[str] = Form(None),
    user: User = Depends(get_admin_user),
):
    from ..services.demo import http_403_if_demo

    http_403_if_demo("settings_write")
    del user
    import json

    from ..security.auth import normalize_role, VALID_ROLES
    from ..services import oidc_svc as oidc

    role_map_raw = (oidc_role_map or "{}").strip() or "{}"
    try:
        parsed = json.loads(role_map_raw)
        if not isinstance(parsed, dict):
            raise ValueError("role map must be a JSON object")
        # normalize values
        cleaned = {}
        for k, v in parsed.items():
            role = normalize_role(str(v))
            if role not in VALID_ROLES:
                raise ValueError(f"invalid role for {k}")
            cleaned[str(k).strip()] = role
        role_map_store = json.dumps(cleaned)
    except Exception as e:
        return RedirectResponse(
            _settings_url("general", oidc_error=f"Role map: {e}"[:120]),
            status_code=303,
        )

    default_role = normalize_role(oidc_default_role)
    if default_role not in VALID_ROLES:
        default_role = "viewer"

    partial = {
        "oidc_enabled": _form_on(oidc_enabled),
        "oidc_display_name": (oidc_display_name or "SSO").strip()[:64] or "SSO",
        "oidc_issuer": oidc.normalize_issuer(oidc_issuer)[:512],
        "oidc_client_id": (oidc_client_id or "").strip()[:256],
        "oidc_scopes": (oidc_scopes or "openid email profile").strip()[:256],
        "oidc_role_claim": (oidc_role_claim or "groups").strip()[:128] or "groups",
        "oidc_role_map": role_map_store,
        "oidc_default_role": default_role,
        "oidc_allowed_email_domains": (oidc_allowed_email_domains or "").strip()[:500],
        "oidc_sync_roles_on_login": _form_on(oidc_sync_roles_on_login),
        "oidc_auto_link_by_email": _form_on(oidc_auto_link_by_email),
        "oidc_require_email_verified": _form_on(oidc_require_email_verified),
        "oidc_require_sso": _form_on(oidc_require_sso),
    }
    secret = (oidc_client_secret or "").strip()
    if secret:
        try:
            partial["oidc_client_secret_encrypted"] = oidc.set_client_secret_encrypted(secret)
        except Exception as e:
            return RedirectResponse(
                _settings_url("general", oidc_error=f"Secret encrypt failed: {e}"[:120]),
                status_code=303,
            )
    elif partial["oidc_enabled"] and not (
        app_cfg.load_settings().get("oidc_client_secret_encrypted") or ""
    ).strip():
        return RedirectResponse(
            _settings_url("general", oidc_error="Client secret is required when enabling SSO"),
            status_code=303,
        )

    try:
        app_cfg.save_settings(partial)
        oidc.clear_discovery_cache()
    except Exception as e:
        return RedirectResponse(
            _settings_url("general", oidc_error=str(e)[:120]), status_code=303
        )
    return RedirectResponse(_settings_url("general", oidc_saved="1"), status_code=303)


@router.post("/herder-backups/alerts/policy")
async def save_alerts_policy(
    request: Request,
    user: User = Depends(get_admin_user),
    session: Session = Depends(get_session),
):
    from ..services import alert_policy as apol
    from ..services.demo import http_403_if_demo

    http_403_if_demo("settings_write")
    form = await request.form()
    before = apol.raw_policy()
    policy = apol.policy_from_form(form)
    try:
        app_cfg.save_settings({"alert_type_policy": policy})
        inv_on = True
        cats = policy.get("categories") or {}
        inv = cats.get("inventory") if isinstance(cats, dict) else None
        if isinstance(inv, dict) and "enabled" in inv:
            inv_on = bool(inv.get("enabled"))
        types = policy.get("types") if isinstance(policy.get("types"), dict) else {}
        if isinstance(types.get("stack_container_down"), dict) and "enabled" in types["stack_container_down"]:
            inv_on = bool(types["stack_container_down"]["enabled"])
        app_cfg.save_settings({"stack_inventory_down_alerts": inv_on})
    except Exception as e:
        return RedirectResponse(
            _settings_url("alerts", alerts_error=str(e)[:120]), status_code=303
        )
    after = apol.raw_policy()
    details = apol.policy_audit_summary(before, after)
    session.add(
        make_audit_log(
            user_id=user.id,
            action="alert_policy_changed",
            status="success",
            details=details,
            finished_at=datetime.utcnow(),
        )
    )
    session.commit()
    return RedirectResponse(
        _settings_url("alerts", policy_saved="1") + "#alerts-policy", status_code=303
    )


@router.post("/herder-backups/alerts/host-unreachable")
async def save_host_unreachable(
    request: Request,
    user: User = Depends(get_admin_user),
    session: Session = Depends(get_session),
):
    """Quiet time and on/off for the host unreachable alert."""
    from ..services import alert_policy as apol
    from ..services.demo import http_403_if_demo
    from ..services.host_posture import quiet_hours_from_amount, sync_host_posture_alerts

    http_403_if_demo("settings_write")
    form = await request.form()
    enabled = str(form.get("enabled") or "") in ("1", "on", "true", "yes")
    unit = "days" if str(form.get("quiet_unit") or "").strip().lower() == "days" else "hours"
    hours = quiet_hours_from_amount(form.get("quiet_amount"), unit)
    try:
        apol.set_type_override(
            "host_unreachable",
            enabled=enabled,
            quiet_hours=hours,
            quiet_unit=unit,
        )
        sync_host_posture_alerts(session)
    except Exception as e:
        return RedirectResponse(
            _settings_url("alerts", alerts_error=str(e)[:120]), status_code=303
        )
    state = "on" if enabled else "off"
    session.add(
        make_audit_log(
            user_id=user.id,
            action="alert_policy_changed",
            status="success",
            details=f"host unreachable {state}, quiet {hours}h",
            finished_at=datetime.utcnow(),
        )
    )
    session.commit()
    return RedirectResponse(
        _settings_url("alerts", host_unreachable_saved="1") + "#host-unreachable",
        status_code=303,
    )


def _mute_window_label(rule) -> str:
    from ..services import alert_mute as mute_svc

    start = mute_svc.local_input_value(rule.starts_at).replace("T", " ")
    end = mute_svc.local_input_value(rule.ends_at).replace("T", " ")
    if rule.starts_at is None and rule.ends_at is None:
        return "Always"
    if rule.starts_at is None:
        return f"Until {end}"
    return f"{start} to {end}"


def _mute_state(rule) -> str:
    from ..services import alert_mute as mute_svc

    if mute_svc.is_active(rule):
        return "Active"
    if rule.starts_at is not None and datetime.utcnow() < rule.starts_at:
        return "Not started"
    return "Ended"


def _mute_form_int(raw) -> Optional[int]:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None


@router.post("/herder-backups/alerts/mute")
async def create_alert_mute_rule(
    request: Request,
    user: User = Depends(get_admin_user),
    session: Session = Depends(get_session),
):
    from ..services import alert_mute as mute_svc
    from ..services.demo import http_403_if_demo

    http_403_if_demo("settings_write")
    form = await request.form()
    try:
        starts_at = mute_svc.parse_local_instant(form.get("starts_at"))
        ends_at = mute_svc.parse_local_instant(form.get("ends_at"))
        row = mute_svc.create_rule(
            session,
            kind=str(form.get("kind") or "").strip(),
            server_id=_mute_form_int(form.get("server_id")),
            alert_type=str(form.get("alert_type") or "").strip() or None,
            starts_at=starts_at,
            ends_at=ends_at,
        )
    except mute_svc.MuteRejected as e:
        return RedirectResponse(
            _settings_url("alerts", alerts_error=str(e)[:120]) + "#alerts-mute",
            status_code=303,
        )
    except ValueError:
        return RedirectResponse(
            _settings_url("alerts", alerts_error="Enter a valid time") + "#alerts-mute",
            status_code=303,
        )
    session.add(
        make_audit_log(
            user_id=user.id,
            action="alert_mute_created",
            status="success",
            details=mute_svc.audit_details(row),
            finished_at=datetime.utcnow(),
        )
    )
    session.commit()
    return RedirectResponse(
        _settings_url("alerts", mute_saved="1") + "#alerts-mute", status_code=303
    )


@router.post("/herder-backups/alerts/mute/{rule_id}")
async def update_alert_mute_rule(
    rule_id: int,
    request: Request,
    user: User = Depends(get_admin_user),
    session: Session = Depends(get_session),
):
    from ..services import alert_mute as mute_svc
    from ..services.demo import http_403_if_demo

    http_403_if_demo("settings_write")
    form = await request.form()
    try:
        starts_at = mute_svc.parse_local_instant(form.get("starts_at"))
        ends_at = mute_svc.parse_local_instant(form.get("ends_at"))
        row = mute_svc.update_window(
            session,
            rule_id,
            starts_at=starts_at,
            ends_at=ends_at,
            starts_set=True,
            ends_set=True,
        )
    except mute_svc.MuteRejected as e:
        return RedirectResponse(
            _settings_url("alerts", alerts_error=str(e)[:120]) + "#alerts-mute",
            status_code=303,
        )
    except ValueError:
        return RedirectResponse(
            _settings_url("alerts", alerts_error="Enter a valid time") + "#alerts-mute",
            status_code=303,
        )
    session.add(
        make_audit_log(
            user_id=user.id,
            action="alert_mute_updated",
            status="success",
            details=mute_svc.audit_details(row),
            finished_at=datetime.utcnow(),
        )
    )
    session.commit()
    return RedirectResponse(
        _settings_url("alerts", mute_saved="1") + "#alerts-mute", status_code=303
    )


@router.post("/herder-backups/alerts/mute/{rule_id}/delete")
async def delete_alert_mute_rule(
    rule_id: int,
    user: User = Depends(get_admin_user),
    session: Session = Depends(get_session),
):
    from ..services import alert_mute as mute_svc
    from ..services.demo import http_403_if_demo

    http_403_if_demo("settings_write")
    try:
        row = mute_svc.delete_rule(session, rule_id)
    except mute_svc.MuteRejected as e:
        return RedirectResponse(
            _settings_url("alerts", alerts_error=str(e)[:120]) + "#alerts-mute",
            status_code=303,
        )
    session.add(
        make_audit_log(
            user_id=user.id,
            action="alert_mute_deleted",
            status="success",
            details=mute_svc.audit_details(row),
            finished_at=datetime.utcnow(),
        )
    )
    session.commit()
    return RedirectResponse(
        _settings_url("alerts", mute_saved="1") + "#alerts-mute", status_code=303
    )


@router.post("/herder-backups/alerts/webhook")
async def save_alerts_webhook(
    request: Request,
    webhook_enabled: Optional[str] = Form(None),
    webhook_url: str = Form(""),
    webhook_number: str = Form(""),
    webhook_recipients: str = Form(""),
    webhook_secret: str = Form(""),
    webhook_min_severity: str = Form("warning"),
    webhook_events_notifications: Optional[str] = Form(None),
    webhook_events_jobs: Optional[str] = Form(None),
    webhook_events_backup: Optional[str] = Form(None),
    user: User = Depends(get_admin_user),
):
    from ..services.demo import http_403_if_demo
    from ..services import alert_policy as apol
    http_403_if_demo("settings_write")
    del user
    from ..services import alert_channels as alert_ch

    try:
        url = alert_ch.validate_webhook_url(webhook_url)
        form = await request.form()
        cats = apol.allowlist_from_form(
            form, prefix="webhook_cat_", submitted_key="webhook_cats_submitted"
        )
        partial: dict = {
            "webhook_enabled": _form_on(webhook_enabled),
            "webhook_url": url,
            "webhook_number": (webhook_number or "").strip()[:80],
            "webhook_recipients": (webhook_recipients or "").strip()[:500],
            "webhook_min_severity": (webhook_min_severity or "warning").lower()
            if (webhook_min_severity or "").lower() in ("info", "warning", "critical")
            else "warning",
            "webhook_events_notifications": _form_on(webhook_events_notifications),
            "webhook_events_jobs": _form_on(webhook_events_jobs),
            "webhook_events_backup": _form_on(webhook_events_backup),
        }
        if cats is not None:
            partial["webhook_notify_categories"] = cats
        if (webhook_secret or "").strip():
            partial["webhook_secret"] = webhook_secret.strip()[:200]
        app_cfg.save_settings(partial)
    except ValueError as e:
        return RedirectResponse(
            _settings_url("alerts", alerts_error=str(e)[:120]), status_code=303
        )
    except Exception as e:
        return RedirectResponse(
            _settings_url("alerts", alerts_error=str(e)[:120]), status_code=303
        )
    return RedirectResponse(
        _settings_url("alerts", webhook_saved="1") + "#alerts-webhook", status_code=303
    )


@router.post("/herder-backups/alerts/webhook/test")
async def test_alerts_webhook(
    webhook_enabled: Optional[str] = Form(None),
    webhook_url: str = Form(""),
    webhook_number: str = Form(""),
    webhook_recipients: str = Form(""),
    webhook_secret: str = Form(""),
    webhook_min_severity: str = Form("warning"),
    webhook_events_notifications: Optional[str] = Form(None),
    webhook_events_jobs: Optional[str] = Form(None),
    webhook_events_backup: Optional[str] = Form(None),
    user: User = Depends(get_admin_user),
):
    from ..services.demo import http_403_if_demo
    http_403_if_demo("settings_write")
    """Save form first (so test uses current fields), then POST a test payload."""
    del webhook_events_notifications, webhook_events_jobs, webhook_events_backup
    from ..services import alert_channels as alert_ch

    try:
        url = alert_ch.validate_webhook_url(webhook_url)
        partial: dict = {
            "webhook_enabled": True if url else _form_on(webhook_enabled),
            "webhook_url": url,
            "webhook_number": (webhook_number or "").strip()[:80],
            "webhook_recipients": (webhook_recipients or "").strip()[:500],
            "webhook_min_severity": (webhook_min_severity or "warning").lower()
            if (webhook_min_severity or "").lower() in ("info", "warning", "critical")
            else "warning",
        }
        if (webhook_secret or "").strip():
            partial["webhook_secret"] = webhook_secret.strip()[:200]
        if url:
            partial["webhook_enabled"] = True
        app_cfg.save_settings(partial)
        result = alert_ch.send_webhook(
            "PiHerder webhook test",
            event="test",
            severity="info",
            extra={"source": "settings_test", "admin": getattr(user, "email", "")},
        )
        if not result.get("ok"):
            return RedirectResponse(
                _settings_url(
                    "alerts",
                    alerts_error=(result.get("error") or "test failed")[:120],
                ),
                status_code=303,
            )
    except Exception as e:
        return RedirectResponse(
            _settings_url("alerts", alerts_error=str(e)[:120]), status_code=303
        )
    return RedirectResponse(
        _settings_url("alerts", webhook_test="1") + "#alerts-webhook", status_code=303
    )


@router.post("/herder-backups/alerts/smtp")
async def save_alerts_smtp(
    request: Request,
    smtp_enabled: Optional[str] = Form(None),
    smtp_host: str = Form(""),
    smtp_port: int = Form(587),
    smtp_security: str = Form("starttls"),
    smtp_username: str = Form(""),
    smtp_password: str = Form(""),
    clear_smtp_password: Optional[str] = Form(None),
    smtp_from_email: str = Form(""),
    smtp_from_name: str = Form("PiHerder"),
    smtp_alert_to: str = Form(""),
    smtp_alert_enabled: Optional[str] = Form(None),
    smtp_alert_min_severity: str = Form("warning"),
    smtp_password_reset_enabled: Optional[str] = Form(None),
    user: User = Depends(get_admin_user),
):
    from ..services.demo import http_403_if_demo
    http_403_if_demo("settings_write")
    del user
    from ..services import alert_channels as alert_ch
    from ..services import alert_policy as apol

    try:
        sec = (smtp_security or "starttls").lower()
        if sec not in ("none", "starttls", "ssl"):
            sec = "starttls"
        sev = (smtp_alert_min_severity or "warning").lower()
        if sev not in ("info", "warning", "critical"):
            sev = "warning"
        port = max(1, min(65535, int(smtp_port or 587)))
        smtp_partial: dict = {
                "smtp_enabled": _form_on(smtp_enabled),
                "smtp_host": (smtp_host or "").strip()[:200],
                "smtp_port": port,
                "smtp_security": sec,
                "smtp_username": (smtp_username or "").strip()[:200],
                "smtp_from_email": (smtp_from_email or "").strip()[:200],
                "smtp_from_name": (smtp_from_name or "PiHerder").strip()[:80] or "PiHerder",
                "smtp_alert_to": (smtp_alert_to or "").strip()[:500],
                "smtp_alert_enabled": _form_on(smtp_alert_enabled),
                "smtp_alert_min_severity": sev,
                "smtp_password_reset_enabled": _form_on(smtp_password_reset_enabled),
        }
        form = await request.form()
        cats = apol.allowlist_from_form(
            form, prefix="smtp_cat_", submitted_key="smtp_cats_submitted"
        )
        if cats is not None:
            smtp_partial["smtp_notify_categories"] = cats
        app_cfg.save_settings(smtp_partial)
        if _form_on(clear_smtp_password):
            alert_ch.clear_smtp_password()
        elif (smtp_password or "").strip():
            alert_ch.set_smtp_password(smtp_password)
    except Exception as e:
        return RedirectResponse(
            _settings_url("alerts", alerts_error=str(e)[:120]), status_code=303
        )
    return RedirectResponse(
        _settings_url("alerts", smtp_saved="1") + "#alerts-smtp", status_code=303
    )


@router.post("/herder-backups/alerts/smtp/test")
async def test_alerts_smtp(
    to: str = Form(...),
    user: User = Depends(get_admin_user),
):
    from ..services.demo import http_403_if_demo
    http_403_if_demo("settings_write")
    del user
    from ..services import alert_channels as alert_ch

    result = alert_ch.send_test_email((to or "").strip())
    if not result.get("ok"):
        return RedirectResponse(
            _settings_url(
                "alerts",
                alerts_error=(result.get("error") or "send failed")[:120],
            ),
            status_code=303,
        )
    return RedirectResponse(
        _settings_url("alerts", smtp_test="1") + "#alerts-smtp", status_code=303
    )


@router.post("/herder-backups/data-cleanup/config")
async def save_data_cleanup_config(
    data_cleanup_enabled: Optional[str] = Form(None),
    data_cleanup_cron: str = Form("30 4 * * *"),
    data_cleanup_jobs_enabled: Optional[str] = Form(None),
    data_cleanup_jobs_days: int = Form(30),
    data_cleanup_audit_enabled: Optional[str] = Form(None),
    data_cleanup_audit_days: int = Form(30),
    data_cleanup_nmap_enabled: Optional[str] = Form(None),
    data_cleanup_nmap_days: int = Form(30),
    user: User = Depends(get_admin_user),
):
    from ..services.demo import http_403_if_demo
    http_403_if_demo("settings_write")
    enabled = _form_on(data_cleanup_enabled)
    cron = (data_cleanup_cron or "").strip() or "30 4 * * *"
    if enabled:
        try:
            app_cfg.validate_cron_expression(cron)
        except ValueError as e:
            return RedirectResponse(
                _settings_url("general", error=str(e)[:120]), status_code=303
            )
    try:
        app_cfg.save_settings(
            {
                "data_cleanup_enabled": enabled,
                "data_cleanup_cron": cron,
                "data_cleanup_jobs_enabled": _form_on(data_cleanup_jobs_enabled),
                "data_cleanup_jobs_days": sdc._clamp_days(data_cleanup_jobs_days),
                "data_cleanup_audit_enabled": _form_on(data_cleanup_audit_enabled),
                "data_cleanup_audit_days": sdc._clamp_days(data_cleanup_audit_days),
                "data_cleanup_nmap_enabled": _form_on(data_cleanup_nmap_enabled),
                "data_cleanup_nmap_days": sdc._clamp_days(data_cleanup_nmap_days),
            }
        )
        sched, has = _scheduler()
        sync_stale_data_cleanup_schedule(sched, has)
    except Exception as e:
        return RedirectResponse(
            _settings_url("general", error=str(e)[:120]), status_code=303
        )
    return RedirectResponse(
        _settings_url("general", data_cleanup_saved="1"), status_code=303
    )


@router.post("/herder-backups/data-cleanup/run")
async def run_data_cleanup_now(
    dry_run: Optional[str] = Form("0"),
    user: User = Depends(get_admin_user),
    session: Session = Depends(get_session),
):
    """Queue stale_data_cleanup Job (live or dry-run)."""
    from ..services.demo import http_403_if_demo

    http_403_if_demo("settings_write")
    is_dry = dry_run in ("1", "on", "true", "yes")
    try:
        sdc.enqueue_stale_data_cleanup(
            session, user_id=user.id, dry_run=is_dry
        )
    except Exception as e:
        return RedirectResponse(
            _settings_url("general", error=str(e)[:160]), status_code=303
        )
    return RedirectResponse(
        f"/jobs?job_type=stale_data_cleanup&active_only=1",
        status_code=303,
    )


@router.post("/herder-backups/update-checks")
async def save_update_check_defaults(
    os_check_global_enabled: Optional[str] = Form(None),
    os_check_cron: str = Form("0 0 * * *"),
    container_check_global_enabled: Optional[str] = Form(None),
    container_check_cron: str = Form("0 0 * * *"),
    update_check_jitter: Optional[str] = Form(None),
    backup_cron: str = Form("0 2 * * *"),
    apply_to_all: Optional[str] = Form(None),
    enable_feature_flags: Optional[str] = Form(None),
    enable_backups: Optional[str] = Form(None),
    user: User = Depends(get_admin_user),
):
    from ..services.demo import http_403_if_demo
    http_403_if_demo("settings_write")
    os_on = _form_on(os_check_global_enabled)
    cont_on = _form_on(container_check_global_enabled)
    jitter = _form_on(update_check_jitter)
    do_apply = _form_on(apply_to_all)
    os_cron = (os_check_cron or "").strip() or "0 0 * * *"
    cont_cron = (container_check_cron or "").strip() or "0 0 * * *"
    bak_cron = (backup_cron or "").strip() or "0 2 * * *"
    try:
        if os_on:
            app_cfg.validate_cron_expression(os_cron)
        if cont_on:
            app_cfg.validate_cron_expression(cont_cron)
        app_cfg.validate_cron_expression(bak_cron)
    except ValueError as e:
        return RedirectResponse(
            _settings_url("fleet", error=str(e)[:120]), status_code=303
        )

    try:
        previous = app_cfg.load_settings()
        old_backup = (previous.get("backup_cron") or "0 2 * * *").strip() or "0 2 * * *"
        try:
            old_backup = app_cfg.validate_cron_expression(old_backup)
        except ValueError:
            pass
        old_flags = {
            "os_check_global_enabled": bool(previous.get("os_check_global_enabled", True)),
            "os_check_cron": previous.get("os_check_cron") or "0 0 * * *",
            "container_check_global_enabled": bool(
                previous.get("container_check_global_enabled", True)
            ),
            "container_check_cron": previous.get("container_check_cron") or "0 0 * * *",
            "update_check_jitter": bool(previous.get("update_check_jitter", True)),
        }
        app_cfg.save_settings(
            {
                "os_check_global_enabled": os_on,
                "os_check_cron": os_cron,
                "container_check_global_enabled": cont_on,
                "container_check_cron": cont_cron,
                "update_check_jitter": jitter,
                "backup_cron": bak_cron,
            }
        )
        applied = {
            "os_applied": 0,
            "container_applied": 0,
            "servers_total": 0,
            "flags_os": 0,
            "flags_container": 0,
            "flags_backup": 0,
            "backup_scheduled": 0,
        }
        from .. import database as dbmod

        if do_apply:
            with Session(dbmod.get_engine()) as db:
                applied = ucc.apply_global_update_checks_to_all(
                    db,
                    os_enabled=os_on,
                    os_cron=os_cron,
                    container_enabled=cont_on,
                    container_cron=cont_cron,
                    jitter=jitter,
                    only_patch_enabled=False,
                    enable_feature_flags=_form_on(enable_feature_flags),
                    enable_backups=_form_on(enable_backups),
                    backup_cron=bak_cron,
                )
        if do_apply or old_backup != bak_cron:
            sched, has = _scheduler()
            sync_all_server_cron_jobs(sched, has)
        from ..services.server_audit import record_server_audit

        with Session(dbmod.get_engine()) as db:
            record_server_audit(
                db,
                server_id=None,
                user_id=getattr(user, "id", None),
                action="fleet_update_checks",
                details={
                    "backup_cron": {"from": old_backup, "to": bak_cron},
                    "os_check_global_enabled": {
                        "from": old_flags["os_check_global_enabled"],
                        "to": os_on,
                    },
                    "os_check_cron": {"from": old_flags["os_check_cron"], "to": os_cron},
                    "container_check_global_enabled": {
                        "from": old_flags["container_check_global_enabled"],
                        "to": cont_on,
                    },
                    "container_check_cron": {
                        "from": old_flags["container_check_cron"],
                        "to": cont_cron,
                    },
                    "update_check_jitter": {
                        "from": old_flags["update_check_jitter"],
                        "to": jitter,
                    },
                    "apply_to_all": do_apply,
                    "enable_feature_flags": _form_on(enable_feature_flags),
                    "enable_backups": _form_on(enable_backups),
                    "applied": {
                        "servers_total": applied.get("servers_total", 0),
                        "os_applied": applied.get("os_applied", 0),
                        "container_applied": applied.get("container_applied", 0),
                        "flags_os": applied.get("flags_os", 0),
                        "flags_container": applied.get("flags_container", 0),
                        "flags_backup": applied.get("flags_backup", 0),
                        "backup_scheduled": applied.get("backup_scheduled", 0),
                    },
                },
            )
            db.commit()
    except Exception as e:
        return RedirectResponse(
            _settings_url("fleet", error=str(e)[:120]), status_code=303
        )

    return RedirectResponse(
        _settings_url(
            "fleet",
            update_checks_saved="1",
            os=str(applied.get("os_applied", 0)),
            cont=str(applied.get("container_applied", 0)),
            total=str(applied.get("servers_total", 0)),
            flags_os=str(applied.get("flags_os", 0)),
            flags_cont=str(applied.get("flags_container", 0)),
            flags_bak=str(applied.get("flags_backup", 0)),
            bak_sched=str(applied.get("backup_scheduled", 0)),
            applied="1" if do_apply else "0",
        ),
        status_code=303,
    )


@router.post("/herder-backups/timezone")
async def save_timezone(
    timezone: str = Form("UTC"),
    user: User = Depends(get_admin_user),
):
    from ..services.demo import http_403_if_demo
    http_403_if_demo("settings_write")
    try:
        app_cfg.set_app_timezone(timezone)
        sched, has = _scheduler()
        sync_herder_backup_schedule(sched, has)
    except Exception as e:
        return RedirectResponse(
            _settings_url("general", error=str(e)[:120]), status_code=303
        )
    return RedirectResponse(_settings_url("general", config_saved="1"), status_code=303)


@router.post("/herder-backups/delete")
async def delete_herder_backup(
    name: str = Form(...),
    user: User = Depends(get_admin_user),
):
    from ..services.demo import http_403_if_demo
    http_403_if_demo("herder_restore")
    deleted = False
    for root in hb.archive_dir_candidates():
        p = root / name
        if p.exists() and str(p).startswith(str(root)) and p.suffix == ".gz":
            try:
                p.unlink()
                deleted = True
            except Exception:
                pass
            break
    return RedirectResponse(
        _settings_url("backup", deleted="1")
        if deleted
        else _settings_url("backup", error="delete_failed"),
        status_code=303,
    )
