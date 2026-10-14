"""Background worker: opens and closes elections on schedule.

    python -m app.worker

Run exactly one in production. A PostgreSQL advisory lock makes a second copy
wait instead of double-processing. Even if this worker is down or late,
voting (Phase 4) is still refused outside the election window, because the
vote transaction checks the times itself.
"""

import logging
import signal
import time
from types import FrameType

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import get_engine, new_session
from app.core.logging import configure_logging
from app.modules.elections.lifecycle import run_due_transitions
from app.modules.results.service import process_closed
from app.modules.voter_registry.retention import purge_expired
from app.modules.voting.service import snapshot_turnout

logger = logging.getLogger("app.worker")

_WORKER_LOCK_KEY = 0x4D565754524B  # arbitrary, distinct from the audit lock
_stopping = False
RETENTION_INTERVAL_SECONDS = 3600
_last_retention: float | None = None  # None: run on the first tick


def _stop(signum: int, _frame: FrameType | None) -> None:
    global _stopping
    _stopping = True
    logger.info("stopping", extra={"signal": signum})


def tick() -> tuple[int, int]:
    with new_session() as db:
        result = run_due_transitions(db)
    with new_session() as db:
        snapshot_turnout(db)
    with new_session() as db:
        process_closed(db)
    global _last_retention
    if _last_retention is None or time.monotonic() - _last_retention >= RETENTION_INTERVAL_SECONDS:
        with new_session() as db:
            purged = purge_expired(db)
        if any(purged.values()):
            logger.info("retention", extra=purged)
        _last_retention = time.monotonic()
    return result


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    # Session-level advisory lock held on a dedicated connection for the
    # worker's lifetime: only one worker runs the scheduler at a time.
    with get_engine().connect() as lock_conn:
        while not lock_conn.scalar(select(func.pg_try_advisory_lock(_WORKER_LOCK_KEY))):
            logger.info("another worker holds the scheduler lock; waiting")
            lock_conn.rollback()
            for _ in range(30):
                if _stopping:
                    return
                time.sleep(1)
        lock_conn.commit()
        logger.info("scheduler started", extra={"interval_s": settings.scheduler_interval_seconds})

        while not _stopping:
            try:
                opened, closed = tick()
                if opened or closed:
                    logger.info("transitions", extra={"opened": opened, "closed": closed})
            except Exception:
                logger.exception("scheduler tick failed")
            for _ in range(settings.scheduler_interval_seconds):
                if _stopping:
                    break
                time.sleep(1)


if __name__ == "__main__":
    main()
