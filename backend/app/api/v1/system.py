"""Operational endpoints: health, the nightly batch, and the live socket."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import (
    APIRouter, Depends, Header, HTTPException, Query, Request, WebSocket,
    WebSocketDisconnect, status,
)
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import __version__
from app.api.deps import get_current_organization, get_current_user, require_admin
from app.core.config import settings
from app.core.security import decode_token
from app.db.base import Base
from app.db.session import engine as database, get_db
from app.ml.forecasting import available_backends
from app.models.organization import Organization, User
from app.services import engine, scheduler
from app.services.realtime import manager

router = APIRouter(tags=["system"])


@router.get("/health", summary="Liveness and readiness")
def health(db: Session = Depends(get_db)):
    database_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        database_ok = False
    return {
        "status": "ok" if database_ok else "degraded",
        "version": __version__,
        "environment": settings.environment,
        "database": "connected" if database_ok else "unavailable",
        "forecast_backends": available_backends(),
        "live_connections": manager.count,
        "scheduler": scheduler.status(),
        "time": datetime.now().isoformat(),
    }


@router.post("/jobs/nightly", summary="Run the nightly batch now")
def run_nightly(db: Session = Depends(get_db),
                user: User = Depends(get_current_user),
                organization: Organization = Depends(get_current_organization),
                all_organizations: bool = Query(
                    default=False,
                    description="Administrators only: run for every business",
                )):
    """Forecast, score, alert and advise.

    The built in scheduler (app/services/scheduler.py) calls this every
    night. It is exposed so a demo can trigger the same code path on stage
    instead of waiting for 02:00.
    """
    if all_organizations:
        require_admin(user)
        return engine.nightly_run(db)
    return engine.nightly_run(db, organization_ids=[organization.id])


# --------------------------------------------------------------- serverless
#
# On a long running server the scheduler in app/services/scheduler.py does
# this work by itself and neither endpoint below is needed. A serverless
# host has no process between requests to run a loop in and no shell to
# prepare a database from, so the same two code paths are reachable over
# HTTP, each behind its own secret.


def _bearer(request: Request, header: Optional[str]) -> Optional[str]:
    """The token from an Authorization header, which is how Vercel Cron sends
    its secret, falling back to the explicit header for a manual curl."""
    raw = request.headers.get("authorization", "")
    if raw.lower().startswith("bearer "):
        return raw[7:].strip()
    return header


@router.post("/jobs/cron", summary="Run the scheduled work (for a cron host)")
def run_cron(request: Request,
             db: Session = Depends(get_db),
             x_cron_key: Optional[str] = Header(default=None)):
    """The expiry sweep and the nightly batch, for every business.

    Vercel Cron calls this with `Authorization: Bearer $CRON_SECRET`. The
    secret has to be set: without one this endpoint stays shut rather than
    becoming an unauthenticated way to start the heaviest job in the system.
    """
    expected = settings.cron_secret
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CRON_SECRET is not set, so scheduled runs are disabled.",
        )
    if _bearer(request, x_cron_key) != expected:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Bad cron secret.")

    alerts = scheduler.run_expiry_sweep()
    report = engine.nightly_run(db)
    return {"expiry_alerts": alerts, "nightly": report}


@router.post("/jobs/bootstrap", summary="Create the schema and demo data once")
def run_bootstrap(request: Request,
                  db: Session = Depends(get_db),
                  x_setup_key: Optional[str] = Header(default=None)):
    """Prepare an empty database, once, on a host with no shell.

    Guarded by SECRET_KEY, which is generated per deployment and known only
    to whoever deployed it. It will not touch a database that already holds
    organisations, so calling it twice cannot wipe real data: the only way
    to rebuild is `python -m scripts.seed --reset` from a machine that can
    reach the database.
    """
    if not settings.secret_key or len(settings.secret_key) < 32:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Set a SECRET_KEY of at least 32 characters first.",
        )
    if _bearer(request, x_setup_key) != settings.secret_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Bad setup key.")

    Base.metadata.create_all(bind=database)

    existing = db.execute(select(Organization).limit(1)).scalar_one_or_none()
    if existing is not None:
        return {"created": False,
                "detail": "The database already holds data, so it was left alone."}

    from scripts.seed import build

    organizations = build(db)
    db.flush()
    report = engine.nightly_run(db)
    return {
        "created": True,
        "organizations": len(organizations),
        "nightly": report,
        "sign_in": {
            "business": "akash@sharmabakery.in",
            "ngo": "coordinator@hopefoundation.org",
            "admin": "admin@annam.in",
        },
    }


@router.websocket("/ws/feed")
async def live_feed(websocket: WebSocket, token: Optional[str] = Query(default=None)):
    """Live donation feed.

    The token is optional. With one, the socket is scoped to that
    organisation and also receives its private events; without one it sees
    only the public feed of new listings.
    """
    organization_id = None
    if token:
        try:
            organization_id = decode_token(token, expected_type="access").get("org")
        except Exception:
            organization_id = None

    await manager.connect(websocket, organization_id)
    try:
        await websocket.send_json({
            "type": "connected",
            "organization_id": organization_id,
            "listeners": manager.count,
        })
        while True:
            # The client sends pings; anything else is ignored. The socket is
            # a one way feed, so there is no command surface to attack.
            message = await websocket.receive_text()
            if message == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await manager.disconnect(websocket)
