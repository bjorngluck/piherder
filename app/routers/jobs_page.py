"""Fleet-wide Jobs / task list (audit-style feed)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlmodel import select

from .. import templates as templates_mod
from ..database import get_session
from ..models import Job, Server, User
from ..security.auth import get_admin_user, get_current_user
from ..services import jobs as job_service
from ..services.app_settings import calendar_today_in_app_tz, format_datetime_in_app_tz

from ..services import list_query as lq

router = APIRouter()

PER_PAGE_CHOICES = lq.PER_PAGE_CHOICES


def _parse_date_start(s: str | None):
    if not s or not str(s).strip():
        return None
    try:
        return datetime.strptime(str(s).strip()[:10], "%Y-%m-%d")
    except Exception:
        return None


def _parse_date_end(s: str | None):
    """Inclusive end-of-day for date_to filter."""
    d = _parse_date_start(s)
    if d is None:
        return None
    return d + timedelta(days=1) - timedelta(microseconds=1)


@router.get("/jobs", response_class=HTMLResponse)
async def jobs_page(
    request: Request,
    user: User = Depends(get_current_user),
    server_id: Optional[str] = None,
    status: Optional[str] = None,
    job_type: Optional[str] = None,
    active_only: Optional[str] = None,
    date_from: str = "",
    date_to: str = "",
    show_routine: Optional[str] = None,
    page: int = 1,
    per_page: int = 20,
):
    """Task list across the fleet — similar feed layout to Audit."""
    servers_list: list = []
    rows: list = []
    active_count = 0
    total = 0
    distinct_types: list = []
    distinct_statuses = ["pending", "running", "success", "failed", "cancelled"]
    pulse: dict = {
        "running": 0,
        "pending": 0,
        "success": 0,
        "failed": 0,
        "cancelled": 0,
        "sample": 0,
        "active": 0,
        "by_type": [],
        "avg_queue_s": None,
        "avg_queue_label": "—",
        "queue_samples": 0,
    }
    sid: int | None = None
    only_active = active_only in ("1", "on", "true", "yes")
    show_snapshots = show_routine in ("1", "on", "true", "yes")
    hide_routine = (not show_snapshots) and (job_type or "") != "host_facts"
    per_page = lq.per_page_from_request(request)
    page = lq.page_from_request(request)
    df = _parse_date_start(date_from)
    dt = _parse_date_end(date_to)

    try:
        with next(get_session()) as s:
            servers_list = list(s.exec(select(Server).order_by(Server.name)).all())
            name_map = {srv.id: srv.name for srv in servers_list}
            if server_id and str(server_id).strip():
                try:
                    sid = int(server_id)
                except ValueError:
                    sid = None
            total = job_service.count_jobs(
                s,
                server_id=sid,
                status=None if only_active else (status or None),
                job_type=job_type or None,
                active_only=only_active,
                date_from=df,
                date_to=dt,
                hide_routine=hide_routine,
            )
            total_pages = max(1, (total + per_page - 1) // per_page) if total else 1
            if page > total_pages:
                page = total_pages
            offset = (page - 1) * per_page
            jobs = job_service.list_jobs(
                s,
                server_id=sid,
                status=None if only_active else (status or None),
                job_type=job_type or None,
                active_only=only_active,
                date_from=df,
                date_to=dt,
                hide_routine=hide_routine,
                limit=per_page,
                offset=offset,
            )
            active_count = job_service.count_jobs(
                s, server_id=sid, active_only=True, date_from=df, date_to=dt
            )
            recent = s.exec(select(Job).order_by(Job.created_at.desc()).limit(200)).all()
            distinct_types = sorted({j.job_type for j in recent if j.job_type})
            pulse = {
                "running": 0,
                "pending": 0,
                "success": 0,
                "failed": 0,
                "cancelled": 0,
                "sample": len(recent),
                "active": active_count,
                "by_type": [],
                "avg_queue_s": None,
                "avg_queue_label": "—",
                "queue_samples": 0,
            }
            type_counts: dict[str, int] = {}
            queue_secs: list[float] = []
            for j in recent:
                if hide_routine and (j.job_type or "") == "host_facts" and (j.status or "") == "success":
                    continue
                st = (j.status or "").lower()
                if st in pulse:
                    pulse[st] += 1
                jt = (j.job_type or "other").strip() or "other"
                type_counts[jt] = type_counts.get(jt, 0) + 1
                # Queue wait = start − create (only when both known)
                if j.started_at and j.created_at:
                    try:
                        delta = (j.started_at - j.created_at).total_seconds()
                        if delta >= 0:
                            queue_secs.append(float(delta))
                    except Exception:
                        pass
            ranked_t = sorted(type_counts.items(), key=lambda kv: (-kv[1], kv[0]))
            max_t = ranked_t[0][1] if ranked_t else 1
            shown = sum(type_counts.values())
            pulse["sample"] = shown
            pulse["by_type"] = [
                {
                    "id": jt,
                    "label": job_service.job_type_label(jt),
                    "count": n,
                    "pct": round(100.0 * n / max(1, shown), 1),
                    "bar": round(100.0 * n / max(1, max_t), 1),
                }
                for jt, n in ranked_t[:10]
            ]
            if queue_secs:
                avg = sum(queue_secs) / len(queue_secs)
                pulse["avg_queue_s"] = round(avg, 1)
                pulse["queue_samples"] = len(queue_secs)
                if avg < 60:
                    pulse["avg_queue_label"] = f"{avg:.0f}s"
                elif avg < 3600:
                    pulse["avg_queue_label"] = f"{avg / 60:.1f}m"
                else:
                    pulse["avg_queue_label"] = f"{avg / 3600:.1f}h"
            for j in jobs:
                d = job_service.job_public_dict(j, detail=True)
                d["server_name"] = name_map.get(j.server_id) if j.server_id else None
                when = j.finished_at or j.started_at or j.created_at
                d["when_display"] = format_datetime_in_app_tz(when) if when else "—"
                d["when_label"] = (
                    "Finished" if j.finished_at else "Started" if j.started_at else "Queued"
                )
                rows.append(d)
    except Exception:
        rows = []
        servers_list = []
        total = 0
        total_pages = 1
        page = 1

    total_pages = max(1, (total + per_page - 1) // per_page) if total else 1

    resp = templates_mod.templates.TemplateResponse(
        request=request,
        name="jobs.html",
        context={
            "title": "Jobs",
            "user": user,
            "jobs": rows,
            "servers": servers_list,
            "server_id": sid or "",
            "status": status or "",
            "job_type": job_type or "",
            "active_only": only_active,
            "show_routine": show_snapshots,
            "date_from": date_from or "",
            "date_to": date_to or "",
            "app_date_today": calendar_today_in_app_tz(),
            "active_count": active_count,
            "job_types": distinct_types,
            "statuses": distinct_statuses,
            "type_labels": job_service.JOB_TYPE_LABELS,
            "page": page,
            "per_page": per_page,
            "per_page_choices": list(PER_PAGE_CHOICES),
            "total": total,
            "total_pages": total_pages,
            "pulse": pulse,
        },
    )
    return lq.attach_per_page_cookie(resp, per_page)


@router.get("/jobs/{job_id}", response_class=JSONResponse)
async def job_detail_api(
    job_id: int,
    session=Depends(get_session),
    user: User = Depends(get_current_user),
):
    """JSON detail for jobs modal / API consumers / JobHold poll (no server)."""
    # Use Depends(get_session) so TestClient overrides and request-scoped sessions work.
    job = session.get(Job, job_id)
    if not job:
        return JSONResponse({"error": "not found"}, status_code=404)
    d = job_service.job_public_dict(job, detail=True)
    if job.server_id:
        srv = session.get(Server, job.server_id)
        d["server_name"] = srv.name if srv else None
    when = job.finished_at or job.started_at or job.created_at
    d["when_display"] = format_datetime_in_app_tz(when) if when else "—"
    # JobHold expects job_id + log_lines (same shape as /servers/{id}/jobs/{id})
    d["job_id"] = job.id
    if "log_lines" not in d:
        d["log_lines"] = d.get("log_tail") or []
    return d


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(
    request: Request,
    job_id: int,
    session=Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Cancel a pending/running job (Jobs screen or fetch).

    Returns JSON for ``Accept: application/json`` / XHR, else redirect to /jobs.
    """
    job = session.get(Job, job_id)
    if not job:
        wants_json = _wants_json(request)
        if wants_json:
            return JSONResponse({"error": "not found"}, status_code=404)
        raise HTTPException(status_code=404, detail="Job not found")
    try:
        job = job_service.cancel_job(session, job, user_id=user.id)
    except job_service.JobNotCancellable as e:
        if _wants_json(request):
            return JSONResponse(
                {"error": e.message, "job": job_service.job_public_dict(job)},
                status_code=409,
            )
        return RedirectResponse(
            f"/jobs?error=cancel&msg={quote(e.message)}",
            status_code=303,
        )
    d = job_service.job_public_dict(job, detail=True)
    if job.server_id:
        srv = session.get(Server, job.server_id)
        d["server_name"] = srv.name if srv else None

    if _wants_json(request):
        return JSONResponse({"ok": True, "job": d})
    return RedirectResponse(f"/jobs?cancelled={job_id}", status_code=303)


