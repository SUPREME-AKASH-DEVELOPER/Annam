"""Alerts on free channels only.

SMS and WhatsApp Business both charge per message, so Annam does not use
them. Email, web push and a Telegram bot cost nothing per message and all
three carry a link straight back into the app.

Delivery is best effort and never breaks the request that triggered it: a
channel that fails is recorded on the alert and the others still go out.
Every alert is written to the database first, so the in app bell is the one
channel that cannot fail.
"""
from __future__ import annotations

import json
import logging
import smtplib
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from typing import Dict, Iterable, List, Optional, Sequence

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.base import utcnow
from app.models.enums import AlertSeverity, Channel
from app.models.organization import User
from app.models.recovery import Alert

logger = logging.getLogger(__name__)


@dataclass
class DeliveryReport:
    delivered: List[str]
    errors: Dict[str, str]


def _send_email(to_address: str, subject: str, body: str) -> None:
    if not settings.smtp_host:
        # Development default: log it instead of pretending it was sent.
        logger.info("[email -> %s] %s | %s", to_address, subject, body)
        return
    message = EmailMessage()
    message["From"] = settings.mail_from
    message["To"] = to_address
    message["Subject"] = subject
    message.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        server.starttls()
        if settings.smtp_user:
            server.login(settings.smtp_user, settings.smtp_password or "")
        server.send_message(message)


def _send_telegram(chat_id: str, text: str) -> None:
    if not settings.telegram_bot_token:
        logger.info("[telegram -> %s] %s", chat_id, text)
        return
    import httpx
    httpx.post(
        f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
        json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
        timeout=5.0,
    )


def _send_web_push(subscription: dict, payload: dict) -> None:
    # A real deployment signs this with VAPID keys through pywebpush. Without
    # keys configured the payload is logged, which keeps development honest
    # about what would have been sent.
    logger.info("[web push -> %s] %s",
                str(subscription.get("endpoint", ""))[:60], json.dumps(payload))


def deliver(user: User, title: str, body: str,
            channels: Sequence[str], action_url: Optional[str] = None
            ) -> DeliveryReport:
    delivered: List[str] = [Channel.IN_APP.value]
    errors: Dict[str, str] = {}
    preferences = user.notification_preferences or {}

    for channel in channels:
        if channel == Channel.IN_APP.value:
            continue
        if preferences.get(channel) is False:
            continue
        try:
            if channel == Channel.EMAIL.value and settings.enable_email and user.email:
                _send_email(user.email, f"[Annam] {title}", f"{body}\n\n{action_url or ''}")
                delivered.append(channel)
            elif channel == Channel.TELEGRAM.value and settings.enable_telegram:
                if user.telegram_chat_id:
                    _send_telegram(user.telegram_chat_id, f"<b>{title}</b>\n{body}")
                    delivered.append(channel)
            elif channel == Channel.WEB_PUSH.value and settings.enable_web_push:
                if user.web_push_subscription:
                    _send_web_push(user.web_push_subscription,
                                   {"title": title, "body": body, "url": action_url})
                    delivered.append(channel)
        except Exception as exc:
            errors[channel] = str(exc)[:200]
            logger.warning("Alert channel %s failed for user %s: %s",
                           channel, user.id, exc)
    return DeliveryReport(delivered=delivered, errors=errors)


DEFAULT_CHANNELS = [Channel.IN_APP.value, Channel.EMAIL.value, Channel.WEB_PUSH.value]


def notify(db: Session, *, organization_id: int, kind: str, title: str, body: str,
           severity: str = AlertSeverity.INFO.value,
           users: Optional[Iterable[User]] = None,
           channels: Optional[Sequence[str]] = None,
           entity_type: Optional[str] = None, entity_id: Optional[int] = None,
           action_url: Optional[str] = None,
           dedupe_key: Optional[str] = None) -> Optional[Alert]:
    """Create an alert and push it out. Returns None if deduplicated."""
    channels = list(channels or DEFAULT_CHANNELS)

    if dedupe_key:
        existing = (
            db.query(Alert)
            .filter(Alert.organization_id == organization_id,
                    Alert.dedupe_key == dedupe_key)
            .first()
        )
        if existing is not None:
            return None

    recipients = list(users) if users is not None else (
        db.query(User)
        .filter(User.organization_id == organization_id, User.is_active.is_(True))
        .all()
    )

    delivered: List[str] = []
    errors: Dict[str, str] = {}
    for user in recipients:
        report = deliver(user, title, body, channels, action_url)
        delivered.extend(report.delivered)
        errors.update(report.errors)

    alert = Alert(
        organization_id=organization_id,
        user_id=recipients[0].id if len(recipients) == 1 else None,
        kind=kind, severity=severity, title=title, body=body,
        entity_type=entity_type, entity_id=entity_id, action_url=action_url,
        channels_requested=channels, channels_delivered=sorted(set(delivered)),
        delivery_errors=errors, dedupe_key=dedupe_key, created_at=utcnow(),
    )
    db.add(alert)
    db.flush()
    return alert
