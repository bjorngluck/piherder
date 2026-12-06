"""Marks the v1 contracts PiHerder 2.0 will change.

v1 keeps working. There is no removal date. ``/api/v2`` is not this release.

Two notices:

* ``sync-job``: the call stays synchronous and returns the result. 2.0 runs it
  as a job and returns a job id. That is unused-volume prune and build-cache
  prune. Docker prune, updates, and Move already return a job id.
* ``confirm``: the field stays required. 2.0 replaces it with a proposal a
  person approves.

Responses on those routes send ``Deprecation`` (the day this mark started)
and ``X-PiHerder-Deprecation`` (the notice codes and the sentences).
"""
from __future__ import annotations

import re

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

DEPRECATION_HTTP_DATE = "Sun, 06 Dec 2026 00:00:00 GMT"
SYNC_CODE = "sync-job"
CONFIRM_CODE = "confirm"
SYNC_SENTENCE = (
    "PiHerder 2.0 runs this as a job and returns a job id. This v1 call stays synchronous."
)
CONFIRM_SENTENCE = (
    "PiHerder 2.0 replaces confirm with a proposal a person approves. This v1 field still works."
)
_SENTENCES = {
    SYNC_CODE: SYNC_SENTENCE,
    CONFIRM_CODE: CONFIRM_SENTENCE,
}

# Hosted tools that carry the same notices. propose_volume_prune is the new path.
TOOL_NOTICES: dict[str, tuple[str, ...]] = {
    "prune_build_cache": (SYNC_CODE,),
    "prune_volumes": (SYNC_CODE, CONFIRM_CODE),
    "start_move": (CONFIRM_CODE,),
    "start_discovery": (CONFIRM_CODE,),
    "purge_discovery_device": (CONFIRM_CODE,),
    "purge_stale_discovery_devices": (CONFIRM_CODE,),
    "scan_discovery_device": (CONFIRM_CODE,),
}

_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("POST", "/api/v1/servers/{server_id}/docker/build-cache", (SYNC_CODE,)),
    ("POST", "/api/v1/servers/{server_id}/docker/volumes", (SYNC_CODE, CONFIRM_CODE)),
    ("POST", "/api/v1/servers/{server_id}/moves", (CONFIRM_CODE,)),
    ("POST", "/api/v1/discovery/{integration_id}/scans", (CONFIRM_CODE,)),
    ("DELETE", "/api/v1/discovery/{integration_id}/devices/{device_id}", (CONFIRM_CODE,)),
    ("POST", "/api/v1/discovery/{integration_id}/devices/purge-stale", (CONFIRM_CODE,)),
    (
        "POST",
        "/api/v1/discovery/{integration_id}/devices/{device_id}/scans",
        (CONFIRM_CODE,),
    ),
)


def _compile(template: str) -> re.Pattern[str]:
    pieces: list[str] = []
    for segment in template.strip("/").split("/"):
        if len(segment) >= 2 and segment.startswith("{") and segment.endswith("}"):
            pieces.append("[^/]+")
        else:
            pieces.append(re.escape(segment))
    return re.compile("^/" + "/".join(pieces) + "$")


_COMPILED: tuple[tuple[str, re.Pattern[str], tuple[str, ...]], ...] = tuple(
    (method, _compile(template), notices) for method, template, notices in _RULES
)


def notices_for(method: str, path: str) -> tuple[str, ...]:
    """Notice codes for a v1 route. Empty when 2.0 does not change that call."""
    verb = (method or "").upper()
    target = path or ""
    if "?" in target:
        target = target.split("?", 1)[0]
    for rule_method, pattern, notices in _COMPILED:
        if verb == rule_method and pattern.match(target):
            return notices
    return ()


def tool_notices(name: str) -> tuple[str, ...]:
    return TOOL_NOTICES.get(name or "", ())


def header_values(notices: tuple[str, ...] | list[str]) -> dict[str, str]:
    ordered = [code for code in (SYNC_CODE, CONFIRM_CODE) if code in notices]
    if not ordered:
        return {}
    sentences = " ".join(_SENTENCES[code] for code in ordered)
    return {
        "Deprecation": DEPRECATION_HTTP_DATE,
        "X-PiHerder-Deprecation": ", ".join(ordered) + ". " + sentences,
    }


def stamp_catalog(meta: dict) -> dict:
    """Add notice codes to catalog rows, and the sentences once at the top."""
    for row in meta.get("endpoints") or []:
        codes = notices_for(str(row.get("method") or ""), str(row.get("path") or ""))
        if codes:
            row["deprecation"] = list(codes)
    meta["deprecations"] = {
        "marked": DEPRECATION_HTTP_DATE,
        SYNC_CODE: SYNC_SENTENCE,
        CONFIRM_CODE: CONFIRM_SENTENCE,
    }
    return meta


class DeprecationHeaderMiddleware(BaseHTTPMiddleware):
    """Attach the deprecation headers on the marked v1 routes, including errors."""

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        route = request.scope.get("route")
        template = getattr(route, "path", None) or ""
        notices = notices_for(request.method, template) or notices_for(
            request.method, request.url.path
        )
        for key, value in header_values(notices).items():
            response.headers[key] = value
        return response
