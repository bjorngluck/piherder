"""Optional scheduler service. One Redis lock. Web runs the schedule when it is off."""
from __future__ import annotations

from app.services.scheduler_boot import ensure_paused, ensure_started
from app.services.scheduler_leader import (
    LOCK_KEY,
    ROLE_SCHEDULER,
    ROLE_WEB,
    Leader,
    decide,
    lock_value,
    read_snapshot,
    scheduler_external_enabled,
)


class _Redis:
    def __init__(self):
        self.store = {}

    def get(self, key):
        return self.store.get(key)

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.store:
            return False
        self.store[key] = value
        return True

    def expire(self, key, ttl):
        return key in self.store

    def delete(self, key):
        self.store.pop(key, None)


def test_web_yields_to_the_scheduler_role_and_can_take_a_free_lock():
    assert decide(None, lock_value(ROLE_WEB, "a"), ROLE_WEB) == lock_value(ROLE_WEB, "a")
    held = lock_value(ROLE_SCHEDULER, "svc")
    assert decide(held, lock_value(ROLE_WEB, "a"), ROLE_WEB) is None
    assert decide(lock_value(ROLE_WEB, "a"), held, ROLE_SCHEDULER) == held
    assert decide(held, lock_value(ROLE_SCHEDULER, "other"), ROLE_SCHEDULER) is None


def test_claim_renews_and_the_scheduler_role_takes_web():
    client = _Redis()

    def factory():
        return client

    web = Leader(role=ROLE_WEB, client_factory=factory)
    service = Leader(role=ROLE_SCHEDULER, client_factory=factory)
    assert web.claim() is True
    assert client.get(LOCK_KEY) == web.value
    assert web.claim() is True
    assert service.claim() is True
    assert client.get(LOCK_KEY) == service.value
    assert web.claim() is False
    service.release()
    assert client.get(LOCK_KEY) is None
    assert web.claim() is True


def test_a_lost_lock_does_not_run_jobs():
    def factory():
        raise RuntimeError("redis down")

    assert Leader(role=ROLE_WEB, client_factory=factory).claim() is False
    assert Leader(role=ROLE_SCHEDULER, client_factory=factory).claim() is False


def test_published_snapshot_is_what_about_reads(monkeypatch):
    monkeypatch.setenv("PIHERDER_SCHEDULER_EXTERNAL", "true")
    assert scheduler_external_enabled() is True
    client = _Redis()
    payload = {"available": True, "running": True, "jobs": [{"id": "backup_1"}], "groups": []}
    from app.services.scheduler_leader import publish_snapshot

    publish_snapshot(payload, client_factory=lambda: client)
    loaded = read_snapshot(client_factory=lambda: client)
    assert loaded["external"] is True
    assert loaded["jobs"][0]["id"] == "backup_1"


def test_pause_and_start_follow_leadership(monkeypatch):
    started = []

    class _Sched:
        def __init__(self):
            self.running = False
            self.state = None

        def start(self):
            self.running = True
            started.append("start")

        def pause(self):
            self.state = 2

    monkeypatch.setattr(
        "app.services.scheduler_boot.sync_jobs",
        lambda *_args, **_kwargs: started.append("sync"),
    )
    monkeypatch.setattr(
        "app.services.scheduler_visibility.attach_fire_listener",
        lambda *_args, **_kwargs: None,
    )
    sched = _Sched()
    ensure_started(sched, True)
    assert started == ["start", "sync"]
    sched.state = 1
    ensure_paused(sched)
    assert sched.state == 2
