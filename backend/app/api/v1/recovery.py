"""The waste to resource cascade, exposed as an API."""
from __future__ import annotations

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Pagination, get_current_organization, get_current_user
from app.core.config import settings
from app.core.i18n import t
from app.db.base import utcnow
from app.db.session import get_db
from app.models.enums import BatchStatus, OrgKind, RecoveryTier
from app.models.inventory import InventoryBatch, Product
from app.models.organization import Organization, User
from app.models.recovery import ImpactLedgerEntry, RecoveryRecord
from app.schemas.surplus import RecoveryIn
from app.services import recovery as cascade
from app.services.geo import haversine_km
from app.services.taxonomy import get_category

router = APIRouter(prefix="/recovery", tags=["recovery"])


@router.get("/cascade", summary="The ladder, explained for the help panel")
def cascade_reference():
    return {
        "tiers": cascade.cascade_reference(),
        "safety_rules": [
            t("cascade.rule1"), t("cascade.rule2"), t("cascade.rule3"),
        ],
        "animal_blocking_checks": cascade.animal_blocking_checks(),
        "compost_blocking_checks": cascade.compost_blocking_checks(),
    }


@router.post("/assess", summary="Decide the best remaining use for food")
def assess(payload: RecoveryIn, db: Session = Depends(get_db),
           organization: Organization = Depends(get_current_organization),
           user: User = Depends(get_current_user)):
    batch: Optional[InventoryBatch] = None
    product: Optional[Product] = None
    category = payload.category
    weight = payload.weight_kg
    quantity = payload.quantity
    days_past = payload.days_past_expiry

    if payload.batch_id is not None:
        batch = db.get(InventoryBatch, payload.batch_id)
        if batch is None or batch.organization_id != organization.id:
            raise HTTPException(status_code=404, detail="That batch does not exist.")
        product = db.get(Product, batch.product_id)
        category = category or product.category
        quantity = quantity if quantity is not None else batch.quantity
        if quantity > batch.quantity:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Only {batch.quantity:g} {batch.unit} are left in that batch.",
            )
        if weight is None:
            weight = product.weight_kg(quantity)
        days_past = max(days_past, (date.today() - batch.best_before).days)

    decision = cascade.assess(
        category=category or "other", condition=payload.condition.value,
        weight_kg=float(weight or 0.0), days_past_expiry=max(0, days_past),
        safety_checks=payload.safety_checks, kg_per_meal=settings.kg_per_meal,
    )

    partners = _nearby_partners(db, organization, decision.partner_kind)
    response = {
        "decision": decision.as_dict(),
        "suggested_partners": partners,
        "committed": False,
    }

    if payload.commit:
        record = RecoveryRecord(
            organization_id=organization.id,
            batch_id=batch.id if batch else None,
            listing_id=payload.listing_id,
            partner_org_id=payload.partner_org_id,
            tier=decision.tier, condition=payload.condition.value,
            quantity=float(quantity or 0.0), weight_kg=float(weight or 0.0),
            reason=decision.reason, rejected_tiers=decision.rejected_tiers,
            safety_checks=decision.safety_checks,
            assessed_by_user_id=user.id, compost_kg=decision.compost_kg,
            biogas_m3=decision.biogas_m3, energy_kwh=decision.energy_kwh,
            co2e_avoided_kg=decision.co2e_avoided_kg, recorded_on=date.today(),
        )
        db.add(record)

        db.add(ImpactLedgerEntry(
            organization_id=organization.id,
            counterparty_org_id=payload.partner_org_id,
            entry_date=date.today(), tier=decision.tier,
            category=category or "other", weight_kg=float(weight or 0.0),
            meals=decision.meals, co2e_avoided_kg=decision.co2e_avoided_kg,
            water_litres_saved=0.0, value_inr=0.0,
            source_type="recovery", source_id=batch.id if batch else None,
            created_at=utcnow(),
        ))

        if batch is not None and quantity:
            batch.quantity = max(0.0, batch.quantity - float(quantity))
            if batch.quantity <= 0:
                batch.status = (
                    BatchStatus.DISCARDED.value
                    if decision.tier == RecoveryTier.LANDFILL.value
                    else BatchStatus.RECOVERED.value
                )
        db.flush()
        response["committed"] = True
        response["record_id"] = record.id

    return response


def _nearby_partners(db: Session, organization: Organization,
                     partner_kind: Optional[str], limit: int = 5) -> List[dict]:
    if partner_kind is None:
        return []
    wanted_kind = (OrgKind.NGO.value if partner_kind == "ngo"
                   else OrgKind.RECOVERY_PARTNER.value)
    rows = db.execute(
        select(Organization).where(Organization.kind == wanted_kind,
                                   Organization.is_active.is_(True))
    ).scalars().all()

    partners = []
    for org in rows:
        if partner_kind != "ngo" and org.subtype and org.subtype != partner_kind:
            continue
        distance = haversine_km(organization.latitude, organization.longitude,
                                org.latitude, org.longitude)
        partners.append({
            "organization_id": org.id, "name": org.name, "subtype": org.subtype,
            "distance_km": round(distance, 2) if distance is not None else None,
            "phone": org.phone, "address": org.address,
        })
    partners.sort(key=lambda p: p["distance_km"] if p["distance_km"] is not None else 9e9)
    return partners[:limit]


@router.get("/records", summary="What was recovered, and down which route")
def list_records(db: Session = Depends(get_db),
                 organization: Organization = Depends(get_current_organization),
                 tier: Optional[RecoveryTier] = Query(default=None),
                 page: Pagination = Depends()):
    query = select(RecoveryRecord).where(
        RecoveryRecord.organization_id == organization.id
    )
    if tier is not None:
        query = query.where(RecoveryRecord.tier == tier.value)
    rows = db.execute(
        query.order_by(RecoveryRecord.recorded_on.desc(), RecoveryRecord.id.desc())
        .limit(page.limit).offset(page.offset)
    ).scalars().all()
    return {
        "records": [
            {
                "id": r.id, "tier": r.tier, "condition": r.condition,
                "quantity": r.quantity, "weight_kg": r.weight_kg,
                "reason": r.reason, "compost_kg": r.compost_kg,
                "biogas_m3": r.biogas_m3, "energy_kwh": r.energy_kwh,
                "co2e_avoided_kg": r.co2e_avoided_kg,
                "recorded_on": r.recorded_on.isoformat(),
                "partner_org_id": r.partner_org_id,
            }
            for r in rows
        ]
    }


@router.get("/partners", summary="Nearby shelters, compost yards and biogas plants")
def partners(db: Session = Depends(get_db),
             organization: Organization = Depends(get_current_organization),
             kind: Optional[str] = Query(
                 default=None,
                 description="animal_shelter, compost_yard or biogas_plant",
             )):
    kinds = [kind] if kind else ["animal_shelter", "compost_yard", "biogas_plant"]
    return {k: _nearby_partners(db, organization, k, limit=10) for k in kinds}
