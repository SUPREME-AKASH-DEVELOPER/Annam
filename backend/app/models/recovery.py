"""The waste to resource cascade and the alert log.

Food that no person can eat is still a resource. Annam routes it down a
cascade: people first, then animals, then compost, then biogas, and only
what fails every test goes to landfill.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.models.enums import AlertSeverity, RecoveryTier


class RecoveryRecord(Base, TimestampMixin):
    __tablename__ = "recovery_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batch_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("inventory_batches.id", ondelete="SET NULL"), index=True
    )
    listing_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("surplus_listings.id", ondelete="SET NULL")
    )
    partner_org_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("organizations.id", ondelete="SET NULL"), index=True
    )

    tier: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    condition: Mapped[str] = mapped_column(String(24), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, default=0.0)
    weight_kg: Mapped[float] = mapped_column(Float, default=0.0)

    # Why this tier and not the one above it.
    reason: Mapped[str] = mapped_column(Text, default="")
    rejected_tiers: Mapped[Optional[list]] = mapped_column(JSON, default=list)
    safety_checks: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    assessed_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    # Resource yields, used by the impact dashboard.
    compost_kg: Mapped[float] = mapped_column(Float, default=0.0)
    biogas_m3: Mapped[float] = mapped_column(Float, default=0.0)
    energy_kwh: Mapped[float] = mapped_column(Float, default=0.0)
    co2e_avoided_kg: Mapped[float] = mapped_column(Float, default=0.0)

    recorded_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    __table_args__ = (
        Index("ix_recovery_org_tier_date", "organization_id", "tier", "recorded_on"),
    )


class Alert(Base):
    """One notification, with the channels it actually went out on."""

    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )

    kind: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(
        String(12), default=AlertSeverity.INFO.value, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, default="")

    entity_type: Mapped[Optional[str]] = mapped_column(String(32))
    entity_id: Mapped[Optional[int]] = mapped_column(Integer)
    action_url: Mapped[Optional[str]] = mapped_column(String(300))

    channels_requested: Mapped[Optional[list]] = mapped_column(JSON, default=list)
    channels_delivered: Mapped[Optional[list]] = mapped_column(JSON, default=list)
    delivery_errors: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)

    # Dedupe key stops the same expiry warning firing on every batch run.
    dedupe_key: Mapped[Optional[str]] = mapped_column(String(160), index=True)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)


class ImpactLedgerEntry(Base):
    """Append only record of every kilogram that avoided the bin.

    Analytics read from here, so a changed listing can never rewrite history.
    """

    __tablename__ = "impact_ledger"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    counterparty_org_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("organizations.id", ondelete="SET NULL")
    )

    entry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    tier: Mapped[str] = mapped_column(
        String(16), default=RecoveryTier.HUMAN.value, nullable=False, index=True
    )
    category: Mapped[str] = mapped_column(String(48), nullable=False, index=True)

    weight_kg: Mapped[float] = mapped_column(Float, default=0.0)
    meals: Mapped[float] = mapped_column(Float, default=0.0)
    co2e_avoided_kg: Mapped[float] = mapped_column(Float, default=0.0)
    water_litres_saved: Mapped[float] = mapped_column(Float, default=0.0)
    value_inr: Mapped[float] = mapped_column(Float, default=0.0)

    source_type: Mapped[str] = mapped_column(String(24), default="pickup")
    source_id: Mapped[Optional[int]] = mapped_column(Integer)
    is_sale: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    __table_args__ = (
        Index("ix_ledger_org_date", "organization_id", "entry_date"),
        # The leaderboard groups the whole platform by date and tier.
        Index("ix_ledger_date_tier", "entry_date", "tier"),
        Index("ix_ledger_org_date_tier", "organization_id", "entry_date", "tier"),
    )
