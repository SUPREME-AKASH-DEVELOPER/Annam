"""Tenants and the people inside them."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import OrgKind, UserRole


class Organization(Base, TimestampMixin):
    """A tenant. Every tenant scoped row carries organization_id."""

    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    subtype: Mapped[Optional[str]] = mapped_column(String(48))

    # Location. Latitude and longitude drive every distance calculation.
    address: Mapped[Optional[str]] = mapped_column(String(400))
    city: Mapped[Optional[str]] = mapped_column(String(80), index=True)
    pincode: Mapped[Optional[str]] = mapped_column(String(12))
    latitude: Mapped[Optional[float]] = mapped_column(Float)
    longitude: Mapped[Optional[float]] = mapped_column(Float)

    phone: Mapped[Optional[str]] = mapped_column(String(24))
    contact_email: Mapped[Optional[str]] = mapped_column(String(160))

    # Recipient side capability profile, used by the matching engine.
    accepted_categories: Mapped[Optional[list]] = mapped_column(JSON, default=list)
    daily_capacity_meals: Mapped[int] = mapped_column(Integer, default=0)
    has_cold_storage: Mapped[bool] = mapped_column(Boolean, default=False)
    has_own_transport: Mapped[bool] = mapped_column(Boolean, default=False)
    service_radius_km: Mapped[float] = mapped_column(Float, default=10.0)
    operating_hours: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)

    # Donor side profile.
    storage_capacity_units: Mapped[int] = mapped_column(Integer, default=0)
    fssai_licence: Mapped[Optional[str]] = mapped_column(String(32))

    # Reliability is learned from completed versus missed pickups.
    reliability_score: Mapped[float] = mapped_column(Float, default=0.80)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)

    users: Mapped[List["User"]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_organizations_kind_active", "kind", "is_active"),
    )

    @property
    def has_coordinates(self) -> bool:
        return self.latitude is not None and self.longitude is not None

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<Organization {self.id} {self.name!r} {self.kind}>"


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(160), nullable=False, unique=True, index=True)
    password_hash: Mapped[Optional[str]] = mapped_column(String(128))
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(24))
    # One of the built in cartoon characters, by key. None shows initials.
    avatar: Mapped[Optional[str]] = mapped_column(String(32))
    role: Mapped[str] = mapped_column(String(24), nullable=False, default=UserRole.STAFF.value)

    organization_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    organization: Mapped[Optional[Organization]] = relationship(back_populates="users")

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    # Free alert channels. No SMS, so no per message cost.
    telegram_chat_id: Mapped[Optional[str]] = mapped_column(String(48))
    web_push_subscription: Mapped[Optional[dict]] = mapped_column(JSON)
    notification_preferences: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)

    @property
    def org_kind(self) -> Optional[str]:
        return self.organization.kind if self.organization else None

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<User {self.id} {self.email!r} {self.role}>"


class OneTimeCode(Base):
    """Email one time passcode. Free alternative to paid SMS OTP."""

    __tablename__ = "one_time_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    code_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), default="login")
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    attempts: Mapped[int] = mapped_column(Integer, default=0)

    __table_args__ = (
        UniqueConstraint("email", "purpose", name="uq_one_time_codes_email_purpose"),
    )
