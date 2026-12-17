"""Surplus listings, AI matches, pickups, volunteer routes and discounts."""
from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import ListingStatus, MatchStatus, PickupStatus


class SurplusListing(Base, TimestampMixin):
    __tablename__ = "surplus_listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batch_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("inventory_batches.id", ondelete="SET NULL"), index=True
    )
    product_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL")
    )

    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(48), nullable=False, index=True)

    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(16), default="pcs")
    weight_kg: Mapped[float] = mapped_column(Float, default=0.0)

    best_before: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    requires_cold_chain: Mapped[bool] = mapped_column(Boolean, default=False)
    is_cooked: Mapped[bool] = mapped_column(Boolean, default=False)
    allergens: Mapped[Optional[list]] = mapped_column(JSON, default=list)

    pickup_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    pickup_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    pickup_address: Mapped[str] = mapped_column(String(400), nullable=False)
    latitude: Mapped[Optional[float]] = mapped_column(Float)
    longitude: Mapped[Optional[float]] = mapped_column(Float)

    status: Mapped[str] = mapped_column(
        String(16), default=ListingStatus.PUBLISHED.value, nullable=False, index=True
    )
    notify_channels: Mapped[Optional[list]] = mapped_column(JSON, default=list)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    matches: Mapped[List["ListingMatch"]] = relationship(
        back_populates="listing", cascade="all, delete-orphan"
    )
    pickups: Mapped[List["Pickup"]] = relationship(
        back_populates="listing", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_listings_status_window", "status", "pickup_start", "pickup_end"),
        # The NGO feed filters by status and then by a bounding box, so the
        # three columns belong in one index.
        Index("ix_listings_status_geo", "status", "latitude", "longitude"),
    )


class ListingMatch(Base):
    """A scored donor to recipient pairing produced by the matching engine."""

    __tablename__ = "listing_matches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        ForeignKey("surplus_listings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    listing: Mapped[SurplusListing] = relationship(back_populates="matches")

    recipient_org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )

    score: Mapped[float] = mapped_column(Float, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    distance_km: Mapped[float] = mapped_column(Float, default=0.0)
    components: Mapped[dict] = mapped_column(JSON, default=dict)
    explanation: Mapped[str] = mapped_column(Text, default="")

    status: Mapped[str] = mapped_column(
        String(16), default=MatchStatus.SUGGESTED.value, index=True
    )
    responded_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    __table_args__ = (
        Index("ix_matches_listing_rank", "listing_id", "rank"),
    )


class Pickup(Base, TimestampMixin):
    __tablename__ = "pickups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        ForeignKey("surplus_listings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    listing: Mapped[SurplusListing] = relationship(back_populates="pickups")

    donor_org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recipient_org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    volunteer_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    scheduled_start: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), default=PickupStatus.SCHEDULED.value, nullable=False, index=True
    )

    collected_quantity: Mapped[Optional[float]] = mapped_column(Float)
    collected_weight_kg: Mapped[Optional[float]] = mapped_column(Float)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    cancellation_reason: Mapped[Optional[str]] = mapped_column(String(240))
    notes: Mapped[Optional[str]] = mapped_column(Text)

    # Simple chain of custody, printed on the impact certificate.
    custody_log: Mapped[Optional[list]] = mapped_column(JSON, default=list)


class VolunteerRoute(Base):
    """A multi stop collection round planned for one volunteer."""

    __tablename__ = "volunteer_routes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    volunteer_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    route_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    stops: Mapped[list] = mapped_column(JSON, default=list)
    total_distance_km: Mapped[float] = mapped_column(Float, default=0.0)
    naive_distance_km: Mapped[float] = mapped_column(Float, default=0.0)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=0)
    total_weight_kg: Mapped[float] = mapped_column(Float, default=0.0)
    algorithm: Mapped[str] = mapped_column(String(32), default="nearest_neighbour_2opt")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class DiscountSuggestion(Base):
    """Sell it before you donate it: the markdown that keeps food with people."""

    __tablename__ = "discount_suggestions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("inventory_batches.id", ondelete="CASCADE"), nullable=False, index=True
    )

    risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    hours_to_expiry: Mapped[float] = mapped_column(Float, default=0.0)
    original_price: Mapped[float] = mapped_column(Float, default=0.0)
    suggested_price: Mapped[float] = mapped_column(Float, default=0.0)
    discount_pct: Mapped[float] = mapped_column(Float, default=0.0)

    expected_units_sold: Mapped[float] = mapped_column(Float, default=0.0)
    expected_revenue: Mapped[float] = mapped_column(Float, default=0.0)
    revenue_vs_donating: Mapped[float] = mapped_column(Float, default=0.0)
    rationale: Mapped[str] = mapped_column(Text, default="")
    accepted: Mapped[Optional[bool]] = mapped_column(Boolean)
    generated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
