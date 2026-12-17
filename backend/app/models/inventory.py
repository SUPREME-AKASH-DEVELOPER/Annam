"""Product catalogue, stock batches, sales history and model outputs."""
from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import (
    Date, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import BatchStatus, InventorySource


class Product(Base, TimestampMixin):
    """A catalogue entry owned by one business."""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    sku: Mapped[Optional[str]] = mapped_column(String(64))
    barcode: Mapped[Optional[str]] = mapped_column(String(32), index=True)

    category: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    unit: Mapped[str] = mapped_column(String(16), default="pcs")
    unit_weight_kg: Mapped[float] = mapped_column(Float, default=1.0)

    shelf_life_days: Mapped[int] = mapped_column(Integer, default=7)
    storage: Mapped[str] = mapped_column(String(24), default="ambient")

    unit_cost: Mapped[float] = mapped_column(Float, default=0.0)
    unit_price: Mapped[float] = mapped_column(Float, default=0.0)

    is_active: Mapped[bool] = mapped_column(Integer, default=1)

    batches: Mapped[List["InventoryBatch"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_products_organization_id_name"),
        Index("ix_products_org_category", "organization_id", "category"),
    )

    def weight_kg(self, quantity: float) -> float:
        if self.unit_weight_kg:
            return float(quantity) * float(self.unit_weight_kg)
        # No weight per unit recorded: a mass or volume unit still converts.
        from app.services.units import kg_per_unit
        return float(quantity) * (kg_per_unit(self.unit) or 1.0)


class InventoryBatch(Base, TimestampMixin):
    """One delivery of one product, with its own best before date."""

    __tablename__ = "inventory_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product: Mapped[Product] = relationship(back_populates="batches")

    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    initial_quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(16), default="pcs")

    received_on: Mapped[date] = mapped_column(Date, nullable=False)
    best_before: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    storage_location: Mapped[Optional[str]] = mapped_column(String(64))
    batch_code: Mapped[Optional[str]] = mapped_column(String(48))
    source: Mapped[str] = mapped_column(String(16), default=InventorySource.MANUAL.value)
    status: Mapped[str] = mapped_column(
        String(16), default=BatchStatus.ACTIVE.value, index=True
    )

    __table_args__ = (
        Index("ix_inventory_org_status_expiry", "organization_id", "status", "best_before"),
    )

    def days_to_expiry(self, today: Optional[date] = None) -> int:
        today = today or date.today()
        return (self.best_before - today).days


class SalesRecord(Base):
    """Daily sales and recorded waste. The training table for forecasting."""

    __tablename__ = "sales_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    record_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    quantity_sold: Mapped[float] = mapped_column(Float, default=0.0)
    quantity_wasted: Mapped[float] = mapped_column(Float, default=0.0)
    quantity_donated: Mapped[float] = mapped_column(Float, default=0.0)
    revenue: Mapped[float] = mapped_column(Float, default=0.0)

    # Exogenous signals the forecaster can use.
    is_holiday: Mapped[int] = mapped_column(Integer, default=0)
    weather_code: Mapped[Optional[str]] = mapped_column(String(16))
    footfall: Mapped[Optional[int]] = mapped_column(Integer)

    __table_args__ = (
        UniqueConstraint(
            "product_id", "record_date", name="uq_sales_records_product_id_record_date"
        ),
        Index("ix_sales_org_product_date", "organization_id", "product_id", "record_date"),
    )


class DemandForecast(Base):
    """One predicted day of demand for one product."""

    __tablename__ = "demand_forecasts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )

    target_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    predicted_demand: Mapped[float] = mapped_column(Float, nullable=False)
    lower_bound: Mapped[float] = mapped_column(Float, default=0.0)
    upper_bound: Mapped[float] = mapped_column(Float, default=0.0)

    backend: Mapped[str] = mapped_column(String(16), default="ridge")
    model_version: Mapped[str] = mapped_column(String(24), default="v1")
    backtest_mape: Mapped[Optional[float]] = mapped_column(Float)
    backtest_mae: Mapped[Optional[float]] = mapped_column(Float)
    generated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "product_id", "target_date", name="uq_demand_forecasts_product_id_target_date"
        ),
    )


class WasteRiskScore(Base):
    """An explainable 0 to 100 score for one batch at one point in time."""

    __tablename__ = "waste_risk_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("inventory_batches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )

    score: Mapped[float] = mapped_column(Float, nullable=False)
    band: Mapped[str] = mapped_column(String(12), nullable=False, index=True)

    days_to_expiry: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_on_hand: Mapped[float] = mapped_column(Float, nullable=False)
    forecast_demand: Mapped[float] = mapped_column(Float, nullable=False)
    projected_surplus: Mapped[float] = mapped_column(Float, nullable=False)

    components: Mapped[dict] = mapped_column(JSON, default=dict)
    explanation: Mapped[str] = mapped_column(Text, default="")
    model_version: Mapped[str] = mapped_column(String(24), default="v1")
    scored_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)


class ReorderRecommendation(Base):
    __tablename__ = "reorder_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )

    current_stock: Mapped[float] = mapped_column(Float, default=0.0)
    forecast_demand: Mapped[float] = mapped_column(Float, default=0.0)
    safety_stock: Mapped[float] = mapped_column(Float, default=0.0)
    recommended_quantity: Mapped[float] = mapped_column(Float, default=0.0)
    previous_order_quantity: Mapped[float] = mapped_column(Float, default=0.0)

    expected_saving_inr: Mapped[float] = mapped_column(Float, default=0.0)
    expected_waste_avoided_kg: Mapped[float] = mapped_column(Float, default=0.0)
    rationale: Mapped[str] = mapped_column(Text, default="")
    horizon_days: Mapped[int] = mapped_column(Integer, default=7)
    generated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
