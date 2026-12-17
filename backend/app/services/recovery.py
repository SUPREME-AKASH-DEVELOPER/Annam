"""The waste to resource cascade.

Food that no person can eat is still a resource. Annam walks every item
down a fixed ladder and stops at the highest rung it genuinely qualifies
for:

  people  -> animals -> compost -> biogas -> landfill

Two rules are absolute and no score can override them:

  * Food that is mouldy, spoiled, chemically contaminated or has been
    through a temperature failure never goes to an animal. A gaushala is
    not a bin. This is the single most important safety rule in Annam.
  * Anything a person can still safely eat is never sent down the ladder
    at all.

Yields and emissions figures are planning estimates from published ranges,
not measurements. docs/model-evaluation.md lists every constant and its
uncertainty.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from app.core.i18n import category_label, t
from app.models.enums import FoodCondition, RecoveryTier
from app.services.taxonomy import get_category

MODEL_VERSION = "recovery-v1.1"

# Emissions accounting.
#
# Only the top rung may claim the emissions of growing the food. Once food
# has spoiled, the farming, transport and refrigeration behind it have
# already happened and nothing can take them back. Claiming them again at
# every rung is the most common way a sustainability dashboard inflates its
# own numbers, so Annam accounts for each route by what it actually avoids:
#
#   people   the replacement meal that no longer has to be produced
#   animals  landfill methane, plus the bought in feed it displaces
#   compost  landfill methane, plus a little synthetic fertiliser
#   biogas   landfill methane, plus the fossil energy the gas displaces
#
CO2E_LANDFILL_DIVERSION_PER_KG = 0.80    # methane avoided per kg kept out of landfill
CO2E_FEED_DISPLACEMENT_PER_KG = 0.60     # emissions of the feed no longer bought
CO2E_FERTILISER_DISPLACEMENT_PER_KG = 0.10
CO2E_PER_KWH_DISPLACED = 0.21            # Indian grid and LPG blend

# Energy content of biogas from anaerobic digestion.
KWH_PER_M3_BIOGAS = 6.0        # thermal
ELECTRICAL_EFFICIENCY = 0.35   # typical small digester with a generator

# Conditions in which food may still reach a person.
HUMAN_SAFE_CONDITIONS = {FoodCondition.FRESH.value, FoodCondition.NEAR_EXPIRY.value}

# Conditions that permanently disqualify an item from animal feed.
ANIMAL_UNSAFE_CONDITIONS = {
    FoodCondition.SPOILED.value, FoodCondition.CONTAMINATED.value
}

# Safety flags that block animal feed whatever the stated condition is.
ANIMAL_BLOCKING_FLAGS = (
    "mould_visible", "off_smell", "pest_contact", "chemical_contact",
    "temperature_abuse", "contains_bones", "heavily_spiced",
    "contains_chocolate", "contains_onion_garlic",
)


def animal_blocking_checks() -> Dict[str, str]:
    """Flag to message, in the request's language."""
    return {flag: t(f"check.{flag}") for flag in ANIMAL_BLOCKING_FLAGS}

# Flags that block composting.
COMPOST_BLOCKING_FLAGS = (
    "chemical_contact", "non_organic_packaging", "glass_or_metal",
)


def compost_blocking_checks() -> Dict[str, str]:
    return {flag: t(f"check.{flag}") for flag in COMPOST_BLOCKING_FLAGS}


