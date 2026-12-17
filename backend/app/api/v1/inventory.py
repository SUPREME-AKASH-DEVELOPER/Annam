"""Inventory: catalogue, batches, bulk upload, scanning and the models."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from fastapi import (
    APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
)
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import Pagination, get_current_user, require_business
from app.db.base import utcnow
from app.db.session import get_db
from app.models.enums import BatchStatus, InventorySource
from app.models.inventory import InventoryBatch, Product, SalesRecord
from app.models.organization import Organization, User
from app.schemas.common import Message
from app.schemas.inventory import (
    BatchIn, BatchOut, BatchUpdate, ForecastQuery, ProductIn, ProductOut, RiskOut,
    SalesRecordIn, ScanRequest,
)
from app.services import barcode as barcode_service
from app.services import csv_import, engine
from app.services.taxonomy import category_options, classify, get_category

router = APIRouter(prefix="/inventory", tags=["inventory"])


# ---------------------------------------------------------------- taxonomy

@router.get("/taxonomy", summary="The food taxonomy behind every risk score")
def taxonomy():
    return {"categories": category_options()}


# ---------------------------------------------------------------- catalogue

def _resolve_product(db: Session, organization: Organization,
                     payload: ProductIn) -> Product:
    """Find a product by name for this tenant, or create it."""
    name = payload.name.strip()
    existing = db.execute(
        select(Product).where(Product.organization_id == organization.id,
                              func.lower(Product.name) == name.lower())
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    category = payload.category if payload.category in dict(
        (c["key"], c) for c in category_options()
    ) else classify(name, hint=payload.category)
    spec = get_category(category)
    product = Product(
        organization_id=organization.id, name=name, category=category,
        sku=payload.sku, barcode=payload.barcode, unit=payload.unit,
        unit_weight_kg=payload.unit_weight_kg,
        shelf_life_days=(payload.shelf_life_days
                         if payload.shelf_life_days is not None
                         else spec.default_shelf_life_days),
        storage=payload.storage or spec.storage,
        unit_cost=payload.unit_cost, unit_price=payload.unit_price,
    )
    db.add(product)
    db.flush()
    return product


@router.get("/products", response_model=List[ProductOut])
def list_products(db: Session = Depends(get_db),
                  organization: Organization = Depends(require_business),
                  search: Optional[str] = Query(default=None, max_length=80),
                  category: Optional[str] = Query(default=None, max_length=48),
                  page: Pagination = Depends()):
    query = select(Product).where(Product.organization_id == organization.id)
    if search:
        query = query.where(Product.name.ilike(f"%{search.strip()}%"))
    if category:
        query = query.where(Product.category == category)
    rows = db.execute(
        query.order_by(Product.name).limit(page.limit).offset(page.offset)
    ).scalars().all()
    return [ProductOut.model_validate(r) for r in rows]


@router.post("/products", response_model=ProductOut,
             status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductIn, db: Session = Depends(get_db),
                   organization: Organization = Depends(require_business)):
    return ProductOut.model_validate(_resolve_product(db, organization, payload))


# ------------------------------------------------------------------ batches

def _batch_out(batch: InventoryBatch, product: Product,
               risk: Optional[Dict[str, Any]] = None,
               today: Optional[date] = None) -> BatchOut:
    today = today or date.today()
    return BatchOut(
        id=batch.id, product_id=product.id, product_name=product.name,
        category=product.category, quantity=batch.quantity,
        initial_quantity=batch.initial_quantity, unit=batch.unit,
        received_on=batch.received_on, best_before=batch.best_before,
        days_to_expiry=(batch.best_before - today).days,
        storage_location=batch.storage_location, batch_code=batch.batch_code,
        source=batch.source, status=batch.status,
        weight_kg=round(product.weight_kg(batch.quantity), 3),
        unit_price=product.unit_price,
        risk=RiskOut(**risk) if risk else None,
    )


@router.get("/batches", response_model=List[BatchOut],
            summary="Stock on hand, newest expiry first, with live risk scores")
def list_batches(db: Session = Depends(get_db),
                 organization: Organization = Depends(require_business),
                 status_filter: Optional[BatchStatus] = Query(default=None, alias="status"),
                 expiring_within_days: Optional[int] = Query(default=None, ge=0, le=365),
                 search: Optional[str] = Query(default=None, max_length=80),
                 include_risk: bool = Query(default=True),
                 page: Pagination = Depends()):
    query = (
        select(InventoryBatch, Product)
        .join(Product, Product.id == InventoryBatch.product_id)
        .where(InventoryBatch.organization_id == organization.id)
    )
    if status_filter is not None:
        query = query.where(InventoryBatch.status == status_filter.value)
    else:
        query = query.where(InventoryBatch.status == BatchStatus.ACTIVE.value)
    if expiring_within_days is not None:
        query = query.where(
            InventoryBatch.best_before <= date.today() + timedelta(days=expiring_within_days)
        )
    if search:
        query = query.where(Product.name.ilike(f"%{search.strip()}%"))

    rows = db.execute(
        query.order_by(InventoryBatch.best_before)
        .limit(page.limit).offset(page.offset)
    ).all()

    scores = engine.latest_scores(db, organization.id) if include_risk else {}
    output = []
    for batch, product in rows:
        score = scores.get(batch.id)
        risk = None
        if score is not None:
            risk = {
                "score": score.score, "band": score.band,
                "days_to_expiry": score.days_to_expiry,
                "projected_surplus": score.projected_surplus,
                "forecast_demand": score.forecast_demand,
                "explanation": engine.explain_score(score, product.category),
                "recommended_action": (score.components or {}).get(
                    "recommended_action", "monitor"
                ) if isinstance(score.components, dict) else "monitor",
                "components": {
                    k: v for k, v in (score.components or {}).items()
                    if isinstance(v, (int, float))
                },
            }
        output.append(_batch_out(batch, product, risk))
    return output


@router.post("/batches", response_model=BatchOut, status_code=status.HTTP_201_CREATED)
def create_batch(payload: BatchIn, db: Session = Depends(get_db),
                 organization: Organization = Depends(require_business)):
    if payload.product_id is not None:
        product = db.get(Product, payload.product_id)
        if product is None or product.organization_id != organization.id:
            raise HTTPException(status_code=404, detail="That product does not exist.")
    else:
        product = _resolve_product(db, organization, payload.product)

    batch = InventoryBatch(
        organization_id=organization.id, product_id=product.id,
        quantity=payload.quantity, initial_quantity=payload.quantity,
        unit=payload.unit or product.unit,
        received_on=payload.received_on or date.today(),
        best_before=payload.best_before,
        storage_location=payload.storage_location, batch_code=payload.batch_code,
        source=payload.source.value, status=BatchStatus.ACTIVE.value,
    )
    db.add(batch)
    db.flush()

    assessment = engine.score_batch_row(db, batch, product, persist=True)
    return _batch_out(batch, product, assessment.as_dict())


@router.get("/batches/{batch_id}", response_model=BatchOut)
def get_batch(batch_id: int, db: Session = Depends(get_db),
              organization: Organization = Depends(require_business)):
    batch = db.get(InventoryBatch, batch_id)
    if batch is None or batch.organization_id != organization.id:
        raise HTTPException(status_code=404, detail="That batch does not exist.")
    product = db.get(Product, batch.product_id)
    assessment = engine.score_batch_row(db, batch, product, persist=False)
    return _batch_out(batch, product, assessment.as_dict())


@router.patch("/batches/{batch_id}", response_model=BatchOut)
def update_batch(batch_id: int, payload: BatchUpdate, db: Session = Depends(get_db),
                 organization: Organization = Depends(require_business)):
    batch = db.get(InventoryBatch, batch_id)
    if batch is None or batch.organization_id != organization.id:
        raise HTTPException(status_code=404, detail="That batch does not exist.")
    if payload.quantity is not None:
        batch.quantity = payload.quantity
    if payload.best_before is not None:
        batch.best_before = payload.best_before
    if payload.storage_location is not None:
        batch.storage_location = payload.storage_location
    if payload.status is not None:
        batch.status = payload.status.value
    db.flush()
    product = db.get(Product, batch.product_id)
    assessment = engine.score_batch_row(db, batch, product, persist=False)
    return _batch_out(batch, product, assessment.as_dict())


@router.delete("/batches/{batch_id}", response_model=Message)
def delete_batch(batch_id: int, db: Session = Depends(get_db),
                 organization: Organization = Depends(require_business)):
    batch = db.get(InventoryBatch, batch_id)
    if batch is None or batch.organization_id != organization.id:
        raise HTTPException(status_code=404, detail="That batch does not exist.")
    db.delete(batch)
    return Message(detail="Batch removed.")


# ----------------------------------------------------------------- bulk CSV

@router.get("/csv-template", summary="Download a CSV template")
def csv_template():
    return Response(
        content=csv_import.template_csv(), media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="annam-inventory-template.csv"'},
    )


@router.post("/csv/preview", summary="Check a CSV before importing anything")
async def preview_csv(file: UploadFile = File(...),
                      organization: Organization = Depends(require_business)):
    content = await file.read()
    preview = csv_import.parse_csv(content)
    return preview.as_dict(sample=10)


@router.post("/csv/import", status_code=status.HTTP_201_CREATED,
             summary="Import a CSV of stock")
async def import_csv(file: UploadFile = File(...),
                     db: Session = Depends(get_db),
                     organization: Organization = Depends(require_business)):
    content = await file.read()
    preview = csv_import.parse_csv(content)
    if not preview.rows:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": "Nothing in that file could be imported.",
                "report": preview.as_dict(),
            },
        )

    created_products = 0
    created_batches = 0
    for row in preview.rows:
        product = db.execute(
            select(Product).where(Product.organization_id == organization.id,
                                  func.lower(Product.name) == row.name.lower())
        ).scalar_one_or_none()
        if product is None:
            spec = get_category(row.category)
            product = Product(
                organization_id=organization.id, name=row.name, category=row.category,
                sku=row.sku, barcode=row.barcode, unit=row.unit,
                unit_weight_kg=row.unit_weight_kg,
                shelf_life_days=spec.default_shelf_life_days, storage=spec.storage,
                unit_cost=row.unit_cost, unit_price=row.unit_price,
            )
            db.add(product)
            db.flush()
            created_products += 1
        else:
            if row.unit_price and not product.unit_price:
                product.unit_price = row.unit_price
            if row.unit_cost and not product.unit_cost:
                product.unit_cost = row.unit_cost

        db.add(InventoryBatch(
            organization_id=organization.id, product_id=product.id,
            quantity=row.quantity, initial_quantity=row.quantity, unit=row.unit,
            received_on=row.received_on or date.today(), best_before=row.best_before,
            storage_location=row.storage_location, batch_code=row.batch_code,
            source=InventorySource.CSV.value, status=BatchStatus.ACTIVE.value,
        ))
        created_batches += 1
    db.flush()

    report = preview.as_dict()
    report.update({
        "imported_batches": created_batches,
        "new_products": created_products,
    })
    return report


# -------------------------------------------------------------------- scan

@router.post("/scan", summary="Resolve a scanned barcode into a product")
def scan(payload: ScanRequest, db: Session = Depends(get_db),
         organization: Organization = Depends(require_business)):
    digits = barcode_service.normalise(payload.barcode)
    own = db.execute(
        select(Product).where(Product.organization_id == organization.id,
                              Product.barcode == digits)
    ).scalar_one_or_none()

    catalogue = None
    if own is not None:
        catalogue = {digits: {
            "name": own.name, "brand": None, "category": own.category,
            "unit": own.unit, "unit_weight_kg": own.unit_weight_kg,
        }}

    result = barcode_service.lookup(payload.barcode, catalogue=catalogue)
    body = result.as_dict()
    body["valid_checksum"] = barcode_service.is_valid_ean(payload.barcode)
    body["existing_product_id"] = own.id if own else None
    if result.found:
        spec = get_category(result.category)
        body["suggested_best_before"] = (
            date.today() + timedelta(days=spec.default_shelf_life_days)
        ).isoformat()
    return body


# ------------------------------------------------------------ sales history

@router.post("/sales", status_code=status.HTTP_201_CREATED,
             summary="Record a day of sales, the signal the forecast learns from")
def record_sales(rows: List[SalesRecordIn], db: Session = Depends(get_db),
                 organization: Organization = Depends(require_business)):
    if len(rows) > 2000:
        raise HTTPException(status_code=413, detail="Send at most 2000 rows at a time.")
    written = 0
    for row in rows:
        product = db.get(Product, row.product_id)
        if product is None or product.organization_id != organization.id:
            continue
        record = db.execute(
            select(SalesRecord).where(SalesRecord.product_id == row.product_id,
                                      SalesRecord.record_date == row.record_date)
        ).scalar_one_or_none()
        if record is None:
            record = SalesRecord(organization_id=organization.id,
                                 product_id=row.product_id,
                                 record_date=row.record_date)
            db.add(record)
        record.quantity_sold = row.quantity_sold
        record.quantity_wasted = row.quantity_wasted
        record.quantity_donated = row.quantity_donated
        record.revenue = row.revenue
        written += 1
    db.flush()
    return {"written": written}


# ------------------------------------------------------------------- models

@router.get("/products/{product_id}/forecast",
            summary="Demand forecast with its backtest error")
def product_forecast(product_id: int, horizon: int = Query(default=7, ge=1, le=60),
                     backend: Optional[str] = Query(default=None),
                     db: Session = Depends(get_db),
                     organization: Organization = Depends(require_business)):
    product = db.get(Product, product_id)
    if product is None or product.organization_id != organization.id:
        raise HTTPException(status_code=404, detail="That product does not exist.")
    result = engine.forecast_for_product(
        db, product, horizon=horizon, persist=True, backend=backend
    )
    history = engine.sales_history(db, product.id, lookback_days=60)
    return {
        "product_id": product.id, "product_name": product.name,
        "unit": product.unit,
        "history": [{"date": d.isoformat(), "quantity": q} for d, q in history[-60:]],
        "forecast": result.as_dict(),
    }


@router.post("/score", summary="Score every active batch now")
def score_now(db: Session = Depends(get_db),
              organization: Organization = Depends(require_business)):
    results = engine.score_organization(db, organization.id, persist=True)
    return {
        "scored": len(results),
        "items": [
            {
                "batch_id": batch.id, "product": product.name,
                "unit": batch.unit, "quantity": batch.quantity,
                "best_before": batch.best_before.isoformat(),
                **assessment.as_dict(),
            }
            for batch, product, assessment in results
        ],
    }


@router.get("/reorder", summary="How much to buy next, and why")
def reorder_plan(db: Session = Depends(get_db),
                 organization: Organization = Depends(require_business),
                 persist: bool = Query(default=False)):
    return {"recommendations": engine.build_reorder_plan(db, organization.id, persist)}


@router.get("/batches/{batch_id}/discount",
            summary="Markdown that beats both full price and the bin")
def batch_discount(batch_id: int, db: Session = Depends(get_db),
                   organization: Organization = Depends(require_business)):
    batch = db.get(InventoryBatch, batch_id)
    if batch is None or batch.organization_id != organization.id:
        raise HTTPException(status_code=404, detail="That batch does not exist.")
    product = db.get(Product, batch.product_id)
    assessment = engine.score_batch_row(db, batch, product, persist=False)
    result = engine.suggest_markdown(db, batch, product, assessment, persist=True)
    return {"batch_id": batch.id, "product": product.name,
            "risk": assessment.as_dict(), "discount": result.as_dict()}
