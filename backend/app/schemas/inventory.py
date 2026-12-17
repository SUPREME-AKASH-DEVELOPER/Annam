from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, model_validator

from app.models.enums import BatchStatus, InventorySource
from app.schemas.common import ORMModel


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category: Optional[str] = Field(default=None, max_length=48)
    sku: Optional[str] = Field(default=None, max_length=64)
    barcode: Optional[str] = Field(default=None, max_length=32)
    unit: str = Field(default="pcs", max_length=16)
    unit_weight_kg: float = Field(default=1.0, gt=0, le=10_000)
    shelf_life_days: Optional[int] = Field(default=None, ge=0, le=3650)
    storage: Optional[str] = Field(default=None, max_length=24)
    unit_cost: float = Field(default=0.0, ge=0)
    unit_price: float = Field(default=0.0, ge=0)


class ProductOut(ORMModel):
    id: int
    name: str
    category: str
    sku: Optional[str] = None
    barcode: Optional[str] = None
    unit: str
    unit_weight_kg: float
    shelf_life_days: int
    storage: str
    unit_cost: float
    unit_price: float


class BatchIn(BaseModel):
    product_id: Optional[int] = None
    product: Optional[ProductIn] = None
    quantity: float = Field(gt=0, le=1_000_000)
    unit: Optional[str] = Field(default=None, max_length=16)
    best_before: date
    received_on: Optional[date] = None
    storage_location: Optional[str] = Field(default=None, max_length=64)
    batch_code: Optional[str] = Field(default=None, max_length=48)
    source: InventorySource = InventorySource.MANUAL

    @model_validator(mode="after")
    def _one_product_reference(self):
        if self.product_id is None and self.product is None:
            raise ValueError("Provide either product_id or a product to create.")
        if self.received_on and self.received_on > self.best_before:
            raise ValueError("received_on cannot be after best_before.")
        return self


class BatchUpdate(BaseModel):
    quantity: Optional[float] = Field(default=None, ge=0, le=1_000_000)
    best_before: Optional[date] = None
    storage_location: Optional[str] = Field(default=None, max_length=64)
    status: Optional[BatchStatus] = None


class RiskOut(BaseModel):
    score: float
    band: str
    days_to_expiry: int
    projected_surplus: float
    forecast_demand: float
    explanation: str
    recommended_action: str
    components: Dict[str, float] = Field(default_factory=dict)


class BatchOut(ORMModel):
    id: int
    product_id: int
    product_name: Optional[str] = None
    category: Optional[str] = None
    quantity: float
    initial_quantity: float
    unit: str
    received_on: date
    best_before: date
    days_to_expiry: Optional[int] = None
    storage_location: Optional[str] = None
    batch_code: Optional[str] = None
    source: str
    status: str
    weight_kg: Optional[float] = None
    unit_price: Optional[float] = None
    risk: Optional[RiskOut] = None


class SalesRecordIn(BaseModel):
    product_id: int
    record_date: date
    quantity_sold: float = Field(ge=0)
    quantity_wasted: float = Field(default=0.0, ge=0)
    quantity_donated: float = Field(default=0.0, ge=0)
    revenue: float = Field(default=0.0, ge=0)


class ScanRequest(BaseModel):
    barcode: str = Field(min_length=1, max_length=32)


class ForecastQuery(BaseModel):
    horizon: int = Field(default=7, ge=1, le=60)
    backend: Optional[str] = None
