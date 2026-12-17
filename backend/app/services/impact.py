"""Impact accounting.

Every rescued kilogram is converted into the four numbers people actually
understand: meals, carbon, water and rupees. The conversion constants are
estimates from published ranges and are configurable, because a dashboard
that hides its assumptions is a dashboard nobody should trust.

Meals use 0.5 kg of food per meal by default. Feeding America uses 1.2 lb,
which is 0.544 kg; Indian mid day meal norms for an adult portion land a
little lower. 0.5 sits between them and is a setting, not a constant.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Sequence

from app.core.config import settings
from app.core.i18n import t as translate
from app.models.enums import RecoveryTier
from app.services.recovery import co2e_avoided
from app.services.taxonomy import get_category


@dataclass
class ImpactValues:
    weight_kg: float
    meals: float
    co2e_avoided_kg: float
    water_litres_saved: float
    value_inr: float

    def as_dict(self) -> dict:
        return {
            "weight_kg": round(self.weight_kg, 2),
            "meals": round(self.meals, 1),
            "co2e_avoided_kg": round(self.co2e_avoided_kg, 2),
            "water_litres_saved": round(self.water_litres_saved, 0),
            "value_inr": round(self.value_inr, 2),
        }


def value_of(weight_kg: float, category: str,
             tier: str = RecoveryTier.HUMAN.value,
             unit_value_inr: Optional[float] = None,
             energy_kwh: float = 0.0) -> ImpactValues:
    """Convert one rescued quantity into its headline numbers."""
    spec = get_category(category)
    weight = max(0.0, float(weight_kg))

    # Only food that reaches a person counts as a meal.
    meals = weight / max(0.01, settings.kg_per_meal) if tier == RecoveryTier.HUMAN.value else 0.0

    # Water is embedded in growing the food, so like emissions it is only
    # genuinely saved when the food replaces food a person would have eaten.
    water = (
        weight * (spec.water_litres_per_kg or settings.water_litres_per_kg)
        if tier == RecoveryTier.HUMAN.value else 0.0
    )

    value = (
        float(unit_value_inr) if unit_value_inr is not None
        else weight * spec.typical_price_inr_per_kg
    )
    if tier != RecoveryTier.HUMAN.value:
        value = 0.0  # compost and gas have value, but not food value

    return ImpactValues(
        weight_kg=weight, meals=meals,
        co2e_avoided_kg=co2e_avoided(tier, weight, spec.co2e_per_kg, energy_kwh),
        water_litres_saved=water, value_inr=value,
    )


@dataclass
class LedgerRow:
    entry_date: date
    tier: str
    category: str
    weight_kg: float
    meals: float
    co2e_avoided_kg: float
    water_litres_saved: float
    value_inr: float
    is_sale: bool = False
    organization_id: Optional[int] = None
    organization_name: Optional[str] = None


@dataclass
class ImpactSummary:
    weight_kg: float = 0.0
    meals: float = 0.0
    co2e_avoided_kg: float = 0.0
    water_litres_saved: float = 0.0
    value_inr: float = 0.0
    entries: int = 0
    by_tier: Dict[str, float] = field(default_factory=dict)
    by_category: Dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "weight_kg": round(self.weight_kg, 2),
            "meals": round(self.meals, 0),
            "co2e_avoided_kg": round(self.co2e_avoided_kg, 2),
            "water_litres_saved": round(self.water_litres_saved, 0),
            "value_inr": round(self.value_inr, 2),
            "entries": self.entries,
            "by_tier": {k: round(v, 2) for k, v in self.by_tier.items()},
            "by_category": {k: round(v, 2) for k, v in self.by_category.items()},
        }


def summarise(rows: Iterable[LedgerRow]) -> ImpactSummary:
    summary = ImpactSummary()
    by_tier: Dict[str, float] = defaultdict(float)
    by_category: Dict[str, float] = defaultdict(float)
    for row in rows:
        summary.entries += 1
        summary.weight_kg += row.weight_kg
        summary.meals += row.meals
        summary.co2e_avoided_kg += row.co2e_avoided_kg
        summary.water_litres_saved += row.water_litres_saved
        summary.value_inr += row.value_inr
        by_tier[row.tier] += row.weight_kg
        by_category[row.category] += row.weight_kg
    summary.by_tier = dict(by_tier)
    summary.by_category = dict(by_category)
    return summary


def weekly_series(rows: Sequence[LedgerRow], weeks: int = 8,
                  today: Optional[date] = None) -> List[dict]:
    """Rescued weight per ISO week, oldest first, with empty weeks kept."""
    today = today or date.today()
    start_of_week = today - timedelta(days=today.weekday())
    buckets: Dict[date, Dict[str, float]] = {}
    for index in range(weeks - 1, -1, -1):
        buckets[start_of_week - timedelta(weeks=index)] = {
            "rescued_kg": 0.0, "wasted_kg": 0.0, "meals": 0.0, "co2e_avoided_kg": 0.0,
        }

    earliest = min(buckets)
    for row in rows:
        if row.entry_date < earliest:
            continue
        week = row.entry_date - timedelta(days=row.entry_date.weekday())
        bucket = buckets.get(week)
        if bucket is None:
            continue
        if row.tier == RecoveryTier.LANDFILL.value:
            bucket["wasted_kg"] += row.weight_kg
        else:
            bucket["rescued_kg"] += row.weight_kg
            bucket["meals"] += row.meals
            bucket["co2e_avoided_kg"] += row.co2e_avoided_kg

    series = []
    for index, (week, values) in enumerate(sorted(buckets.items()), start=1):
        series.append({
            "week_start": week.isoformat(),
            "label": f"W{index}",
            "rescued_kg": round(values["rescued_kg"], 2),
            "wasted_kg": round(values["wasted_kg"], 2),
            "meals": round(values["meals"], 0),
            "co2e_avoided_kg": round(values["co2e_avoided_kg"], 2),
        })
    return series


def leaderboard(rows: Sequence[LedgerRow], limit: int = 10) -> List[dict]:
    """Rank organisations by rescued weight. Gamification that keeps shops in."""
    totals: Dict[int, dict] = {}
    for row in rows:
        if row.organization_id is None or row.tier == RecoveryTier.LANDFILL.value:
            continue
        entry = totals.setdefault(row.organization_id, {
            "organization_id": row.organization_id,
            "name": row.organization_name or f"Organisation {row.organization_id}",
            "weight_kg": 0.0, "meals": 0.0, "co2e_avoided_kg": 0.0,
        })
        entry["weight_kg"] += row.weight_kg
        entry["meals"] += row.meals
        entry["co2e_avoided_kg"] += row.co2e_avoided_kg

    ranked = sorted(totals.values(), key=lambda e: -e["weight_kg"])[:limit]
    for position, entry in enumerate(ranked, start=1):
        entry["rank"] = position
        entry["tier"] = "gold" if position == 1 else "silver" if position == 2 else (
            "bronze" if position == 3 else "member"
        )
        entry["weight_kg"] = round(entry["weight_kg"], 2)
        entry["meals"] = round(entry["meals"], 0)
        entry["co2e_avoided_kg"] = round(entry["co2e_avoided_kg"], 2)
    return ranked


BADGES = [
    ("first_rescue", lambda s, extra: s.entries >= 1),
    ("hundred_kg", lambda s, extra: s.weight_kg >= 100),
    ("thousand_meals", lambda s, extra: s.meals >= 1000),
    ("zero_waste_week",
     lambda s, extra: extra.get("zero_waste_streak_days", 0) >= 7),
    ("full_cascade", lambda s, extra: len({
        tier for tier in s.by_tier
        if tier != RecoveryTier.LANDFILL.value and s.by_tier[tier] > 0
    }) >= 4),
    ("carbon_tonne", lambda s, extra: s.co2e_avoided_kg >= 1000),
]


def badges(summary: ImpactSummary, extra: Optional[dict] = None) -> List[dict]:
    """Labels are resolved per request, so badges speak the user's language."""
    extra = extra or {}
    return [
        {
            "key": key,
            "label": translate(f"badge.{key}"),
            "description": translate(f"badge.{key}.desc"),
            "earned": bool(rule(summary, extra)),
        }
        for key, rule in BADGES
    ]


def zero_waste_streak(rows: Sequence[LedgerRow], today: Optional[date] = None) -> int:
    """Consecutive days up to today with no landfill entry."""
    today = today or date.today()
    landfill_days = {
        r.entry_date for r in rows if r.tier == RecoveryTier.LANDFILL.value
    }
    streak = 0
    cursor = today
    while cursor not in landfill_days and streak < 365:
        streak += 1
        cursor -= timedelta(days=1)
    return streak
