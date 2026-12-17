"""Food taxonomy.

One table drives a lot of the product: how fast a category spoils, how long
the risk horizon is, whether leftovers may legally and safely go to animals,
whether they compost or digest well, and what a kilogram is worth in carbon
and water terms.

Impact factors are literature derived estimates, not measurements. Sources
and their uncertainty are listed in docs/model-evaluation.md.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass(frozen=True)
class CategorySpec:
    key: str
    label: str
    perishability: str          # very_high | high | medium | low
    perishability_weight: float  # 0 to 1, feeds the risk score
    default_shelf_life_days: int
    risk_horizon_days: int       # the window over which expiry pressure builds
    storage: str                 # ambient | chilled | frozen | hot_hold
    requires_cold_chain: bool
    is_cooked: bool
    animal_feed_safe: bool       # safe for animals when merely past its best
    compostable: bool
    biogas_suitable: bool
    co2e_per_kg: float           # kg CO2 equivalent avoided per kg rescued
    water_litres_per_kg: float
    biogas_m3_per_kg: float      # typical yield in anaerobic digestion
    compost_yield_ratio: float   # kg of finished compost per kg of input
    typical_price_inr_per_kg: float
    aliases: List[str] = field(default_factory=list)


CATEGORIES: Dict[str, CategorySpec] = {
    "bakery": CategorySpec(
        key="bakery", label="Bread and bakery", perishability="high",
        perishability_weight=0.82, default_shelf_life_days=3, risk_horizon_days=4,
        storage="ambient", requires_cold_chain=False, is_cooked=False,
        animal_feed_safe=True, compostable=True, biogas_suitable=True,
        co2e_per_kg=1.6, water_litres_per_kg=1600, biogas_m3_per_kg=0.18,
        compost_yield_ratio=0.30, typical_price_inr_per_kg=60,
        aliases=["bread", "pastry", "cake", "bun", "biscuit"],
    ),
    "dairy": CategorySpec(
        key="dairy", label="Dairy", perishability="very_high",
        perishability_weight=0.92, default_shelf_life_days=4, risk_horizon_days=3,
        storage="chilled", requires_cold_chain=True, is_cooked=False,
        animal_feed_safe=True, compostable=False, biogas_suitable=True,
        co2e_per_kg=3.2, water_litres_per_kg=1000, biogas_m3_per_kg=0.25,
        compost_yield_ratio=0.15, typical_price_inr_per_kg=70,
        aliases=["milk", "curd", "paneer", "cheese", "butter", "yoghurt"],
    ),
    "fruits_veg": CategorySpec(
        key="fruits_veg", label="Fruits and vegetables", perishability="high",
        perishability_weight=0.78, default_shelf_life_days=5, risk_horizon_days=6,
        storage="chilled", requires_cold_chain=False, is_cooked=False,
        animal_feed_safe=True, compostable=True, biogas_suitable=True,
        co2e_per_kg=0.9, water_litres_per_kg=320, biogas_m3_per_kg=0.12,
        compost_yield_ratio=0.35, typical_price_inr_per_kg=45,
        aliases=["fruit", "vegetable", "produce", "greens", "salad"],
    ),
    "cooked_meals": CategorySpec(
        key="cooked_meals", label="Cooked meals", perishability="very_high",
        perishability_weight=0.98, default_shelf_life_days=1, risk_horizon_days=1,
        storage="hot_hold", requires_cold_chain=True, is_cooked=True,
        animal_feed_safe=False, compostable=True, biogas_suitable=True,
        co2e_per_kg=2.8, water_litres_per_kg=1800, biogas_m3_per_kg=0.22,
        compost_yield_ratio=0.25, typical_price_inr_per_kg=120,
        aliases=["cooked", "meal", "curry", "biryani", "buffet", "cooked rice",
                 "sabzi", "dal fry", "thali", "sambar"],
    ),
    "meat_seafood": CategorySpec(
        key="meat_seafood", label="Meat and seafood", perishability="very_high",
        perishability_weight=0.95, default_shelf_life_days=2, risk_horizon_days=2,
        storage="frozen", requires_cold_chain=True, is_cooked=False,
        animal_feed_safe=False, compostable=False, biogas_suitable=True,
        co2e_per_kg=15.0, water_litres_per_kg=4300, biogas_m3_per_kg=0.30,
        compost_yield_ratio=0.10, typical_price_inr_per_kg=320,
        aliases=["meat", "chicken", "mutton", "fish", "prawn", "egg"],
    ),
    "grains_staples": CategorySpec(
        key="grains_staples", label="Grains and staples", perishability="low",
        perishability_weight=0.20, default_shelf_life_days=180, risk_horizon_days=60,
        storage="ambient", requires_cold_chain=False, is_cooked=False,
        animal_feed_safe=True, compostable=True, biogas_suitable=True,
        co2e_per_kg=1.4, water_litres_per_kg=2500, biogas_m3_per_kg=0.20,
        compost_yield_ratio=0.30, typical_price_inr_per_kg=55,
        aliases=["rice", "wheat", "atta", "dal", "pulses", "flour", "sugar"],
    ),
    "packaged": CategorySpec(
        key="packaged", label="Packaged and dry goods", perishability="low",
        perishability_weight=0.25, default_shelf_life_days=120, risk_horizon_days=45,
        storage="ambient", requires_cold_chain=False, is_cooked=False,
        animal_feed_safe=False, compostable=False, biogas_suitable=False,
        co2e_per_kg=2.0, water_litres_per_kg=900, biogas_m3_per_kg=0.08,
        compost_yield_ratio=0.05, typical_price_inr_per_kg=150,
        aliases=["snack", "chips", "namkeen", "noodles", "sauce", "packet"],
    ),
    "beverages": CategorySpec(
        key="beverages", label="Beverages", perishability="medium",
        perishability_weight=0.45, default_shelf_life_days=30, risk_horizon_days=14,
        storage="ambient", requires_cold_chain=False, is_cooked=False,
        animal_feed_safe=False, compostable=False, biogas_suitable=True,
        co2e_per_kg=0.8, water_litres_per_kg=600, biogas_m3_per_kg=0.10,
        compost_yield_ratio=0.05, typical_price_inr_per_kg=80,
        aliases=["juice", "drink", "water", "soda", "tea", "coffee"],
    ),
    "frozen": CategorySpec(
        key="frozen", label="Frozen foods", perishability="medium",
        perishability_weight=0.40, default_shelf_life_days=90, risk_horizon_days=21,
        storage="frozen", requires_cold_chain=True, is_cooked=False,
        animal_feed_safe=False, compostable=False, biogas_suitable=True,
        co2e_per_kg=3.5, water_litres_per_kg=1500, biogas_m3_per_kg=0.20,
        compost_yield_ratio=0.15, typical_price_inr_per_kg=220,
        aliases=["frozen", "ice cream", "peas", "nugget"],
    ),
    "other": CategorySpec(
        key="other", label="Other", perishability="medium",
        perishability_weight=0.50, default_shelf_life_days=14, risk_horizon_days=10,
        storage="ambient", requires_cold_chain=False, is_cooked=False,
        animal_feed_safe=False, compostable=True, biogas_suitable=True,
        co2e_per_kg=2.5, water_litres_per_kg=1200, biogas_m3_per_kg=0.15,
        compost_yield_ratio=0.25, typical_price_inr_per_kg=100,
        aliases=[],
    ),
}

DEFAULT_CATEGORY = "other"

_ALIAS_INDEX: Dict[str, str] = {}
for _spec in CATEGORIES.values():
    _ALIAS_INDEX[_spec.key] = _spec.key
    _ALIAS_INDEX[_spec.label.lower()] = _spec.key
    for _alias in _spec.aliases:
        if _alias in _ALIAS_INDEX and _ALIAS_INDEX[_alias] != _spec.key:
            raise ValueError(
                f"alias {_alias!r} is claimed by both "
                f"{_ALIAS_INDEX[_alias]!r} and {_spec.key!r}"
            )
        _ALIAS_INDEX[_alias] = _spec.key


def get_category(key: Optional[str]) -> CategorySpec:
    """Never raises. An unknown key resolves to the conservative default."""
    if not key:
        return CATEGORIES[DEFAULT_CATEGORY]
    return CATEGORIES.get(str(key).strip().lower(), CATEGORIES[DEFAULT_CATEGORY])


def classify(text: Optional[str], hint: Optional[str] = None) -> str:
    """Map a free text product name onto a taxonomy key.

    Longest alias wins, so "ice cream" beats "cream" and "rice" does not
    swallow "price". Matching is on whole words only.
    """
    if hint:
        hinted = str(hint).strip().lower()
        if hinted in CATEGORIES:
            return hinted
        if hinted in _ALIAS_INDEX:
            return _ALIAS_INDEX[hinted]

    if not text:
        return DEFAULT_CATEGORY

    haystack = " " + "".join(
        c if c.isalnum() or c.isspace() else " " for c in str(text).lower()
    ) + " "
    best_key, best_len = DEFAULT_CATEGORY, 0
    for alias, key in _ALIAS_INDEX.items():
        token = " " + alias + " "
        if token in haystack and len(alias) > best_len:
            best_key, best_len = key, len(alias)
    return best_key


def perishability_rank(key: Optional[str]) -> int:
    order = {"low": 0, "medium": 1, "high": 2, "very_high": 3}
    return order.get(get_category(key).perishability, 1)


def category_options() -> List[dict]:
    """Serialisable taxonomy for the front end dropdowns and help text."""
    return [
        {
            "key": spec.key,
            "label": spec.label,
            "perishability": spec.perishability,
            "default_shelf_life_days": spec.default_shelf_life_days,
            "storage": spec.storage,
            "requires_cold_chain": spec.requires_cold_chain,
            "animal_feed_safe": spec.animal_feed_safe,
            "compostable": spec.compostable,
            "biogas_suitable": spec.biogas_suitable,
            "co2e_per_kg": spec.co2e_per_kg,
        }
        for spec in CATEGORIES.values()
    ]
