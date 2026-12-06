"""SiteWatcher catalog entry: read a public status page. No writes."""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlmodel import Session

from .. import templates as templates_mod
from ..database import get_session
from ..models import Integration, User
from ..security.auth import get_operator_user
from ..services.integrations import registry as reg
from ..services.integrations import sitewatcher as sw
from .integrations_common import router, _audit, _can_mutate, _pin_context_for_integration, _redirect

logger = logging.getLogger(__name__)


def _form_context(request: Request, user: User, *, mode: str, integration, form: dict, error: str = ""):
    return {
        "title": "Edit SiteWatcher" if mode == "edit" else "Add SiteWatcher",
        "user": user,
        "mode": mode,
        "integration": integration,
        "form": form,
        "error": error or request.query_params.get("error") or "",
        "detail": request.query_params.get("detail") or "",
    }


@router.get("/integrations/new/sitewatcher", response_class=HTMLResponse)
async def sitewatcher_new_form(
    request: Request,
    user: User = Depends(get_operator_user),
):
    return templates_mod.templates.TemplateResponse(
        request=request,
        name="integrations_sitewatcher_form.html",
        context=_form_context(
            request,
            user,
            mode="create",
            integration=None,
            form={
                "name": "SiteWatcher",
                "base_url": "https://",
                "poll_interval_sec": sw.DEFAULT_POLL_SEC,
                "tls_verify": True,
                "enabled": True,
            },
        ),
    )


@router.post("/integrations/new/sitewatcher")
async def sitewatcher_create(
    request: Request,
    session: Session = Depends(get_session),
    user: User = Depends(get_operator_user),
    name: str = Form(""),
    base_url: str = Form(...),
    poll_interval_sec: int = Form(sw.DEFAULT_POLL_SEC),
    tls_verify: Optional[str] = Form(None),
    enabled: Optional[str] = Form("on"),
    test_only: Optional[str] = Form(None),
    skip_test: Optional[str] = Form(None),
):
    tls = tls_verify in ("1", "on", "true")
    en = enabled in ("1", "on", "true")
    try:
        page = sw.normalize_page_url(base_url)
    except sw.SiteWatcherError as exc:
        return _redirect(
            "/integrations/new/sitewatcher",
            error="invalid",
            detail=str(exc)[:200],
        )
    status = sw.fetch(page, tls_verify=tls)
    if test_only:
        if status.ok:
            return _redirect(
                "/integrations/new/sitewatcher",
                msg="test_ok",
                detail=sw.detail_text(status.summary),
            )
        return _redirect(
            "/integrations/new/sitewatcher",
            error="test_failed",
            detail=(status.error or "failed")[:200],
        )
    if not status.ok and not skip_test:
        return _redirect(
            "/integrations/new/sitewatcher",
            error="test_failed",
            detail=(status.error or "failed")[:200],
        )
    try:
        row = sw.create_sitewatcher(
            session,
            name=name,
            page_url=page,
            poll_interval_sec=poll_interval_sec,
            tls_verify_flag=tls,
            enabled=en,
        )
    except sw.SiteWatcherError as exc:
        return _redirect(
            "/integrations/new/sitewatcher",
            error="invalid",
            detail=str(exc)[:200],
        )
    if status.ok:
        sw.remember(session, row, status)
    _audit(session, user, "integration_created", details=f"sitewatcher id={row.id}")
    return _redirect(f"/integrations/{row.id}", msg="created")


def render_sitewatcher_form(request: Request, user: User, integration: Integration):
    return templates_mod.templates.TemplateResponse(
        request=request,
        name="integrations_sitewatcher_form.html",
        context=_form_context(
            request,
            user,
            mode="edit",
            integration=integration,
            form={
                "name": integration.name,
                "base_url": integration.base_url,
                "poll_interval_sec": reg.poll_interval_sec(integration),
                "tls_verify": reg.tls_verify(integration),
                "enabled": integration.enabled,
            },
        ),
    )


async def render_sitewatcher_detail(
    request: Request,
    session: Session,
    user: User,
    integration: Integration,
):
    if integration.type != reg.TYPE_SITEWATCHER:
        raise HTTPException(404)
    status = reg.parse_last_status(integration)
    pin = _pin_context_for_integration(session, user, integration)
    return templates_mod.templates.TemplateResponse(
        request=request,
        name="integrations_sitewatcher_detail.html",
        context={
            "title": integration.name,
            "user": user,
            "integration": integration,
            "can_mutate": _can_mutate(user),
            "ok": status.get("ok") is True and not integration.last_error,
            "status": status,
            "sites": status.get("sites") or [],
            "poll_interval_sec": reg.poll_interval_sec(integration),
            "msg": request.query_params.get("msg") or "",
            "error": request.query_params.get("error") or "",
            "detail": request.query_params.get("detail") or "",
            **pin,
        },
    )
