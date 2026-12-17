"""Dynamic markdown.

The cheapest rescue is the one where the food never leaves the shop. Before
Annam offers a batch to an NGO it asks whether a markdown would clear it,
because a sale keeps the food with a person, returns some money to the
business and costs no volunteer a journey.

The markdown is chosen, not looked up. Urgency sets a ceiling, and inside
that ceiling the engine searches for the discount with the best expected
outcome, counting both the money taken at the till and the disposal cost
avoided by not binning the item. Money already spent on the stock is sunk
and is deliberately left out of that comparison.

The uplift model is a constant elasticity response. It is a planning
estimate, not a promise, and the API returns it as a range.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from app.core.i18n import t
from app.ml.risk import fmt_qty
from app.services.taxonomy import get_category

MODEL_VERSION = "discount-v1.1"

# Urgency ceiling. The first rule that matches sets the largest markdown the
# engine may consider; it does not set the markdown itself.
LADDER = [
    # (minimum risk score, maximum hours to expiry, ceiling)
    (85.0, 8.0, 0.50),
    (70.0, 24.0, 0.40),
    (55.0, 48.0, 0.30),
    (40.0, 96.0, 0.20),
]

# Candidate markdowns, in five point steps.
CANDIDATE_STEPS = [i / 20 for i in range(0, 13)]

# Own price elasticity of demand for marked down perishables. Reported
# values sit between 1.2 and 2.5; the midpoint is used and the range drives
# the optimistic and pessimistic bounds.
ELASTICITY = 1.8
ELASTICITY_LOW, ELASTICITY_HIGH = 1.2, 2.5

# A markdown that drops under this share of unit cost destroys more value
# than it rescues, so the ladder stops there.
MIN_PRICE_COST_RATIO = 0.55


@dataclass
class DiscountSuggestionResult:
    discount_pct: float
    original_price: float
    suggested_price: float
    expected_units_sold: float
    expected_units_low: float
    expected_units_high: float
    expected_revenue: float
    revenue_without_discount: float
    revenue_gain: float
    units_still_surplus: float
    rationale: str
    applied: bool
    model_version: str = MODEL_VERSION

    def as_dict(self) -> dict:
        return {
            "discount_pct": round(self.discount_pct * 100, 1),
            "original_price": round(self.original_price, 2),
            "suggested_price": round(self.suggested_price, 2),
            "expected_units_sold": round(self.expected_units_sold, 2),
            "expected_units_range": [
                round(self.expected_units_low, 2), round(self.expected_units_high, 2)
            ],
            "expected_revenue": round(self.expected_revenue, 2),
            "revenue_without_discount": round(self.revenue_without_discount, 2),
            "revenue_gain": round(self.revenue_gain, 2),
            "units_still_surplus": round(self.units_still_surplus, 2),
            "rationale": self.rationale,
            "applied": self.applied,
            "model_version": self.model_version,
        }


def _ladder_discount(risk_score: float, hours_to_expiry: float) -> float:
    for min_risk, max_hours, discount in LADDER:
        if risk_score >= min_risk or hours_to_expiry <= max_hours:
            return discount
    return 0.0


def _uplift(baseline: float, discount: float, elasticity: float) -> float:
    """Constant elasticity response, floored so a markdown never reads as a loss."""
    if discount <= 0:
        return baseline
    return baseline * (1.0 + elasticity * discount)


def suggest_discount(*, risk_score: float, hours_to_expiry: float,
                     unit_price: float, unit_cost: float, stock_on_hand: float,
                     baseline_demand: float, category: str,
                     is_cooked: Optional[bool] = None,
                     disposal_cost_per_unit: Optional[float] = None
                     ) -> DiscountSuggestionResult:
    spec = get_category(category)
    cooked = spec.is_cooked if is_cooked is None else bool(is_cooked)
    price = max(0.0, float(unit_price))
    cost = max(0.0, float(unit_cost))
    stock = max(0.0, float(stock_on_hand))
    baseline = max(0.0, min(float(baseline_demand), stock))

    # Binning a unit is not free: it costs collection and tipping fees.
    disposal = (
        float(disposal_cost_per_unit)
        if disposal_cost_per_unit is not None else max(1.0, 0.04 * price)
    )

    reasons: List[str] = []
    ceiling = _ladder_discount(float(risk_score), float(hours_to_expiry))

    if price <= 0:
        ceiling = 0.0
        reasons.append(t("discount.no_price"))
    elif stock <= 0:
        ceiling = 0.0
        reasons.append(t("discount.no_stock"))
    elif hours_to_expiry <= 0:
        ceiling = 0.0
        reasons.append(t("discount.expired"))
    elif ceiling <= 0:
        reasons.append(t("discount.low_risk"))
    elif cooked and hours_to_expiry > 6:
        # Cooked food is safest moving straight to a kitchen that will serve it today.
        ceiling = min(ceiling, 0.25)
        reasons.append(t("discount.cooked_cap"))

    # Never price below the cost floor, unless the item is hours from the bin.
    if ceiling > 0 and cost > 0 and price > 0:
        floor_price = cost * MIN_PRICE_COST_RATIO
        max_by_cost = max(0.0, 1 - floor_price / price)
        if max_by_cost < ceiling:
            if max_by_cost < 0.05:
                ceiling = 0.0
                reasons.append(t("discount.below_cost"))
            else:
                ceiling = max_by_cost
                reasons.append(t("discount.cost_floor"))

    def outcome(discount: float) -> tuple:
        units = min(stock, _uplift(baseline, discount, ELASTICITY))
        revenue = units * price * (1 - discount)
        # Sunk cost is ignored. The only extra value of a sale is the money
        # taken plus the disposal fee that is no longer paid.
        value = revenue + disposal * (units - min(stock, baseline))
        return units, revenue, value

    candidates = [d for d in CANDIDATE_STEPS if d <= ceiling + 1e-9] or [0.0]
    best = max(candidates, key=lambda d: (outcome(d)[2], -d))
    discount = best if ceiling > 0 else 0.0

    expected, revenue, _ = outcome(discount)
    expected_low = min(stock, _uplift(baseline, discount, ELASTICITY_LOW))
    expected_high = min(stock, _uplift(baseline, discount, ELASTICITY_HIGH))
    suggested_price = round(price * (1 - discount), 2)
    revenue_without = min(stock, baseline) * price
    still_surplus = max(0.0, stock - expected)
    applied = discount > 0

    if applied:
        head = t("discount.head", percent=f"{discount * 100:.0f}",
                 price=f"{suggested_price:.0f}", expected=fmt_qty(expected),
                 stock=fmt_qty(stock), baseline=fmt_qty(min(stock, baseline)))
        tail = (
            t("discount.tail_surplus", revenue=f"{revenue:.0f}",
              full=f"{revenue_without:.0f}", left=fmt_qty(still_surplus))
            if still_surplus > 0 else
            t("discount.tail_clear", revenue=f"{revenue:.0f}")
        )
        rationale = head + tail
        if reasons:
            rationale += " " + " ".join(reasons)
    else:
        rationale = " ".join(reasons) or t("discount.none")

    return DiscountSuggestionResult(
        discount_pct=discount, original_price=price, suggested_price=suggested_price,
        expected_units_sold=expected, expected_units_low=expected_low,
        expected_units_high=expected_high, expected_revenue=revenue,
        revenue_without_discount=revenue_without,
        revenue_gain=revenue - revenue_without, units_still_surplus=still_surplus,
        rationale=rationale, applied=applied,
    )
