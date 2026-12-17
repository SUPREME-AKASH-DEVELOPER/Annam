from fastapi import APIRouter

from app.api.v1 import (
    admin, alerts, analytics, auth, inventory, pickups, pos, recovery, surplus,
    system,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(inventory.router)
api_router.include_router(pos.router)
api_router.include_router(surplus.router)
api_router.include_router(pickups.router)
api_router.include_router(recovery.router)
api_router.include_router(analytics.router)
api_router.include_router(alerts.router)
api_router.include_router(admin.router)
api_router.include_router(system.router)
