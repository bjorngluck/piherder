"""One active schedule holder.

Web runs the schedule when the scheduler service is off. Set
``PIHERDER_SCHEDULER_EXTERNAL=true`` on web and run ``python -m app.scheduler_service``
to move the schedule into that process. A Redis lock allows one holder.
The scheduler role can take the lock from web. Web does not take it from the
scheduler role. Hosted ``/mcp`` stays in web.
"""
from __future__ import annotations

import json
import logging
import os
import uuid
from typing import Any

logger = logging.getLogger(__name__)

LOCK_KEY = "piherder:scheduler:leader"
SNAPSHOT_KEY = "piherder:scheduler:snapshot"
LOCK_TTL_SEC = 20
ROLE_WEB = "web"
ROLE_SCHEDULER = "scheduler"


def _truthy(raw: str | None) -> bool:
    return (raw or "").strip().lower() in ("1", "true", "yes", "on")


def scheduler_external_enabled() -> bool:
    """Web stands down while a scheduler process holds the lock."""
    return _truthy(os.getenv("PIHERDER_SCHEDULER_EXTERNAL"))


def scheduler_role() -> str:
    role = (os.getenv("PIHERDER_SCHEDULER_ROLE") or ROLE_WEB).strip().lower()
    if role == ROLE_SCHEDULER:
        return ROLE_SCHEDULER
    return ROLE_WEB


def lock_value(role: str, token: str) -> str:
    return f"{role}:{token}"


def decide(current: str | None, ours: str, role: str) -> str | None:
    """Value to write, or None when this process must not run jobs."""
    if not current or current == ours:
        return ours
    if role == ROLE_SCHEDULER and current.startswith(f"{ROLE_WEB}:"):
        return ours
    return None


def redis_client():
    import redis

    url = (
        os.getenv("CELERY_BROKER_URL")
        or os.getenv("REDIS_URL")
        or "redis://localhost:6379/0"
    )
    return redis.from_url(url, decode_responses=True, socket_connect_timeout=0.4, socket_timeout=0.4)


class Leader:
    """Short-lived Redis lease. Redis down: the scheduler role waits, web yields."""

    def __init__(self, role: str | None = None, client_factory=None) -> None:
        self.role = role or scheduler_role()
        self.value = lock_value(self.role, uuid.uuid4().hex)
        self._client_factory = client_factory or redis_client

    def claim(self) -> bool:
        try:
            client = self._client_factory()
        except Exception:
            logger.warning("Scheduler leader lock is unavailable")
            return False
        try:
            return self._claim(client)
        except Exception:
            logger.warning("Scheduler leader lock failed")
            return False

    def _claim(self, client: Any) -> bool:
        current = client.get(LOCK_KEY)
        if current is not None:
            current = str(current)
        nxt = decide(current, self.value, self.role)
        if nxt is None:
            return False
        if current == self.value:
            client.expire(LOCK_KEY, LOCK_TTL_SEC)
            return True
        if current is None:
            if client.set(LOCK_KEY, self.value, nx=True, ex=LOCK_TTL_SEC):
                return True
            return str(client.get(LOCK_KEY) or "") == self.value
        client.set(LOCK_KEY, self.value, ex=LOCK_TTL_SEC)
        return str(client.get(LOCK_KEY) or "") == self.value

    def release(self) -> None:
        try:
            client = self._client_factory()
            if str(client.get(LOCK_KEY) or "") == self.value:
                client.delete(LOCK_KEY)
        except Exception:
            return


def publish_snapshot(payload: dict, client_factory=None) -> None:
    try:
        client = (client_factory or redis_client)()
        client.set(SNAPSHOT_KEY, json.dumps(payload), ex=LOCK_TTL_SEC * 3)
    except Exception:
        logger.debug("Scheduler snapshot was not published")


def read_snapshot(client_factory=None) -> dict | None:
    try:
        client = (client_factory or redis_client)()
        raw = client.get(SNAPSHOT_KEY)
    except Exception:
        return None
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(parsed, dict):
        return None
    parsed["external"] = True
    parsed["running"] = True
    parsed["available"] = True
    return parsed


def leader_is_scheduler(client_factory=None) -> bool:
    try:
        client = (client_factory or redis_client)()
        current = str(client.get(LOCK_KEY) or "")
    except Exception:
        return False
    return current.startswith(f"{ROLE_SCHEDULER}:")
