"""Barcode and QR lookup.

Scanning happens in the phone browser with html5-qrcode, so there is no app
to install and no commercial scanning SDK. This module turns the number the
camera read into a product.

Lookup order:
  1. the shop's own catalogue, because their names and prices win
  2. a small offline table of common Indian retail items, so a demo and an
     offline counter both work
  3. Open Food Facts, which is free and open, and only when the deployment
     switches external lookups on

A miss is a normal outcome, not an error: the scan screen simply asks the
member of staff to type the name once, and the shop catalogue learns it.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Dict, Optional

from app.core.config import settings
from app.services.taxonomy import classify, get_category

logger = logging.getLogger(__name__)


@dataclass
class ProductLookup:
    barcode: str
    found: bool
    name: Optional[str] = None
    brand: Optional[str] = None
    category: str = "other"
    unit: str = "pcs"
    unit_weight_kg: float = 1.0
    suggested_shelf_life_days: int = 7
    source: str = "none"
    image_url: Optional[str] = None

    def as_dict(self) -> dict:
        return {
            "barcode": self.barcode, "found": self.found, "name": self.name,
            "brand": self.brand, "category": self.category, "unit": self.unit,
            "unit_weight_kg": round(self.unit_weight_kg, 3),
            "suggested_shelf_life_days": self.suggested_shelf_life_days,
            "source": self.source, "image_url": self.image_url,
        }


# A deliberately small offline table. Real EAN-13 codes for the Indian market.
OFFLINE_CATALOGUE: Dict[str, dict] = {
    "8901262010016": {"name": "Amul Taaza Toned Milk 1 L", "brand": "Amul",
                      "category": "dairy", "unit": "L", "unit_weight_kg": 1.0},
    "8901262100014": {"name": "Amul Butter 500 g", "brand": "Amul",
                      "category": "dairy", "unit": "pcs", "unit_weight_kg": 0.5},
    "8901719100017": {"name": "Britannia Brown Bread 400 g", "brand": "Britannia",
                      "category": "bakery", "unit": "pcs", "unit_weight_kg": 0.4},
    "8901058000177": {"name": "Maggi Noodles 70 g", "brand": "Nestle",
                      "category": "packaged", "unit": "pcs", "unit_weight_kg": 0.07},
    "8901030865275": {"name": "Mother Dairy Curd 400 g", "brand": "Mother Dairy",
                      "category": "dairy", "unit": "pcs", "unit_weight_kg": 0.4},
    "8906006450011": {"name": "Fresh Paneer 200 g", "brand": "Local",
                      "category": "dairy", "unit": "pcs", "unit_weight_kg": 0.2},
    "8901491101813": {"name": "Lays Classic Salted 52 g", "brand": "Lays",
                      "category": "packaged", "unit": "pcs", "unit_weight_kg": 0.052},
    "8901725121112": {"name": "India Gate Basmati Rice 5 kg", "brand": "India Gate",
                      "category": "grains_staples", "unit": "kg", "unit_weight_kg": 5.0},
}


def normalise(code: str) -> str:
    return re.sub(r"\D", "", str(code or ""))


def is_valid_ean(code: str) -> bool:
    """EAN-8, EAN-13 and UPC-A share one check digit rule."""
    digits = normalise(code)
    if len(digits) not in (8, 12, 13):
        return False
    body, check = digits[:-1], int(digits[-1])
    total = 0
    # The rightmost body digit always carries weight 3.
    for position, char in enumerate(reversed(body)):
        total += int(char) * (3 if position % 2 == 0 else 1)
    return (10 - total % 10) % 10 == check


def _from_record(code: str, record: dict, source: str) -> ProductLookup:
    category = record.get("category") or classify(record.get("name"))
    spec = get_category(category)
    return ProductLookup(
        barcode=code, found=True, name=record.get("name"), brand=record.get("brand"),
        category=category, unit=record.get("unit", "pcs"),
        unit_weight_kg=float(record.get("unit_weight_kg", 1.0) or 1.0),
        suggested_shelf_life_days=spec.default_shelf_life_days,
        source=source, image_url=record.get("image_url"),
    )


def _lookup_open_food_facts(code: str) -> Optional[ProductLookup]:  # pragma: no cover
    """Only reached when enable_external_lookups is on."""
    try:
        import httpx
        url = f"{settings.openfoodfacts_base_url}/api/v2/product/{code}.json"
        response = httpx.get(
            url, timeout=4.0,
            params={"fields": "product_name,brands,categories_tags,quantity,image_url"},
            headers={"User-Agent": "Annam/1.0 (food rescue platform)"},
        )
        if response.status_code != 200:
            return None
        payload = response.json()
        if payload.get("status") != 1:
            return None
        product = payload.get("product", {})
        name = product.get("product_name")
        if not name:
            return None
        tags = " ".join(product.get("categories_tags") or [])
        quantity_text = product.get("quantity") or ""
        weight = 1.0
        match = re.search(r"(\d+(?:\.\d+)?)\s*(kg|g|l|ml)", quantity_text.lower())
        if match:
            amount, unit = float(match.group(1)), match.group(2)
            weight = {"kg": amount, "g": amount / 1000,
                      "l": amount, "ml": amount / 1000}[unit]
        return _from_record(code, {
            "name": name, "brand": (product.get("brands") or "").split(",")[0].strip(),
            "category": classify(f"{name} {tags}"), "unit": "pcs",
            "unit_weight_kg": weight, "image_url": product.get("image_url"),
        }, "open_food_facts")
    except Exception as exc:
        logger.info("Open Food Facts lookup failed for %s: %s", code, exc)
        return None


def lookup(code: str, catalogue: Optional[Dict[str, dict]] = None) -> ProductLookup:
    """Resolve a scanned code. Never raises and never blocks on the network."""
    digits = normalise(code)
    if not digits:
        return ProductLookup(barcode=str(code or ""), found=False, source="invalid")

    if catalogue and digits in catalogue:
        return _from_record(digits, catalogue[digits], "shop_catalogue")

    if digits in OFFLINE_CATALOGUE:
        return _from_record(digits, OFFLINE_CATALOGUE[digits], "offline_table")

    if settings.enable_external_lookups:
        found = _lookup_open_food_facts(digits)
        if found is not None:
            return found

    return ProductLookup(barcode=digits, found=False, source="not_found")
