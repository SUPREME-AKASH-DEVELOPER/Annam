"""Smart reorder advice.

Classic safety stock sizing, with one change that matters for food: the
service level is pulled down for perishable categories. Running out of rice
costs a sale. Running out of cooked food costs a sale too, but over ordering
it costs the whole tray, so the optimal buffer is deliberately thinner the
faster a category spoils.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from app.core.i18n import category_label, plural_s, t
from app.ml.forecasting import ForecastResult
from app.ml.risk import fmt_qty
from app.services.taxonomy import get_category

MODEL_VERSION = "reorder-v1.1"

# Normal quantiles for the service levels we use.
_Z = {0.80: 0.8416, 0.85: 1.0364, 0.90: 1.2816, 0.95: 1.6449, 0.975: 1.9600}
MAE_TO_SIGMA = 1.2533  # for a normal error, sigma = MAE x sqrt(pi/2)


@dataclass
class ReorderAdvice:
    recommended_quantity: float
    current_stock: float
    forecast_demand: float
    safety_stock: float
    cover_days: int
    service_level: float
    previous_order_quantity: float
    expected_saving_inr: float
    expected_waste_avoided_units: float
    rationale: str
    model_version: str = MODEL_VERSION

    def as_dict(self) -> dict:
        return {
            "recommended_quantity": round(self.recommended_quantity, 2),
            "current_stock": round(self.current_stock, 2),
            "forecast_demand": round(self.forecast_demand, 2),
            "safety_stock": round(self.safety_stock, 2),
            "cover_days": self.cover_days,
            "service_level": self.service_level,
            "previous_order_quantity": round(self.previous_order_quantity, 2),
            "expected_saving_inr": round(self.expected_saving_inr, 2),
            "expected_waste_avoided_units": round(self.expected_waste_avoided_units, 2),
            "rationale": self.rationale,
            "model_version": self.model_version,
        }


def _quantile(service_level: float) -> float:
    key = min(_Z, key=lambda k: abs(k - service_level))
    return _Z[key]


def recommend_reorder(*, forecast: ForecastResult, current_stock: float,
                      category: str, shelf_life_days: int,
                      unit_cost: float = 0.0,
                      previous_order_quantity: float = 0.0,
                      lead_time_days: int = 1,
                      storage_capacity: Optional[float] = None,
                      pack_size: float = 1.0,
                      base_service_level: float = 0.90) -> ReorderAdvice:
    spec = get_category(category)

    # Never buy more than can be sold inside the shelf life or seen by the forecast.
    cover_days = max(1, min(int(shelf_life_days), len(forecast.points), 14))
    expected_demand = float(sum(p.predicted for p in forecast.points[:cover_days]))

    # Perishability discount on the service level.
    service_level = max(0.80, base_service_level - 0.12 * spec.perishability_weight)
    z = _quantile(service_level)

    if forecast.mae is not None and forecast.mae > 0:
        sigma = forecast.mae * MAE_TO_SIGMA
    else:
        spread = [max(0.0, p.upper - p.lower) for p in forecast.points[:cover_days]]
        sigma = (sum(spread) / len(spread) / 2.56) if spread else 0.0

    safety_stock = z * sigma * math.sqrt(max(1, cover_days + lead_time_days))

    target = expected_demand + safety_stock
    recommended = max(0.0, target - max(0.0, current_stock))

    if storage_capacity is not None and storage_capacity > 0:
        headroom = max(0.0, storage_capacity - max(0.0, current_stock))
        recommended = min(recommended, headroom)

    if pack_size > 1:
        recommended = math.ceil(recommended / pack_size) * pack_size
    else:
        recommended = round(recommended)

    reduction = max(0.0, previous_order_quantity - recommended)
    saving = reduction * float(unit_cost or 0.0)

    rationale = _rationale(
        category_label(spec.key), recommended, previous_order_quantity, expected_demand,
        cover_days, safety_stock, current_stock, forecast.backend, service_level,
    )

    return ReorderAdvice(
        recommended_quantity=recommended, current_stock=float(current_stock),
        forecast_demand=expected_demand, safety_stock=safety_stock,
        cover_days=cover_days, service_level=round(service_level, 3),
        previous_order_quantity=float(previous_order_quantity),
        expected_saving_inr=saving, expected_waste_avoided_units=reduction,
        rationale=rationale,
    )


def _rationale(label: str, recommended: float, previous: float, demand: float,
               cover_days: int, safety: float, stock: float, backend: str,
               service_level: float) -> str:
    suffix = plural_s(cover_days)
    if recommended <= 0:
        head = t("reorder.none", days=cover_days, s=suffix)
        if previous >= 1:
            head += t("reorder.none_instead", previous=fmt_qty(previous))
    else:
        head = t("reorder.order", quantity=fmt_qty(recommended),
                 days=cover_days, s=suffix)
        if previous and abs(previous - recommended) >= 1:
            key = "reorder.not" if previous > recommended else "reorder.up_from"
            head += t(key, previous=fmt_qty(previous))

    body = t("reorder.body", backend=backend, demand=fmt_qty(demand),
             stock=fmt_qty(stock), safety=fmt_qty(safety),
             service=f"{service_level * 100:.0f}")
    if previous > recommended:
        body += t("reorder.saving", fewer=fmt_qty(previous - recommended),
                  label=label.lower())
    return head + body
