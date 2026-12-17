"""Operational endpoints: health, the nightly batch, and the live socket."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import __version__
from app.api.deps import get_current_organization, get_current_user, require_admin
from app.core.config import settings
from app.core.security import decode_token
from app.db.session import get_db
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
