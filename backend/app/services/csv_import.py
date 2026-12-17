"""Bulk inventory import.

Real shop exports are messy: headers differ between POS systems, dates come
in four formats, quantities arrive with units attached. The parser is
deliberately forgiving about shape and strict about meaning, and it reports
every rejected row with its line number and the reason, so an import is
never silently partial.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple

from app.services.taxonomy import DEFAULT_CATEGORY, CATEGORIES, classify

MAX_ROWS = 20000
MAX_BYTES = 5 * 1024 * 1024

# Each canonical field and the header spellings seen in the wild.
HEADER_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "item", "item name", "product", "product name", "description",
             "particulars", "item_name", "productname"],
    "quantity": ["quantity", "qty", "stock", "count", "units", "quantity on hand",
                 "closing stock", "qty_on_hand"],
    "unit": ["unit", "uom", "units of measure", "measure"],
    "best_before": ["best_before", "best before", "expiry", "expiry date",
                    "expiry_date", "use by", "use_by", "exp", "exp_date", "bbd"],
    "received_on": ["received_on", "received", "received on", "purchase date",
                    "purchase_date", "grn date", "in_date", "stock date"],
    "category": ["category", "type", "food type", "group", "department", "dept"],
    "unit_price": ["unit_price", "price", "mrp", "selling price", "rate", "sp"],
    "unit_cost": ["unit_cost", "cost", "cost price", "purchase price", "cp"],
    "barcode": ["barcode", "ean", "upc", "gtin", "sku code"],
    "sku": ["sku", "code", "item code", "article", "article code"],
    "unit_weight_kg": ["unit_weight_kg", "weight", "weight kg", "net weight",
                       "weight_kg", "pack weight"],
    "storage_location": ["storage_location", "location", "shelf", "rack", "storage",
                         "aisle"],
    "batch_code": ["batch_code", "batch", "lot", "lot no", "batch no"],
}

_LOOKUP = {
    alias: canonical
    for canonical, aliases in HEADER_ALIASES.items()
    for alias in aliases
}

DATE_FORMATS = [
    "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%d.%m.%Y",
    "%d %b %Y", "%d %B %Y", "%b %d %Y", "%Y/%m/%d", "%d-%b-%Y", "%d-%b-%y",
    "%Y-%m-%d %H:%M:%S", "%d/%m/%y", "%d-%m-%y",
]

REQUIRED = ("name", "quantity", "best_before")


@dataclass
class ParsedRow:
    line: int
    name: str
    quantity: float
    best_before: date
    unit: str = "pcs"
    received_on: Optional[date] = None
    category: str = DEFAULT_CATEGORY
    unit_price: float = 0.0
    unit_cost: float = 0.0
    unit_weight_kg: float = 1.0
    barcode: Optional[str] = None
    sku: Optional[str] = None
    storage_location: Optional[str] = None
    batch_code: Optional[str] = None
    category_was_inferred: bool = False


@dataclass
class RowError:
    line: int
    reason: str
    raw: Dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"line": self.line, "reason": self.reason, "raw": self.raw}


@dataclass
class ImportPreview:
    rows: List[ParsedRow] = field(default_factory=list)
    errors: List[RowError] = field(default_factory=list)
    detected_headers: Dict[str, str] = field(default_factory=dict)
    unmapped_headers: List[str] = field(default_factory=list)
    total_lines: int = 0

    @property
    def ok(self) -> bool:
        return bool(self.rows)

    def as_dict(self, sample: int = 5) -> dict:
        return {
            "total_lines": self.total_lines,
            "valid_rows": len(self.rows),
            "rejected_rows": len(self.errors),
            "detected_headers": self.detected_headers,
            "unmapped_headers": self.unmapped_headers,
            "sample": [
                {
                    "line": r.line, "name": r.name, "quantity": r.quantity,
                    "unit": r.unit, "best_before": r.best_before.isoformat(),
                    "category": r.category,
                    "category_was_inferred": r.category_was_inferred,
                }
                for r in self.rows[:sample]
            ],
            "errors": [e.as_dict() for e in self.errors[:25]],
        }


def _normalise_header(header: str) -> str:
    cleaned = re.sub(r"[^a-z0-9 _]", " ", str(header or "").strip().lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return _LOOKUP.get(cleaned, _LOOKUP.get(cleaned.replace(" ", "_"), ""))


def parse_date(value: Optional[str]) -> Optional[date]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    # Excel serial dates, which appear whenever a sheet is exported carelessly.
    if re.fullmatch(r"\d{5}", text):
        try:
            from datetime import timedelta
            return date(1899, 12, 30) + timedelta(days=int(text))
        except (ValueError, OverflowError):
            return None
    return None


def parse_number(value: Optional[str], default: float = 0.0) -> Optional[float]:
    """Accepts '12', '12.5 kg', 'Rs 1,200', '(3)' and plain junk."""
    if value is None:
        return default
    text = str(value).strip()
    if not text:
        return default
    negative = text.startswith("(") and text.endswith(")")
    match = re.search(r"-?\d[\d,]*\.?\d*", text.replace(" ", ""))
    if not match:
        return None
    try:
        number = float(match.group(0).replace(",", ""))
    except ValueError:
        return None
    return -number if negative else number


def _unit_from(value: Optional[str], fallback: str = "pcs") -> str:
    if not value:
        return fallback
    text = str(value).strip().lower()
    mapping = {
        "kg": "kg", "kgs": "kg", "kilogram": "kg", "kilograms": "kg", "g": "g",
        "gram": "g", "grams": "g", "l": "L", "ltr": "L", "litre": "L",
        "litres": "L", "liter": "L", "ml": "ml", "pcs": "pcs", "pc": "pcs",
        "piece": "pcs", "pieces": "pcs", "nos": "pcs", "no": "pcs",
        "pack": "pack", "packet": "pack", "box": "box", "tray": "tray",
        "loaf": "pcs", "loaves": "pcs", "dozen": "dozen", "crate": "crate",
    }
    return mapping.get(text, text[:16] or fallback)


def parse_csv(content: bytes, today: Optional[date] = None,
              max_rows: int = MAX_ROWS) -> ImportPreview:
    """Parse an uploaded CSV into validated rows plus a rejection report."""
    today = today or date.today()
    preview = ImportPreview()

    if len(content) > MAX_BYTES:
        preview.errors.append(RowError(0, "File is larger than 5 MB."))
        return preview

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = content.decode("latin-1")
        except Exception:
            preview.errors.append(RowError(0, "File is not readable text."))
            return preview

    if not text.strip():
        preview.errors.append(RowError(0, "File is empty."))
        return preview

    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)

    try:
        raw_headers = next(reader)
    except StopIteration:
        preview.errors.append(RowError(0, "File has no header row."))
        return preview

    mapping: Dict[int, str] = {}
    for index, header in enumerate(raw_headers):
        canonical = _normalise_header(header)
        if canonical and canonical not in mapping.values():
            mapping[index] = canonical
            preview.detected_headers[str(header).strip()] = canonical
        else:
            preview.unmapped_headers.append(str(header).strip())

    missing = [field_name for field_name in REQUIRED if field_name not in mapping.values()]
    if missing:
        preview.errors.append(RowError(
            1,
            "Missing required column(s): " + ", ".join(missing)
            + ". Expected something like: name, quantity, best_before.",
        ))
        return preview

    for line_number, raw in enumerate(reader, start=2):
        if line_number - 1 > max_rows:
            preview.errors.append(RowError(
                line_number, f"Stopped after {max_rows} rows."
            ))
            break
        if not any(str(cell).strip() for cell in raw):
            continue

        record = {
            mapping[i]: (raw[i] if i < len(raw) else "")
            for i in mapping if i < len(raw)
        }
        preview.total_lines += 1

        name = str(record.get("name", "")).strip()
        if not name:
            preview.errors.append(RowError(line_number, "No item name.", record))
            continue

        quantity = parse_number(record.get("quantity"), default=None)
        if quantity is None:
            preview.errors.append(RowError(
                line_number, f"Quantity {record.get('quantity')!r} is not a number.", record
            ))
            continue
        if quantity <= 0:
            preview.errors.append(RowError(
                line_number, "Quantity must be greater than zero.", record
            ))
            continue

        best_before = parse_date(record.get("best_before"))
        if best_before is None:
            preview.errors.append(RowError(
                line_number,
                f"Best before date {record.get('best_before')!r} is not a date "
                f"we recognise. Try 2026-11-30 or 30/11/2026.",
                record,
            ))
            continue
        if best_before.year < 2000 or best_before.year > today.year + 25:
            preview.errors.append(RowError(
                line_number, f"Best before date {best_before.isoformat()} looks wrong.",
                record,
            ))
            continue

        given_category = str(record.get("category", "") or "").strip().lower()
        if given_category in CATEGORIES:
            category, inferred = given_category, False
        else:
            category = classify(name, hint=given_category or None)
            inferred = True

        received = parse_date(record.get("received_on")) or today
        if received > best_before:
            preview.errors.append(RowError(
                line_number,
                f"Received on {received.isoformat()} is after the best before date "
                f"{best_before.isoformat()}.",
                record,
            ))
            continue

        preview.rows.append(ParsedRow(
            line=line_number, name=name[:160], quantity=float(quantity),
            best_before=best_before, received_on=received,
            unit=_unit_from(record.get("unit")),
            category=category, category_was_inferred=inferred,
            unit_price=parse_number(record.get("unit_price")) or 0.0,
            unit_cost=parse_number(record.get("unit_cost")) or 0.0,
            unit_weight_kg=parse_number(record.get("unit_weight_kg"), 1.0) or 1.0,
            barcode=(str(record.get("barcode", "")).strip() or None),
            sku=(str(record.get("sku", "")).strip() or None),
            storage_location=(str(record.get("storage_location", "")).strip() or None),
            batch_code=(str(record.get("batch_code", "")).strip() or None),
        ))

    return preview


def template_csv() -> str:
    """The downloadable template shown next to the upload box."""
    return (
        "name,quantity,unit,best_before,category,unit_price,unit_cost,unit_weight_kg\n"
        "Bread loaves,50,pcs,2026-11-14,bakery,60,28,0.4\n"
        "Amul Taaza Milk 1 L,20,L,2026-11-15,dairy,72,58,1.0\n"
        "Paneer 200 g,15,pcs,2026-11-16,dairy,95,70,0.2\n"
        "Tomatoes,25,kg,2026-11-17,fruits_veg,40,22,1.0\n"
    )