@dataclass
class RecoveryDecision:
    tier: str
    partner_kind: Optional[str]
    reason: str
    rejected_tiers: List[Dict[str, str]] = field(default_factory=list)
    safety_checks: Dict[str, bool] = field(default_factory=dict)
    compost_kg: float = 0.0
    biogas_m3: float = 0.0
    energy_kwh: float = 0.0
    electrical_kwh: float = 0.0
    co2e_avoided_kg: float = 0.0
    meals: float = 0.0
    model_version: str = MODEL_VERSION

    def as_dict(self) -> dict:
        return {
            "tier": self.tier,
            "partner_kind": self.partner_kind,
            "reason": self.reason,
            "rejected_tiers": self.rejected_tiers,
            "safety_checks": self.safety_checks,
            "compost_kg": round(self.compost_kg, 2),
            "biogas_m3": round(self.biogas_m3, 3),
            "energy_kwh": round(self.energy_kwh, 2),
            "electrical_kwh": round(self.electrical_kwh, 2),
            "co2e_avoided_kg": round(self.co2e_avoided_kg, 2),
            "meals": round(self.meals, 1),
            "model_version": self.model_version,
        }


PARTNER_KIND = {
    RecoveryTier.HUMAN.value: "ngo",
    RecoveryTier.ANIMAL.value: "animal_shelter",
    RecoveryTier.COMPOST.value: "compost_yard",
    RecoveryTier.BIOGAS.value: "biogas_plant",
    RecoveryTier.LANDFILL.value: None,
}


def _blocking(checks: Dict[str, bool], flags) -> List[str]:
    return [t(f"check.{flag}") for flag in flags if checks.get(flag)]


def assess(*, category: str, condition: str, weight_kg: float,
           days_past_expiry: int = 0,
           safety_checks: Optional[Dict[str, bool]] = None,
           kg_per_meal: float = 0.5) -> RecoveryDecision:
    """Decide the best remaining use for one quantity of food."""
    spec = get_category(category)
    checks = {k: bool(v) for k, v in (safety_checks or {}).items()}
    condition = str(condition or FoodCondition.FRESH.value).lower()
    weight = max(0.0, float(weight_kg))
    rejected: List[Dict[str, str]] = []

    hard_unsafe = bool(
        checks.get("mould_visible") or checks.get("chemical_contact")
        or checks.get("pest_contact") or condition in ANIMAL_UNSAFE_CONDITIONS
    )

    # Rung 1: people.
    if condition in HUMAN_SAFE_CONDITIONS and days_past_expiry <= 0 and not hard_unsafe:
        return _finalise(RecoveryTier.HUMAN.value, spec, weight, checks, rejected,
                         t("recovery.human"), kg_per_meal)
    readable_condition = t(f"condition.{condition}") if f"condition.{condition}" else condition
    rejected.append({
        "tier": RecoveryTier.HUMAN.value,
        "reason": (
            t("recovery.reject.contaminated") if hard_unsafe
            else t("recovery.reject.one_day_past" if days_past_expiry == 1
                   else "recovery.reject.days_past", days=days_past_expiry)
            if days_past_expiry > 0 and condition == "past_best_before"
            else t("recovery.reject.condition_days",
                   condition=readable_condition, days=days_past_expiry)
            if days_past_expiry > 0
            else t("recovery.reject.condition", condition=readable_condition)
        ),
    })

    # Rung 2: animals. The strictest gate in the system.
    animal_blocks = _blocking(checks, ANIMAL_BLOCKING_FLAGS)
    if condition in ANIMAL_UNSAFE_CONDITIONS:
        animal_blocks.append(t("recovery.reject.condition", condition=readable_condition))
    if not spec.animal_feed_safe:
        animal_blocks.append(t("recovery.reject.not_feed",
                               label=category_label(spec.key)))
    if condition == FoodCondition.STALE.value and days_past_expiry > 3:
        animal_blocks.append(t("recovery.reject.too_old"))

    if not animal_blocks:
        return _finalise(RecoveryTier.ANIMAL.value, spec, weight, checks, rejected,
                         t("recovery.animal"), kg_per_meal)
    rejected.append({
        "tier": RecoveryTier.ANIMAL.value, "reason": animal_blocks[0],
    })

    # Rung 3: compost.
    compost_blocks = _blocking(checks, COMPOST_BLOCKING_FLAGS)
    if not spec.compostable:
        compost_blocks.append(t("recovery.reject.pests",
                                label=category_label(spec.key)))
    if not compost_blocks:
        return _finalise(RecoveryTier.COMPOST.value, spec, weight, checks, rejected,
                         t("recovery.compost"), kg_per_meal)
    rejected.append({"tier": RecoveryTier.COMPOST.value, "reason": compost_blocks[0]})

    # Rung 4: biogas. A sealed digester handles what open composting cannot.
    biogas_blocks = []
    if not spec.biogas_suitable:
        biogas_blocks.append(t("recovery.reject.no_digest",
                               label=category_label(spec.key)))
    if checks.get("chemical_contact") or checks.get("glass_or_metal"):
        biogas_blocks.append(t("recovery.reject.damages"))
    if not biogas_blocks:
        return _finalise(RecoveryTier.BIOGAS.value, spec, weight, checks, rejected,
                         t("recovery.biogas"), kg_per_meal)
    rejected.append({"tier": RecoveryTier.BIOGAS.value, "reason": biogas_blocks[0]})

    return _finalise(
        RecoveryTier.LANDFILL.value, spec, weight, checks, rejected,
        t("recovery.landfill"), kg_per_meal,
    )


