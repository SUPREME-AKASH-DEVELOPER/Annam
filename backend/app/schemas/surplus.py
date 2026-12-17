from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import Channel, FoodCondition, ListingStatus, PickupStatus
from app.schemas.common import ORMModel


def _local_naive(value: Optional[datetime]) -> Optional[datetime]:
    if value is not None and value.tzinfo is not None:
        return value.astimezone().replace(tzinfo=None)
    return value


class ListingIn(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=2000)
    category: Optional[str] = Field(default=None, max_length=48)
    batch_id: Optional[int] = None
    product_id: Optional[int] = None
    quantity: float = Field(gt=0, le=1_000_000)
    unit: str = Field(default="pcs", min_length=1, max_length=16)
    weight_kg: Optional[float] = Field(default=None, ge=0)
    best_before: date
    pickup_start: datetime
    pickup_end: datetime
    # Blank means "my shop", filled in from the organisation on the server.
    pickup_address: Optional[str] = Field(default=None, max_length=400)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    requires_cold_chain: Optional[bool] = None
    is_cooked: Optional[bool] = None
    allergens: List[str] = Field(default_factory=list)
    notify_channels: List[Channel] = Field(
        default_factory=lambda: [Channel.EMAIL, Channel.WEB_PUSH]
    )

    _local_times = field_validator("pickup_start", "pickup_end")(
        lambda cls, value: _local_naive(value)
    )

    @model_validator(mode="after")
    def _window_is_sane(self):
        if self.pickup_end <= self.pickup_start:
            raise ValueError("pickup_end must be after pickup_start.")
        if (self.pickup_end - self.pickup_start).total_seconds() > 7 * 24 * 3600:
            raise ValueError("A pickup window cannot be longer than a week.")
        if self.best_before < date.today():
            raise ValueError(
                "This food is past its best before date, so it cannot be offered "
                "to people. Send it through the recovery cascade instead."
            )
        if self.pickup_end <= datetime.now():
            raise ValueError("The pickup window has already ended. Choose a time later today or after.")
        if self.pickup_start.date() > self.best_before:
            raise ValueError(
                "Pickup starts after the best before date, so the food would be "
                "past its date by the time anyone collects it."
            )
        if not self.unit.strip():
            raise ValueError("Enter a unit, such as pcs, kg or gm.")
        return self


class MatchOut(BaseModel):
    recipient_org_id: int
    recipient_name: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    score: float
    distance_km: float
    road_km: Optional[float] = None
    eta_minutes: Optional[int] = None
    explanation: str
    status: str = "suggested"
    components: Dict[str, float] = Field(default_factory=dict)


class ListingOut(ORMModel):
    id: int
    organization_id: int
    donor_name: Optional[str] = None
    title: str
    description: Optional[str] = None
    category: str
    quantity: float
    unit: str
    weight_kg: float
    best_before: date
    pickup_start: datetime
    pickup_end: datetime
    pickup_address: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    requires_cold_chain: bool = False
    is_cooked: bool = False
    status: str
    created_at: Optional[datetime] = None
    distance_km: Optional[float] = None
    meals: Optional[float] = None
    matches: List[MatchOut] = Field(default_factory=list)


class PickupIn(BaseModel):
    listing_id: int
    scheduled_start: Optional[datetime] = None
    scheduled_end: Optional[datetime] = None
    volunteer_user_id: Optional[int] = None
    notes: Optional[str] = Field(default=None, max_length=1000)

    _local_times = field_validator("scheduled_start", "scheduled_end")(
        lambda cls, value: _local_naive(value)
    )


class PickupComplete(BaseModel):
    collected_quantity: Optional[float] = Field(default=None, ge=0)
    collected_weight_kg: Optional[float] = Field(default=None, ge=0)
    notes: Optional[str] = Field(default=None, max_length=1000)


class PickupOut(ORMModel):
    id: int
    listing_id: int
    listing_title: Optional[str] = None
    pickup_address: Optional[str] = None
    donor_org_id: int
    donor_name: Optional[str] = None
    recipient_org_id: int
    recipient_name: Optional[str] = None
    volunteer_user_id: Optional[int] = None
    scheduled_start: datetime
    scheduled_end: datetime
    status: str
    collected_quantity: Optional[float] = None
    collected_weight_kg: Optional[float] = None
    completed_at: Optional[datetime] = None
    distance_km: Optional[float] = None


class RouteRequest(BaseModel):
    pickup_ids: List[int] = Field(min_length=1, max_length=40)
    start_latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    start_longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    volunteer_user_id: Optional[int] = None
    return_to_start: bool = True
    vehicle_capacity_kg: Optional[float] = Field(default=None, gt=0)


class RecoveryIn(BaseModel):
    batch_id: Optional[int] = None
    listing_id: Optional[int] = None
    category: Optional[str] = Field(default=None, max_length=48)
    condition: FoodCondition = FoodCondition.PAST_BEST_BEFORE
    quantity: Optional[float] = Field(default=None, gt=0)
    weight_kg: Optional[float] = Field(default=None, gt=0, le=100_000)
    days_past_expiry: int = Field(default=0, ge=0, le=365)
    safety_checks: Dict[str, bool] = Field(default_factory=dict)
    partner_org_id: Optional[int] = None
    commit: bool = False

    @model_validator(mode="after")
    def _needs_something_to_assess(self):
        if self.batch_id is None and self.weight_kg is None:
            raise ValueError("Provide a batch_id or a weight_kg to assess.")
        if self.batch_id is None and not self.category:
            raise ValueError("Provide a category when there is no batch_id.")
        return self
