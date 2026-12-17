"""Turning a quantity and the unit a person typed into kilograms.

People write units the way they speak: "gm", "grams", "Kg", "ltr", "ml".
Weight drives meals, CO2e and matching, so 5 gm must never be read as
5 kg. Mass and volume units convert exactly (a litre of food is taken as a
kilogram). Count units such as pcs have no weight of their own, so they
return None and the caller falls back to the product's unit weight.
"""
from __future__ import annotations

from typing import Optional

# kilograms per one of each unit
_KG_PER_UNIT = {
    "mg": 0.000001,
    "g": 0.001, "gm": 0.001, "gms": 0.001, "gr": 0.001, "gram": 0.001,
    "grams": 0.001, "gramme": 0.001, "grammes": 0.001,
    "kg": 1.0, "kgs": 1.0, "kilo": 1.0, "kilos": 1.0, "kilogram": 1.0,
    "kilograms": 1.0,
    "quintal": 100.0, "quintals": 100.0,
    "tonne": 1000.0, "tonnes": 1000.0, "ton": 1000.0, "tons": 1000.0,
    "ml": 0.001, "millilitre": 0.001, "milliliter": 0.001,
    "millilitres": 0.001, "milliliters": 0.001,
    "l": 1.0, "ltr": 1.0, "ltrs": 1.0, "litre": 1.0, "liter": 1.0,
    "litres": 1.0, "liters": 1.0,
}


def normalise_unit(unit: Optional[str]) -> str:
    return (unit or "").strip().lower().rstrip(".")


def kg_per_unit(unit: Optional[str]) -> Optional[float]:
    """Kilograms in one of this unit, or None for a count unit like pcs."""
    return _KG_PER_UNIT.get(normalise_unit(unit))


def to_kg(quantity: float, unit: Optional[str]) -> Optional[float]:
    factor = kg_per_unit(unit)
    return None if factor is None else float(quantity) * factor