def _finalise(tier: str, spec, weight: float, checks: Dict[str, bool],
              rejected: List[Dict[str, str]], reason: str,
              kg_per_meal: float) -> RecoveryDecision:
    compost_kg = weight * spec.compost_yield_ratio if tier == RecoveryTier.COMPOST.value else 0.0
    biogas_m3 = weight * spec.biogas_m3_per_kg if tier == RecoveryTier.BIOGAS.value else 0.0
    energy = biogas_m3 * KWH_PER_M3_BIOGAS
    meals = weight / max(0.01, kg_per_meal) if tier == RecoveryTier.HUMAN.value else 0.0

    return RecoveryDecision(
        tier=tier, partner_kind=PARTNER_KIND[tier], reason=reason,
        rejected_tiers=rejected, safety_checks=checks,
        compost_kg=compost_kg, biogas_m3=biogas_m3, energy_kwh=energy,
        electrical_kwh=energy * ELECTRICAL_EFFICIENCY,
        co2e_avoided_kg=co2e_avoided(tier, weight, spec.co2e_per_kg, energy),
        meals=meals,
    )


def co2e_avoided(tier: str, weight_kg: float, production_co2e_per_kg: float,
                 energy_kwh: float = 0.0) -> float:
    """Emissions avoided by one route, in kg CO2 equivalent.

    Each rung counts only what it genuinely avoids. See the note above.
    """
    weight_kg = max(0.0, float(weight_kg))
    if tier == RecoveryTier.HUMAN.value:
        return weight_kg * float(production_co2e_per_kg)
    if tier == RecoveryTier.ANIMAL.value:
        return weight_kg * (CO2E_LANDFILL_DIVERSION_PER_KG + CO2E_FEED_DISPLACEMENT_PER_KG)
    if tier == RecoveryTier.COMPOST.value:
        return weight_kg * (
            CO2E_LANDFILL_DIVERSION_PER_KG + CO2E_FERTILISER_DISPLACEMENT_PER_KG
        )
    if tier == RecoveryTier.BIOGAS.value:
        return (weight_kg * CO2E_LANDFILL_DIVERSION_PER_KG
                + max(0.0, energy_kwh) * CO2E_PER_KWH_DISPLACED)
    return 0.0


def cascade_reference() -> List[dict]:
    """The ladder, for the help panel in the user interface."""
    return [
        {"tier": tier, "label": t(f"tier.{tier}"),
         "description": t(f"tier.{tier}.desc")}
        for tier in (
            RecoveryTier.HUMAN.value, RecoveryTier.ANIMAL.value,
            RecoveryTier.COMPOST.value, RecoveryTier.BIOGAS.value,
            RecoveryTier.LANDFILL.value,
        )
    ]