@router.post("/jobs/{job_id}/approve")
async def approve_job(
    request: Request,
    job_id: int,
    session=Depends(get_session),
    user: User = Depends(get_admin_user),
):
    """Approve a pending destructive proposal. Runs the delete."""
    from ..services import destructive_jobs
    from ..services.demo import http_403_if_demo

    job = session.get(Job, job_id)
    wants_json = _wants_json(request) or (request.headers.get("x-piherder-approve") or "") == "1"
    if not job or job.job_type != destructive_jobs.JOB_TYPE:
        if wants_json:
            return JSONResponse({"error": "not found"}, status_code=404)
        raise HTTPException(status_code=404, detail="Job not found")
    try:
        http_403_if_demo("docker_write")
        job = destructive_jobs.approve(session, job, user_id=user.id)
    except destructive_jobs.DestructiveJobError as exc:
        if wants_json:
            return JSONResponse({"error": exc.detail}, status_code=exc.status_code)
        return RedirectResponse(
            f"/jobs?error=approve&msg={quote(exc.detail)}",
            status_code=303,
        )
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "Approval refused"
        if wants_json:
            return JSONResponse({"error": detail}, status_code=exc.status_code)
        return RedirectResponse(
            f"/jobs?error=approve&msg={quote(detail)}",
            status_code=303,
        )
    payload = destructive_jobs.public_job(job)
    if wants_json:
        body = {"ok": job.status == "succeeded", "job": payload}
        if job.status != "succeeded":
            body["error"] = "Volume prune failed"
        return JSONResponse(body)
    return RedirectResponse(f"/jobs?approved={job_id}", status_code=303)


def _wants_json(request: Request) -> bool:
    accept = (request.headers.get("accept") or "").lower()
    if "application/json" in accept:
        return True
    if (request.headers.get("x-requested-with") or "").lower() == "xmlhttprequest":
        return True
    # fetch() from Jobs UI always sends this
    if (request.headers.get("x-piherder-cancel") or "") == "1":
        return True
    return False
