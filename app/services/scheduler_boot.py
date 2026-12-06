"""Start or pause the in-process schedule. Shared by web and the scheduler service."""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def _firing(scheduler) -> bool:
    state = getattr(scheduler, "state", None)
    if state is None:
        return bool(getattr(scheduler, "running", False))
    try:
        from apscheduler.schedulers.base import STATE_RUNNING

        return state == STATE_RUNNING
    except Exception:
        return bool(getattr(scheduler, "running", False))


def sync_jobs(scheduler, has_scheduler: bool) -> None:
    from .scheduler import (
        sync_all_server_cron_jobs,
        sync_cert_renew_schedule,
        sync_docker_inventory_schedule,
        sync_herder_backup_pending_watch,
        sync_herder_backup_schedule,
        sync_host_facts_schedule,
        sync_integrations_poll_schedule,
        sync_missed_schedule_watch,
        sync_nmap_schedules,
        sync_stack_health_schedule,
        sync_stale_data_cleanup_schedule,
        sync_template_drift_schedule,
    )

    sync_all_server_cron_jobs(scheduler, has_scheduler)
    sync_herder_backup_schedule(scheduler, has_scheduler)
    sync_herder_backup_pending_watch(scheduler, has_scheduler)
    sync_missed_schedule_watch(scheduler, has_scheduler)
    sync_stale_data_cleanup_schedule(scheduler, has_scheduler)
    sync_docker_inventory_schedule(scheduler, has_scheduler)
    sync_host_facts_schedule(scheduler, has_scheduler)
    sync_stack_health_schedule(scheduler, has_scheduler)
    sync_integrations_poll_schedule(scheduler, has_scheduler)
    sync_cert_renew_schedule(scheduler, has_scheduler)
    sync_template_drift_schedule(scheduler, has_scheduler)
    sync_nmap_schedules(scheduler, has_scheduler)


def ensure_started(scheduler, has_scheduler: bool) -> None:
    if not has_scheduler or scheduler is None:
        return
    if not _firing(scheduler):
        state = getattr(scheduler, "state", None)
        try:
            from apscheduler.schedulers.base import STATE_PAUSED
        except Exception:
            STATE_PAUSED = None
        if STATE_PAUSED is not None and state == STATE_PAUSED and hasattr(scheduler, "resume"):
            scheduler.resume()
        elif hasattr(scheduler, "start") and not getattr(scheduler, "running", False):
            scheduler.start()
        try:
            from .scheduler_visibility import attach_fire_listener

            attach_fire_listener(scheduler)
        except Exception as exc:
            logger.warning("Scheduler fire listener skipped: %s", exc)
    try:
        sync_jobs(scheduler, has_scheduler)
    except Exception as exc:
        logger.warning("Scheduler sync skipped: %s", exc)


def ensure_paused(scheduler) -> None:
    """Stop firing without destroying the scheduler. A later resume can lead again."""
    if scheduler is None or not _firing(scheduler):
        return
    pause = getattr(scheduler, "pause", None)
    if pause is None:
        return
    pause()


def publish_if_leading(scheduler, has_scheduler: bool) -> None:
    if not _firing(scheduler):
        return
    try:
        from .scheduler_leader import publish_snapshot
        from .scheduler_visibility import scheduler_snapshot

        publish_snapshot(scheduler_snapshot(scheduler, has_scheduler))
    except Exception:
        logger.debug("Scheduler snapshot was not published")
