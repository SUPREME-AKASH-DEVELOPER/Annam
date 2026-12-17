"""The in app bell, and the channel preferences behind it."""
from __future__ import annotations

from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import Pagination, get_current_organization, get_current_user
from app.db.base import utcnow
from app.db.session import get_db
from app.models.enums import AlertKind, Channel
from app.models.organization import Organization, User
from app.models.recovery import Alert
from app.schemas.common import Message

router = APIRouter(prefix="/alerts", tags=["alerts"])


class PreferencesIn(BaseModel):
    email: Optional[bool] = None
    web_push: Optional[bool] = None
    telegram: Optional[bool] = None
    telegram_chat_id: Optional[str] = Field(default=None, max_length=48)
    web_push_subscription: Optional[Dict] = None


@router.get("", summary="Alerts for your organisation")
def list_alerts(db: Session = Depends(get_db),
                organization: Organization = Depends(get_current_organization),
                user: User = Depends(get_current_user),
                unread_only: bool = Query(default=False),
                kind: Optional[AlertKind] = Query(default=None),
                page: Pagination = Depends()):
    query = select(Alert).where(
        Alert.organization_id == organization.id,
        or_(Alert.user_id.is_(None), Alert.user_id == user.id),
    )
    if unread_only:
        query = query.where(Alert.read_at.is_(None))
    if kind is not None:
        query = query.where(Alert.kind == kind.value)

    total = db.execute(
        select(func.count()).select_from(query.subquery())
    ).scalar_one()
    rows = db.execute(
        query.order_by(Alert.created_at.desc()).limit(page.limit).offset(page.offset)
    ).scalars().all()
    unread = db.execute(
        select(func.count(Alert.id)).where(
            Alert.organization_id == organization.id, Alert.read_at.is_(None)
        )
    ).scalar_one()

    return {
        "total": total, "unread": unread,
        "items": [
            {
                "id": a.id, "kind": a.kind, "severity": a.severity, "title": a.title,
                "body": a.body, "entity_type": a.entity_type, "entity_id": a.entity_id,
                "action_url": a.action_url,
                "channels_delivered": a.channels_delivered or [],
                "read": a.read_at is not None,
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ],
    }


@router.post("/{alert_id}/read", response_model=Message)
def mark_read(alert_id: int, db: Session = Depends(get_db),
              organization: Organization = Depends(get_current_organization)):
    alert = db.get(Alert, alert_id)
    if alert is None or alert.organization_id != organization.id:
        raise HTTPException(status_code=404, detail="That alert does not exist.")
    if alert.read_at is None:
        alert.read_at = utcnow()
        db.flush()
    return Message(detail="Marked as read.")


@router.post("/read-all", response_model=Message)
def mark_all_read(db: Session = Depends(get_db),
                  organization: Organization = Depends(get_current_organization)):
    now = utcnow()
    count = db.query(Alert).filter(
        Alert.organization_id == organization.id, Alert.read_at.is_(None)
    ).update({Alert.read_at: now}, synchronize_session=False)
    return Message(detail=f"{count} alert(s) marked as read.")


@router.get("/preferences", summary="Your current channel choices")
def get_preferences(user: User = Depends(get_current_user)):
    preferences = dict(user.notification_preferences or {})
    return {
        "preferences": {
            channel: bool(preferences.get(channel, channel == Channel.EMAIL.value))
            for channel in (Channel.EMAIL.value, Channel.WEB_PUSH.value,
                            Channel.TELEGRAM.value)
        },
        "telegram_chat_id": user.telegram_chat_id,
        "telegram_linked": bool(user.telegram_chat_id),
        "web_push_linked": bool(user.web_push_subscription),
        "note": "Email, web push and Telegram are free. Annam does not send SMS.",
    }


@router.put("/preferences", summary="Choose your free channels")
def set_preferences(payload: PreferencesIn, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    preferences = dict(user.notification_preferences or {})
    for channel in (Channel.EMAIL.value, Channel.WEB_PUSH.value, Channel.TELEGRAM.value):
        value = getattr(payload, channel, None)
        if value is not None:
            preferences[channel] = bool(value)
    user.notification_preferences = preferences
    if payload.telegram_chat_id is not None:
        user.telegram_chat_id = payload.telegram_chat_id or None
    if payload.web_push_subscription is not None:
        user.web_push_subscription = payload.web_push_subscription
    db.flush()
    return {
        "preferences": preferences,
        "telegram_linked": bool(user.telegram_chat_id),
        "web_push_linked": bool(user.web_push_subscription),
        "note": "Email, web push and Telegram are free. Annam does not send SMS.",
    }
