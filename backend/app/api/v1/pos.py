"""POS integration over REST.

A till, billing app or POS system talks to Annam with an API key in the
`X-API-Key` header, never with a person's password. A business owner creates
and revokes keys from their own session.

* `POST /pos/stock` books deliveries in as batches, creating products the
  first time a SKU or barcode is seen.
* `POST /pos/sales` records what was sold, feeds the forecast, and takes the
  sold quantity off the shelf oldest best before first, so stock levels and
  expiry alerts stay true in real time.

Each call may carry a `receipt_id`. A receipt already seen is acknowledged
and skipped, so a POS that retries after a timeout never counts a sale twice.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_business
from app.api.v1.inventory import _resolve_product
from app.db.base import utcnow
from app.db.session import get_db
from app.models.enums import BatchStatus, InventorySource, OrgKind
from app.models.inventory import InventoryBatch, Product, SalesRecord
from app.models.organization import Organization, User
from app.models.pos import PosApiKey, PosReceipt
from app.schemas.inventory import ProductIn
from app.services import engine

router = APIRouter(prefix="/pos", tags=["pos"])

KEY_PREFIX = "annam_pos_"
MAX_ROWS = 2000


# ------------------------------------------------------------------ schemas

class PosKeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=80,
                      description="Where the key lives, for example 'Front counter till'")


class PosKeyOut(BaseModel):
    id: int
    name: str
    prefix: str
    is_active: bool
    created_at: Optional[datetime] = None
    last_used_at: Optional[datetime] = None


class PosKeyCreated(PosKeyOut):
    api_key: str = Field(description="Shown once. Store it in the POS now.")


class ItemRef(BaseModel):
    """How a POS names an item: its SKU, its barcode, or failing both, its name."""

    sku: Optional[str] = Field(default=None, max_length=64)
    barcode: Optional[str] = Field(default=None, max_length=32)
    name: Optional[str] = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def _needs_a_reference(self):
        if not (self.sku or self.barcode or self.name):
            raise ValueError("Give at least one of sku, barcode or name.")
        return self


class PosSaleLine(ItemRef):
    quantity: float = Field(gt=0, le=1_000_000)
    revenue: float = Field(default=0.0, ge=0)


class PosSalesIn(BaseModel):
    receipt_id: Optional[str] = Field(default=None, max_length=64)
    sold_on: Optional[date] = None
    lines: List[PosSaleLine] = Field(min_length=1)


class PosStockLine(ItemRef):
    quantity: float = Field(gt=0, le=1_000_000)
    best_before: date
    category: Optional[str] = Field(default=None, max_length=48)
    unit: str = Field(default="pcs", max_length=16)
    unit_price: float = Field(default=0.0, ge=0)
    batch_code: Optional[str] = Field(default=None, max_length=48)


class PosStockIn(BaseModel):
    receipt_id: Optional[str] = Field(default=None, max_length=64)
    received_on: Optional[date] = None
    lines: List[PosStockLine] = Field(min_length=1)


# ---------------------------------------------------------------- key auth

def _hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def get_pos_organization(
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> Organization:
    invalid = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Missing or invalid POS API key.")
    if not x_api_key or not x_api_key.startswith(KEY_PREFIX):
        raise invalid
    prefix = x_api_key[len(KEY_PREFIX):len(KEY_PREFIX) + 8]
    key = db.execute(select(PosApiKey).where(PosApiKey.prefix == prefix)).scalar_one_or_none()
    if key is None or not key.is_active or not hmac.compare_digest(key.key_hash,
                                                                   _hash(x_api_key)):
        raise invalid
    organization = db.get(Organization, key.organization_id)
    if (organization is None or not organization.is_active
            or organization.kind != OrgKind.BUSINESS.value):
        raise invalid
    key.last_used_at = utcnow()
    return organization


def _claim_receipt(db: Session, organization: Organization,
                   receipt_id: Optional[str]) -> bool:
    """True when this receipt is new. False when the POS already sent it."""
    if not receipt_id:
        return True
    try:
        with db.begin_nested():
            db.add(PosReceipt(organization_id=organization.id, receipt_id=receipt_id,
                              received_at=utcnow()))
            db.flush()
    except IntegrityError:
        return False
    return True


def _find_product(db: Session, organization: Organization,
                  ref: ItemRef) -> Optional[Product]:
    clauses = []
    if ref.sku:
        clauses.append(Product.sku == ref.sku)
    if ref.barcode:
        clauses.append(Product.barcode == ref.barcode)
    if ref.name:
        clauses.append(func.lower(Product.name) == ref.name.strip().lower())
    return db.execute(
        select(Product).where(Product.organization_id == organization.id, or_(*clauses))
        .order_by(Product.id)
    ).scalars().first()


# ------------------------------------------------------------ key management

def _key_out(key: PosApiKey) -> dict:
    return {"id": key.id, "name": key.name, "prefix": key.prefix,
            "is_active": key.is_active, "created_at": key.created_at,
            "last_used_at": key.last_used_at}


@router.post("/keys", response_model=PosKeyCreated, status_code=status.HTTP_201_CREATED,
             summary="Create an API key for a till or POS system")
def create_key(payload: PosKeyIn, db: Session = Depends(get_db),
               user: User = Depends(get_current_user),
               organization: Organization = Depends(require_business)):
    prefix = secrets.token_hex(4)
    api_key = f"{KEY_PREFIX}{prefix}{secrets.token_urlsafe(32)}"
    key = PosApiKey(organization_id=organization.id, created_by_user_id=user.id,
                    name=payload.name.strip(), prefix=prefix, key_hash=_hash(api_key))
    db.add(key)
    db.flush()
    return {**_key_out(key), "api_key": api_key}


@router.get("/keys", response_model=List[PosKeyOut], summary="This business's POS keys")
def list_keys(db: Session = Depends(get_db),
              organization: Organization = Depends(require_business)):
    keys = db.execute(
        select(PosApiKey).where(PosApiKey.organization_id == organization.id)
        .order_by(PosApiKey.id.desc())
    ).scalars().all()
    return [_key_out(k) for k in keys]


@router.delete("/keys/{key_id}", response_model=PosKeyOut, summary="Revoke a POS key")
def revoke_key(key_id: int, db: Session = Depends(get_db),
               organization: Organization = Depends(require_business)):
    key = db.get(PosApiKey, key_id)
    if key is None or key.organization_id != organization.id:
        raise HTTPException(status_code=404, detail="That key does not exist.")
    key.is_active = False
    key.revoked_at = utcnow()
    return _key_out(key)


# ------------------------------------------------------------- POS endpoints

@router.post("/stock", status_code=status.HTTP_201_CREATED,
             summary="Book a delivery in from a POS (X-API-Key)")
def pos_stock(payload: PosStockIn, db: Session = Depends(get_db),
              organization: Organization = Depends(get_pos_organization)):
    if len(payload.lines) > MAX_ROWS:
        raise HTTPException(status_code=413, detail=f"Send at most {MAX_ROWS} lines at a time.")
    if not _claim_receipt(db, organization, payload.receipt_id):
        return {"duplicate": True, "receipt_id": payload.receipt_id, "batches": []}

    received_on = payload.received_on or date.today()
    batches = []
    for line in payload.lines:
        if line.best_before < received_on:
            raise HTTPException(
                status_code=422,
                detail=f"{line.name or line.sku or line.barcode}: best before is before "
                       f"the day it was received.")
        product = _find_product(db, organization, line)
        if product is None:
            product = _resolve_product(db, organization, ProductIn(
                name=(line.name or line.sku or line.barcode).strip(),
                category=line.category, sku=line.sku, barcode=line.barcode,
                unit=line.unit, unit_price=line.unit_price,
            ))
        batch = InventoryBatch(
            organization_id=organization.id, product_id=product.id,
            quantity=line.quantity, initial_quantity=line.quantity,
            unit=line.unit or product.unit, received_on=received_on,
            best_before=line.best_before, batch_code=line.batch_code,
            source=InventorySource.POS.value, status=BatchStatus.ACTIVE.value,
        )
        db.add(batch)
        db.flush()
        assessment = engine.score_batch_row(db, batch, product, persist=True)
        batches.append({"batch_id": batch.id, "product_id": product.id,
                        "product": product.name, "quantity": batch.quantity,
                        "best_before": batch.best_before.isoformat(),
                        "risk_score": assessment.score, "risk_band": assessment.band})
    alerts = engine.raise_expiry_alerts(db, organization.id)
    return {"duplicate": False, "receipt_id": payload.receipt_id,
            "batches": batches, "expiry_alerts": len(alerts)}


@router.post("/sales", status_code=status.HTTP_201_CREATED,
             summary="Record sales from a POS and draw down stock (X-API-Key)")
def pos_sales(payload: PosSalesIn, db: Session = Depends(get_db),
              organization: Organization = Depends(get_pos_organization)):
    if len(payload.lines) > MAX_ROWS:
        raise HTTPException(status_code=413, detail=f"Send at most {MAX_ROWS} lines at a time.")
    if not _claim_receipt(db, organization, payload.receipt_id):
        return {"duplicate": True, "receipt_id": payload.receipt_id, "lines": []}

    sold_on = payload.sold_on or date.today()
    results = []
    for line in payload.lines:
        product = _find_product(db, organization, line)
        if product is None:
            results.append({"reference": line.sku or line.barcode or line.name,
                            "status": "unknown_item"})
            continue

        record = db.execute(
            select(SalesRecord).where(SalesRecord.product_id == product.id,
                                      SalesRecord.record_date == sold_on)
        ).scalar_one_or_none()
        if record is None:
            record = SalesRecord(organization_id=organization.id, product_id=product.id,
                                 record_date=sold_on, quantity_sold=0.0, revenue=0.0)
            db.add(record)
        record.quantity_sold = (record.quantity_sold or 0.0) + line.quantity
        record.revenue = (record.revenue or 0.0) + line.revenue

        # Oldest best before first, the way a shelf is meant to be worked.
        remaining = line.quantity
        batches = db.execute(
            select(InventoryBatch).where(
                InventoryBatch.organization_id == organization.id,
                InventoryBatch.product_id == product.id,
                InventoryBatch.status == BatchStatus.ACTIVE.value,
                InventoryBatch.quantity > 0)
            .order_by(InventoryBatch.best_before, InventoryBatch.id)
        ).scalars().all()
        for batch in batches:
            if remaining <= 0:
                break
            taken = min(batch.quantity, remaining)
            batch.quantity = round(batch.quantity - taken, 6)
            remaining = round(remaining - taken, 6)
            if batch.quantity <= 0:
                batch.quantity = 0.0
                batch.status = BatchStatus.SOLD.value
        db.flush()
        results.append({
            "reference": line.sku or line.barcode or line.name,
            "product_id": product.id, "product": product.name, "status": "recorded",
            "quantity": line.quantity,
            "unmatched_quantity": remaining if remaining > 0 else 0.0,
            "stock_left": sum(b.quantity for b in batches),
        })
    return {"duplicate": False, "receipt_id": payload.receipt_id,
            "sold_on": sold_on.isoformat(), "lines": results}
