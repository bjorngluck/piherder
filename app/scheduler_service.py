"""Optional scheduler process. Web keeps hosted /mcp.

Run with ``python -m app.scheduler_service``. Web must set
``PIHERDER_SCHEDULER_EXTERNAL=true`` or both processes can fire jobs.
"""
from __future__ import annotations

import asyncio
import logging
import time

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
logger = logging.getLogger("piherder.scheduler")

TICK_SEC = 5
RESYNC_SEC = 30


async def lead(scheduler, has_scheduler: bool) -> None:
    from .services.scheduler_boot import ensure_paused, ensure_started, publish_if_leading
    from .services.scheduler_leader import ROLE_SCHEDULER, Leader

    leader = Leader(role=ROLE_SCHEDULER)
    last_sync = 0.0
    try:
        while True:
            leading = leader.claim()
            if leading:
                due = (not _firing(scheduler)) or (time.monotonic() - last_sync >= RESYNC_SEC)
                if due:
                    ensure_started(scheduler, has_scheduler)
                    publish_if_leading(scheduler, has_scheduler)
                    last_sync = time.monotonic()
            else:
                ensure_paused(scheduler)
            await asyncio.sleep(TICK_SEC)
    finally:
        leader.release()
        if getattr(scheduler, "running", False) and hasattr(scheduler, "shutdown"):
            scheduler.shutdown(wait=False)


def _firing(scheduler) -> bool:
    from .services.scheduler_boot import _firing as firing

    return firing(scheduler)


def main() -> None:
    from .db_migrate import run_alembic_upgrade
    from .main import HAS_SCHEDULER, scheduler

    if not HAS_SCHEDULER or scheduler is None:
        raise SystemExit("APScheduler is not installed")
    try:
        run_alembic_upgrade()
    except Exception:
        logger.exception("Alembic upgrade failed; the scheduler will not start")
        raise
    logger.info("Scheduler service starting")
    asyncio.run(lead(scheduler, HAS_SCHEDULER))


if __name__ == "__main__":
    main()
