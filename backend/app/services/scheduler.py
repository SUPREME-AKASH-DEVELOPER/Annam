"""The in-process scheduler that makes expiry alerts automatic.

Two jobs run inside the API process, so a single `uvicorn` command is the
whole deployment and no cron entry can be forgotten:

* **Expiry sweep**, every `expiry_sweep_minutes`. Checks every business for
  batches crossing a days to expiry threshold and raises alerts. Alerts are
  deduplicated per batch and threshold, so running often never spams.
* **Nightly run**, once a day at `nightly_run_hour` (local time). Forecast,
  risk score, alerts, reorder plan and stale listing clean up for every
  business: the same code path as `POST /jobs/nightly`.

Both jobs run in a worker thread with their own database session, so a slow
batch never blocks a request. A failure is logged and recorded in the
status, and the loop keeps going.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta
from typing import Any, Dict, Optional

from sqlalchemy import select

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.enums import OrgKind
from app.models.organization import Organization

logger = logging.getLogger("annam.scheduler")

_status: Dict[str, Any] = {
    "enabled": False,
    "expiry_sweep_minutes": None,
    "nightly_run_hour": None,
    "last_expiry_sweep": None,
    "last_expiry_sweep_alerts": None,
    "last_nightly_run": None,
    "next_nightly_run": None,
    "last_error": None,
}
_tasks: list = []


def status() -> Dict[str, Any]:
    """A copy of the scheduler state, shown on the health endpoint."""
    return dict(_status)


def next_nightly_at(now: datetime, hour: int) -> datetime:
    """The next local time the nightly run is due, strictly after `now`."""
    candidate = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate


def run_expiry_sweep(today: Optional[date] = None) -> int:
    """Raise expiry alerts for every active business. Returns alerts raised."""
    from app.services.engine import raise_expiry_alerts

    db = SessionLocal()
    raised = 0
    try:
        organization_ids = db.execute(
            select(Organization.id).where(Organization.kind == OrgKind.BUSINESS.value,
                                          Organization.is_active.is_(True))
        ).scalars().all()
        for organization_id in organization_ids:
            try:
                raised += len(raise_expiry_alerts(db, organization_id, today=today))
                db.commit()
            except Exception:  # one bad tenant must not stop the rest
                db.rollback()
                logger.exception("Expiry sweep failed for organisation %s", organization_id)
    finally:
        db.close()
    return raised


def run_nightly() -> dict:
    from app.services.engine import nightly_run

    db = SessionLocal()
    try:
        report = nightly_run(db)
        db.commit()
        return report
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


async def _expiry_loop(interval_minutes: int) -> None:
    while True:
        try:
            raised = await asyncio.to_thread(run_expiry_sweep)
            _status["last_expiry_sweep"] = datetime.now().isoformat(timespec="seconds")
            _status["last_expiry_sweep_alerts"] = raised
            if raised:
                logger.info("Expiry sweep raised %d alert(s)", raised)
        except Exception as exc:
            _status["last_error"] = f"expiry sweep: {exc}"[:300]
            logger.exception("Expiry sweep failed")
        await asyncio.sleep(interval_minutes * 60)


async def _nightly_loop(hour: int) -> None:
    while True:
        due = next_nightly_at(datetime.now(), hour)
        _status["next_nightly_run"] = due.isoformat(timespec="seconds")
        await asyncio.sleep(max(1.0, (due - datetime.now()).total_seconds()))
        try:
            report = await asyncio.to_thread(run_nightly)
            _status["last_nightly_run"] = datetime.now().isoformat(timespec="seconds")
            logger.info("Nightly run finished: %s", report)
        except Exception as exc:
            _status["last_error"] = f"nightly run: {exc}"[:300]
            logger.exception("Nightly run failed")


def start() -> bool:
    """Start both loops on the running event loop. Returns whether it started."""
    if not settings.enable_scheduler or settings.environment == "test" or _tasks:
        return False
    _status.update(enabled=True,
                   expiry_sweep_minutes=settings.expiry_sweep_minutes,
                   nightly_run_hour=settings.nightly_run_hour)
    _tasks.append(asyncio.create_task(_expiry_loop(settings.expiry_sweep_minutes)))
    _tasks.append(asyncio.create_task(_nightly_loop(settings.nightly_run_hour)))
    logger.info("Scheduler started: expiry sweep every %d min, nightly run at %02d:00",
                settings.expiry_sweep_minutes, settings.nightly_run_hour)
    return True


async def stop() -> None:
    for task in _tasks:
        task.cancel()
    for task in _tasks:
        try:
            await task
        except asyncio.CancelledError:
            pass
    _tasks.clear()
    _status["enabled"] = False
