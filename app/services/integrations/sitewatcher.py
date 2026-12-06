"""Read-only SiteWatcher public status summary.

The operator saves a public status page URL. PiHerder GETs ``{page}/data?days=1``
and keeps each site's last state plus the overall availability. It does not
sign in and it does not write to that service.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
from sqlmodel import Session

from ...models import Integration
from . import registry as reg

logger = logging.getLogger(__name__)

DEFAULT_POLL_SEC = 120
DEFAULT_TIMEOUT = 12.0
MAX_BODY_BYTES = 1_500_000
MAX_SITES = 200
MAX_URL_LEN = 500

_STATES = ("available", "unavailable", "paused", "no_recent_data", "unknown")
_STATE_RANK = {name: i for i, name in enumerate(
    ("unavailable", "no_recent_data", "unknown", "paused", "available")
)}


class SiteWatcherError(ValueError):
    """Operator-facing URL or payload problem."""


@dataclass
class SiteWatcherStatus:
    ok: bool
    error: Optional[str] = None
    page_url: str = ""
    summary: Optional[dict[str, Any]] = None


def normalize_page_url(url: str) -> str:
    """Public page URL, without userinfo, query, or a trailing ``/data``."""
    raw = (url or "").strip()
    if not raw or len(raw) > MAX_URL_LEN:
        raise SiteWatcherError("Status page URL is required")
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise SiteWatcherError("Status page URL must be http(s)://host[:port]/path")
    if parsed.username or parsed.password:
        raise SiteWatcherError("Status page URL must not include a username or password")
    path = parsed.path or ""
    trimmed = path.rstrip("/")
    if trimmed.endswith("/data"):
        path = trimmed[: -len("/data")]
    path = (path or "").rstrip("/")
    host = parsed.hostname
    if ":" in host:
        host = f"[{host}]"
    netloc = f"{host}:{parsed.port}" if parsed.port else host
    return f"{parsed.scheme}://{netloc}{path}"


def data_url(page_url: str) -> str:
    return normalize_page_url(page_url) + "/data?days=1"


def _percent(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if number != number:
        return None
    return round(number, 1)


def _state(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in _STATES:
        return text
    return "unknown"


def summarize(payload: Any) -> dict[str, Any]:
    """Keep last state and availability. Drop checks, charts, and buckets."""
    if not isinstance(payload, dict):
        raise SiteWatcherError("Status page did not return a JSON object")
    domains = payload.get("domains")
    if not isinstance(domains, list):
        raise SiteWatcherError("Status page JSON has no sites list")
    totals = payload.get("totals") if isinstance(payload.get("totals"), dict) else {}
    sites: list[dict[str, Any]] = []
    counts = {name: 0 for name in _STATES}
    for row in domains:
        if not isinstance(row, dict):
            continue
        name = str(row.get("domain") or row.get("name") or "").strip().replace("\n", " ")
        if not name:
            continue
        state = _state(row.get("current_state"))
        counts[state] = counts.get(state, 0) + 1
        site_totals = row.get("totals") if isinstance(row.get("totals"), dict) else {}
        sites.append(
            {
                "name": name[:253],
                "state": state,
                "availability_percent": _percent(site_totals.get("success_percent")),
            }
        )
    sites.sort(key=lambda item: (_STATE_RANK.get(item["state"], 9), item["name"]))
    named = len(sites)
    truncated = named > MAX_SITES
    if truncated:
        sites = sites[:MAX_SITES]
    known = counts["available"] + counts["unavailable"]
    return {
        "ok": True,
        "days": 1,
        "availability_percent": _percent(totals.get("success_percent")),
        "site_count": named,
        "available": counts["available"],
        "unavailable": counts["unavailable"],
        "paused": counts["paused"],
        "no_recent_data": counts["no_recent_data"],
        "unknown": counts["unknown"],
        "known": known,
        "sites": sites,
        "sites_truncated": truncated,
        "monitor_count": named,
    }


def fetch(
    page_url: str,
    *,
    tls_verify: bool = True,
    timeout: float = DEFAULT_TIMEOUT,
    client: Optional[httpx.Client] = None,
) -> SiteWatcherStatus:
    """GET the public JSON. Never sends a body or a credential."""
    try:
        page = normalize_page_url(page_url)
        url = page + "/data?days=1"
    except SiteWatcherError as exc:
        return SiteWatcherStatus(ok=False, error=str(exc))
    own = client is None
    http = client or httpx.Client(
        timeout=timeout,
        verify=tls_verify,
        follow_redirects=True,
        headers={"Accept": "application/json"},
    )
    try:
        response = http.get(url)
        if response.status_code != 200:
            return SiteWatcherStatus(
                ok=False,
                error=f"HTTP {response.status_code}",
                page_url=page,
            )
        body = response.content or b""
        if len(body) > MAX_BODY_BYTES:
            return SiteWatcherStatus(
                ok=False,
                error="status page response is too large",
                page_url=page,
            )
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return SiteWatcherStatus(
                ok=False,
                error="status page did not return JSON",
                page_url=page,
            )
        summary = summarize(payload)
        return SiteWatcherStatus(ok=True, page_url=page, summary=summary)
    except SiteWatcherError as exc:
        return SiteWatcherStatus(ok=False, error=str(exc), page_url=page)
    except httpx.TimeoutException:
        return SiteWatcherStatus(ok=False, error="timeout", page_url=page)
    except Exception as exc:
        logger.debug("sitewatcher fetch failed: %s", type(exc).__name__)
        return SiteWatcherStatus(ok=False, error=str(exc)[:200], page_url=page)
    finally:
        if own:
            http.close()


def detail_text(summary: Optional[dict[str, Any]]) -> str:
    data = summary or {}
    count = int(data.get("site_count") or 0)
    percent = data.get("availability_percent")
    if percent is None:
        return f"{count} sites"
    return f"{count} sites, {percent}% up"


def create_sitewatcher(
    session: Session,
    *,
    name: str,
    page_url: str,
    poll_interval_sec: int = DEFAULT_POLL_SEC,
    tls_verify_flag: bool = True,
    enabled: bool = True,
) -> Integration:
    page = normalize_page_url(page_url)
    interval = max(
        reg.MIN_POLL_INTERVAL_SEC,
        min(reg.MAX_POLL_INTERVAL_SEC, int(poll_interval_sec)),
    )
    now = datetime.utcnow()
    row = Integration(
        type=reg.TYPE_SITEWATCHER,
        name=(name or "SiteWatcher").strip() or "SiteWatcher",
        base_url=page,
        enabled=enabled,
        config_json=reg.dump_config(
            {"poll_interval_sec": interval, "tls_verify": bool(tls_verify_flag)}
        ),
        credentials_encrypted=None,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def update_sitewatcher(
    session: Session,
    integration: Integration,
    *,
    name: Optional[str] = None,
    page_url: Optional[str] = None,
    poll_interval_sec: Optional[int] = None,
    tls_verify_flag: Optional[bool] = None,
    enabled: Optional[bool] = None,
) -> Integration:
    if integration.type != reg.TYPE_SITEWATCHER:
        raise SiteWatcherError("Not a SiteWatcher integration")
    if name is not None:
        integration.name = name.strip() or integration.name
    if page_url is not None and page_url.strip():
        integration.base_url = normalize_page_url(page_url)
    cfg = reg.parse_config(integration.config_json)
    if poll_interval_sec is not None:
        cfg["poll_interval_sec"] = max(
            reg.MIN_POLL_INTERVAL_SEC,
            min(reg.MAX_POLL_INTERVAL_SEC, int(poll_interval_sec)),
        )
    if tls_verify_flag is not None:
        cfg["tls_verify"] = bool(tls_verify_flag)
    integration.config_json = reg.dump_config(cfg)
    if enabled is not None:
        integration.enabled = bool(enabled)
    integration.credentials_encrypted = None
    integration.updated_at = datetime.utcnow()
    session.add(integration)
    session.commit()
    session.refresh(integration)
    return integration


def remember(session: Session, integration: Integration, status: SiteWatcherStatus) -> None:
    """Cache the summary. A failed read keeps the previous summary."""
    now = datetime.utcnow()
    if status.ok and status.summary is not None:
        integration.last_status_json = json.dumps(status.summary)
        integration.last_error = None
    else:
        integration.last_error = (status.error or "status page unread")[:500]
    integration.last_polled_at = now
    integration.updated_at = now
    session.add(integration)
    session.commit()
