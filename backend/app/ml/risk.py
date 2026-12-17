"""Waste risk scoring.

A single 0 to 100 number that a shop owner can act on, built from four
readable parts rather than a black box:

  expiry pressure     how close the best before date is, measured against
                      how long this kind of food realistically keeps
  surplus pressure    how much of the stock the forecast says will not sell
                      before that date
  perishability       how unforgiving the category is
  demand slowdown     whether demand is falling away from its own baseline

score = 100 x (0.55 x expiry + 0.45 x surplus) x perishability modifier

The two pressures are added rather than multiplied, because each one is a
risk on its own: a date that is nearly up matters even when the forecast is
confident, since the forecast can be wrong, and a pile the forecast cannot
clear matters even when the date is far off, since the date arrives anyway.

Where the forecast expects the batch to sell out completely, the score is
damped rather than zeroed. Zeroing it would claim certainty the forecast
does not have; leaving it undamped would flag healthy stock as a problem
and train the owner to ignore the column.

Every score is stored with its components and a plain sentence explaining
it, because an owner who does not understand a number will not act on it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional

from app.core.config import settings
from app.core.i18n import band_label, category_label, plural_s, t
from app.ml.forecasting import ForecastResult
from app.models.enums import RiskBand
from app.services.taxonomy import get_category

MODEL_VERSION = "risk-v1.2"

W_EXPIRY = 0.55
W_SURPLUS = 0.45
PRESSURE_CURVE = 0.7          # below 1 so pressure builds early, not all at the end
PERISHABILITY_FLOOR = 0.75    # modifier for an almost imperishable category
PERISHABILITY_SPAN = 0.35     # added on top, scaled by the category weight
SLOWDOWN_BONUS = 8.0          # points added when demand is falling away
NO_SURPLUS_DAMPING = 0.55     # applied when the forecast clears the batch

CRITICAL_THRESHOLD = 85


def _demand_over_window(forecast: ForecastResult, selling_days: int) -> tuple:
    """Expected demand across the whole selling window.

    The forecast horizon is short, typically seven days, while a sack of rice
    may have ninety days left. Counting only the horizon would label every
    long dated item as surplus. Days beyond the horizon are therefore carried
    forward at the forecast daily rate, and the caller is told when that
    happened so the dashboard can say so.
    """
    points = forecast.points
    if selling_days <= 0 or not points:
        return 0.0, False

    covered = min(selling_days, len(points))
    total = float(sum(p.predicted for p in points[:covered]))

    remaining = selling_days - covered
    if remaining <= 0:
        return total, False

    tail = points[-min(7, len(points)):]
    daily_rate = float(sum(p.predicted for p in tail) / len(tail))
    return total + remaining * daily_rate, True


def _clamp01(value: float) -> float:
    return 0.0 if value < 0.0 else (1.0 if value > 1.0 else float(value))


def band_for(score: float) -> str:
    if score >= CRITICAL_THRESHOLD:
        return RiskBand.CRITICAL.value
    if score >= settings.high_risk_threshold:
        return RiskBand.HIGH.value
    if score >= settings.medium_risk_threshold:
        return RiskBand.MEDIUM.value
    return RiskBand.LOW.value


@dataclass
class RiskAssessment:
    score: float
    band: str
    days_to_expiry: int
    stock_on_hand: float
    forecast_demand: float
    projected_surplus: float
    components: Dict[str, float] = field(default_factory=dict)
    explanation: str = ""
    recommended_action: str = "monitor"
    model_version: str = MODEL_VERSION
    notes: List[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "score": round(self.score, 1),
            "band": self.band,
            "days_to_expiry": self.days_to_expiry,
            "stock_on_hand": round(self.stock_on_hand, 2),
            "forecast_demand": round(self.forecast_demand, 2),
            "projected_surplus": round(self.projected_surplus, 2),
            "components": {k: round(v, 4) for k, v in self.components.items()},
            "explanation": self.explanation,
            "recommended_action": self.recommended_action,
            "model_version": self.model_version,
            "notes": self.notes,
        }


def fmt_qty(value: float) -> str:
    """Quantities read like a person wrote them: 12, not 12.000000001."""
    value = round(float(value), 2)
    return str(int(value)) if abs(value - round(value)) < 0.01 else f"{value:.1f}"


def _phrase_days(days: int) -> str:
    if days < 0:
        return t("days.past", days=abs(days), s=plural_s(abs(days)))
    if days == 0:
        return t("days.today")
    if days == 1:
        return t("days.tomorrow")
    return t("days.in", days=days)


def _recommend(score: float, days_to_expiry: int, surplus: float,
               unit_price: float, category_key: str) -> str:
    spec = get_category(category_key)
    if days_to_expiry < 0:
        return "assess_recovery"
    if surplus <= 0:
        return "monitor"
    if score >= settings.high_risk_threshold:
        # Sell it before giving it away, but only while there is time to sell
        # and the food is not a cooked item that has to move immediately.
        if days_to_expiry >= 1 and unit_price > 0 and not spec.is_cooked:
            return "discount_then_donate"
        return "list_for_donation"
    if score >= settings.medium_risk_threshold:
        return "discount"
    return "monitor"


def score_batch(*, category: str, days_to_expiry: int, stock_on_hand: float,
                forecast: Optional[ForecastResult] = None,
                best_before: Optional[date] = None,
                unit_price: float = 0.0,
                historical_daily_mean: Optional[float] = None) -> RiskAssessment:
    """Score one batch. Pure function, so it is trivially testable."""
    spec = get_category(category)
    horizon = max(1, spec.risk_horizon_days)
    stock = max(0.0, float(stock_on_hand))
    notes: List[str] = []

    # 1. Demand that can realistically land before the date runs out.
    selling_days = max(0, days_to_expiry + 1)  # today counts, and so does the date itself
    if forecast is None:
        expected_demand = 0.0
        notes.append(t("risk.note.no_forecast"))
    else:
        expected_demand, extrapolated = _demand_over_window(forecast, selling_days)
        if extrapolated:
            notes.append(t("risk.note.window", days=selling_days,
                            covered=len(forecast.points)))
    expected_demand = max(0.0, float(expected_demand))

    projected_surplus = max(0.0, stock - expected_demand)

    # 2. The two pressures.
    expiry_pressure = _clamp01((horizon - days_to_expiry) / horizon) ** PRESSURE_CURVE
    surplus_pressure = (
        _clamp01(projected_surplus / stock) ** PRESSURE_CURVE if stock > 0 else 0.0
    )

    # 3. Perishability modifies the pair rather than adding to it.
    modifier = PERISHABILITY_FLOOR + PERISHABILITY_SPAN * spec.perishability_weight

    core = W_EXPIRY * expiry_pressure + W_SURPLUS * surplus_pressure
    score = 100.0 * core * modifier

    # 4. Demand that is falling away from its own baseline adds a little.
    slowdown = 0.0
    if forecast is not None and historical_daily_mean and historical_daily_mean > 0:
        forecast_mean = forecast.total / max(1, len(forecast.points))
        slowdown = _clamp01((historical_daily_mean - forecast_mean) / historical_daily_mean)
        score += SLOWDOWN_BONUS * slowdown

    # 5. Nothing is expected to be left over, so this is watchfulness rather
    #    than a problem. The score is kept non zero to allow for the forecast
    #    being wrong, which is exactly what the interval around it admits.
    damping = 1.0
    if projected_surplus <= 0 and stock > 0:
        damping = NO_SURPLUS_DAMPING
        score *= damping

    # 6. Hard rules that beat the arithmetic.
    if stock <= 0:
        score = 0.0
        notes.append(t("risk.note.empty"))
    elif days_to_expiry < 0:
        score = 100.0
        notes.append(t("risk.note.expired"))
    elif days_to_expiry == 0 and projected_surplus > 0:
        score = max(score, 90.0)
        notes.append(t("risk.note.last_day"))

    score = round(min(100.0, max(0.0, score)), 1)
    band = band_for(score)

    components = {
        "expiry_pressure": expiry_pressure,
        "surplus_pressure": surplus_pressure,
        "perishability_weight": spec.perishability_weight,
        "perishability_modifier": modifier,
        "demand_slowdown": slowdown,
        "weighted_core": core,
        "no_surplus_damping": damping,
        "risk_horizon_days": float(horizon),
    }

    action = _recommend(score, days_to_expiry, projected_surplus, unit_price, spec.key)
    explanation = _explain(
        category_label(spec.key), stock, projected_surplus, expected_demand,
        days_to_expiry, band,
        forecast.backend if forecast else "none",
    )

    return RiskAssessment(
        score=score, band=band, days_to_expiry=days_to_expiry, stock_on_hand=stock,
        forecast_demand=expected_demand, projected_surplus=projected_surplus,
        components=components, explanation=explanation, recommended_action=action,
        notes=notes,
    )


def build_explanation(*, category: str, stock_on_hand: float,
                      projected_surplus: float, forecast_demand: float,
                      days_to_expiry: int, band: str,
                      backend: str = "ridge") -> str:
    """Render the sentence from facts, in the caller's language.

    Prose is never stored for display. A sentence written in English at
    02:00 cannot become Hindi when someone opens the dashboard, so the
    numbers are persisted and the words are produced on read.
    """
    return _explain(category_label(category), stock_on_hand, projected_surplus,
                    forecast_demand, days_to_expiry, band, backend)


def _explain(label: str, stock: float, surplus: float, demand: float,
             days_to_expiry: int, band: str, backend: str) -> str:
    when = _phrase_days(days_to_expiry)
    if stock <= 0:
        return t("risk.finished")
    if days_to_expiry < 0:
        return t("risk.expired", label=label, when=when)
    if surplus <= 0:
        return t("risk.all_sells", stock=fmt_qty(stock), when=when)
    share = surplus / stock * 100.0
    return t(
        "risk.surplus", surplus=fmt_qty(surplus), stock=fmt_qty(stock),
        share=f"{share:.0f}", when=when, backend=backend,
        demand=fmt_qty(demand), band=band_label(band),
    )
