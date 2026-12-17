"""The platform console: the third login.

A business sees its own stock, an NGO sees what it can collect. Neither can
see the network. The administrator signs in without an organisation of their
own and reads across every tenant: who has joined, who is verified, what is
moving today, and whether the rescue rate is holding up.

Every route here is guarded by ``require_admin``, which checks the user's
role rather than their organisation, so a business owner cannot reach these
numbers by guessing the URL.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.base import utcnow
from app.db.session import get_db
from app.models.enums import (
    BatchStatus, ListingStatus, OrgKind, PickupStatus, RiskBand,
)
from app.models.inventory import InventoryBatch, WasteRiskScore
from app.models.organization import Organization, User
from app.models.recovery import ImpactLedgerEntry
from app.models.surplus import ListingMatch, Pickup, SurplusListing

router = APIRouter(prefix="/admin", tags=["admin"],
                   dependencies=[Depends(require_admin)])

LIVE_LISTING_STATUSES = (ListingStatus.PUBLISHED.value, ListingStatus.RESERVED.value)


def _round(value: Optional[float], places: int = 1) -> float:
    return round(float(value or 0.0), places)


# ------------------------------------------------------------------ overview

@router.get("/overview", summary="Platform wide health, in one call")
def platform_overview(db: Session = Depends(get_db),
                      days: int = Query(default=30, ge=1, le=365)) -> Dict:
    today = date.today()
    since = today - timedelta(days=days - 1)

    kinds = dict(
        db.execute(
            select(Organization.kind, func.count(Organization.id))
            .where(Organization.is_active.is_(True))
            .group_by(Organization.kind)
        ).all()
    )

    pending_verification = db.execute(
        select(func.count(Organization.id)).where(
            Organization.is_active.is_(True), Organization.is_verified.is_(False)
        )
    ).scalar_one()

    users_total = db.execute(
        select(func.count(User.id)).where(User.is_active.is_(True))
    ).scalar_one()

    listings_live = db.execute(
        select(func.count(SurplusListing.id)).where(
            SurplusListing.status.in_(LIVE_LISTING_STATUSES)
        )
    ).scalar_one()

    listings_window = db.execute(
        select(func.count(SurplusListing.id)).where(
            func.date(SurplusListing.created_at) >= since
        )
    ).scalar_one()

    pickups_by_status = dict(
        db.execute(
            select(Pickup.status, func.count(Pickup.id)).group_by(Pickup.status)
        ).all()
    )

    completed = int(pickups_by_status.get(PickupStatus.COMPLETED.value, 0))
    missed = int(pickups_by_status.get(PickupStatus.NO_SHOW.value, 0)
                 + pickups_by_status.get(PickupStatus.CANCELLED.value, 0))
    settled = completed + missed
    # The one number that says whether the network is working: of every
    # pickup that reached an outcome, how many actually moved food.
    fulfilment_rate = round(completed / settled, 3) if settled else 0.0

    ledger = db.execute(
        select(
            func.coalesce(func.sum(ImpactLedgerEntry.weight_kg), 0.0),
            func.coalesce(func.sum(ImpactLedgerEntry.meals), 0.0),
            func.coalesce(func.sum(ImpactLedgerEntry.co2e_avoided_kg), 0.0),
            func.coalesce(func.sum(ImpactLedgerEntry.value_inr), 0.0),
        ).where(
            ImpactLedgerEntry.entry_date >= since,
            ImpactLedgerEntry.is_sale.is_(False),
        )
    ).one()

    at_risk = db.execute(
        select(func.count(InventoryBatch.id))
        .join(WasteRiskScore, WasteRiskScore.batch_id == InventoryBatch.id)
        .where(
            InventoryBatch.status == BatchStatus.ACTIVE.value,
            WasteRiskScore.band.in_(
                (RiskBand.HIGH.value, RiskBand.CRITICAL.value)
            ),
        )
    ).scalar_one()

    # Daily rescued weight, zero filled so the chart has no gaps.
    rollup = dict(
        (row[0], (_round(row[1]), _round(row[2])))
        for row in db.execute(
            select(
                ImpactLedgerEntry.entry_date,
                func.coalesce(func.sum(ImpactLedgerEntry.weight_kg), 0.0),
                func.coalesce(func.sum(ImpactLedgerEntry.meals), 0.0),
            )
            .where(
                ImpactLedgerEntry.entry_date >= since,
                ImpactLedgerEntry.is_sale.is_(False),
            )
            .group_by(ImpactLedgerEntry.entry_date)
        ).all()
    )
    trend: List[Dict] = []
    for offset in range(days):
        day = since + timedelta(days=offset)
        key = day if day in rollup else str(day)
        weight, meals = rollup.get(key, (0.0, 0.0))
        trend.append({"date": str(day), "weight_kg": weight, "meals": meals})

    return {
        "generated_at": utcnow().isoformat(),
        "window_days": days,
        "kpis": {
            "businesses": int(kinds.get(OrgKind.BUSINESS.value, 0)),
            "ngos": int(kinds.get(OrgKind.NGO.value, 0)),
            "recovery_partners": int(kinds.get(OrgKind.RECOVERY_PARTNER.value, 0)),
            "organizations": int(sum(kinds.values())),
            "pending_verification": int(pending_verification),
            "users": int(users_total),
            "listings_live": int(listings_live),
            "listings_window": int(listings_window),
            "pickups_completed": completed,
            "pickups_upcoming": int(
                pickups_by_status.get(PickupStatus.SCHEDULED.value, 0)
                + pickups_by_status.get(PickupStatus.IN_TRANSIT.value, 0)
            ),
            "pickups_missed": missed,
            "fulfilment_rate": fulfilment_rate,
            "batches_at_risk": int(at_risk),
            "weight_kg": _round(ledger[0]),
            "meals": int(round(float(ledger[1] or 0.0))),
            "co2e_avoided_kg": _round(ledger[2]),
            "value_inr": _round(ledger[3], 0),
        },
        "pickups_by_status": {
            key: int(value) for key, value in pickups_by_status.items()
        },
        "trend": trend,
    }


# ------------------------------------------------------------- organisations

@router.get("/organizations", summary="Every tenant, with its contribution")
def list_organizations(db: Session = Depends(get_db),
                       kind: Optional[str] = Query(default=None),
                       search: Optional[str] = Query(default=None, max_length=80),
                       days: int = Query(default=30, ge=1, le=365)) -> Dict:
    since = date.today() - timedelta(days=days - 1)

    query = select(Organization)
    if kind:
        query = query.where(Organization.kind == kind)
    if search:
        pattern = "%{}%".format(search.strip().lower())
        query = query.where(func.lower(Organization.name).like(pattern))
    organizations = db.execute(query.order_by(Organization.name)).scalars().all()

    users = dict(
        db.execute(
            select(User.organization_id, func.count(User.id))
            .where(User.organization_id.isnot(None))
            .group_by(User.organization_id)
        ).all()
    )
    listings = dict(
        db.execute(
            select(SurplusListing.organization_id, func.count(SurplusListing.id))
            .group_by(SurplusListing.organization_id)
        ).all()
    )
    donated = dict(
        db.execute(
            select(Pickup.donor_org_id, func.count(Pickup.id))
            .where(Pickup.status == PickupStatus.COMPLETED.value)
            .group_by(Pickup.donor_org_id)
        ).all()
    )
    collected = dict(
        db.execute(
            select(Pickup.recipient_org_id, func.count(Pickup.id))
            .where(Pickup.status == PickupStatus.COMPLETED.value)
            .group_by(Pickup.recipient_org_id)
        ).all()
    )
    meals = dict(
        (row[0], _round(row[1], 0))
        for row in db.execute(
            select(
                ImpactLedgerEntry.organization_id,
                func.coalesce(func.sum(ImpactLedgerEntry.meals), 0.0),
            )
            .where(
                ImpactLedgerEntry.entry_date >= since,
                ImpactLedgerEntry.is_sale.is_(False),
            )
            .group_by(ImpactLedgerEntry.organization_id)
        ).all()
    )

    return {
        "window_days": days,
        "items": [
            {
                "id": org.id,
                "name": org.name,
                "kind": org.kind,
                "subtype": org.subtype,
                "city": org.city,
                "address": org.address,
                "phone": org.phone,
                "contact_email": org.contact_email,
                "is_active": bool(org.is_active),
                "is_verified": bool(org.is_verified),
                "reliability_score": _round(org.reliability_score, 2),
                "daily_capacity_meals": int(org.daily_capacity_meals or 0),
                "users": int(users.get(org.id, 0)),
                "listings": int(listings.get(org.id, 0)),
                "pickups_donated": int(donated.get(org.id, 0)),
                "pickups_collected": int(collected.get(org.id, 0)),
                "meals": int(meals.get(org.id, 0)),
                "joined_on": org.created_at.date().isoformat() if org.created_at else None,
            }
            for org in organizations
        ],
    }


class OrganizationFlags(BaseModel):
    is_verified: Optional[bool] = None
    is_active: Optional[bool] = None


@router.patch("/organizations/{organization_id}",
              summary="Verify, unverify, suspend or restore a tenant")
def update_organization(organization_id: int,
                        payload: OrganizationFlags,
                        db: Session = Depends(get_db)) -> Dict:
    organization = db.get(Organization, organization_id)
    if organization is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No organisation with that id.",
        )
    if payload.is_verified is None and payload.is_active is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Send is_verified, is_active, or both.",
        )
    if payload.is_verified is not None:
        organization.is_verified = payload.is_verified
    if payload.is_active is not None:
        organization.is_active = payload.is_active
    db.commit()
    db.refresh(organization)
    return {
        "id": organization.id,
        "name": organization.name,
        "is_verified": bool(organization.is_verified),
        "is_active": bool(organization.is_active),
    }


# -------------------------------------------------------------------- people

@router.get("/users", summary="Every account on the platform")
def list_users(db: Session = Depends(get_db),
               search: Optional[str] = Query(default=None, max_length=80)) -> Dict:
    query = select(User, Organization).join(
        Organization, Organization.id == User.organization_id, isouter=True
    )
    if search:
        pattern = "%{}%".format(search.strip().lower())
        query = query.where(
            func.lower(User.full_name).like(pattern)
            | func.lower(User.email).like(pattern)
        )
    rows = db.execute(query.order_by(User.full_name)).all()
    return {
        "items": [
            {
                "id": user.id,
                "full_name": user.full_name,
                "email": user.email,
                "role": user.role,
                "is_active": bool(user.is_active),
                "organization_id": user.organization_id,
                "organization_name": org.name if org else None,
                "organization_kind": org.kind if org else None,
                "last_login_at": (
                    user.last_login_at.isoformat() if user.last_login_at else None
                ),
            }
            for user, org in rows
        ],
    }


# ------------------------------------------------------------------ activity

@router.get("/activity", summary="What moved on the platform, newest first")
def recent_activity(db: Session = Depends(get_db),
                    limit: int = Query(default=20, ge=1, le=100)) -> Dict:
    donor = Organization.__table__.alias("donor")
    recipient = Organization.__table__.alias("recipient")

    listing_rows = db.execute(
        select(SurplusListing, Organization.name)
        .join(Organization, Organization.id == SurplusListing.organization_id)
        .order_by(SurplusListing.created_at.desc())
        .limit(limit)
    ).all()

    pickup_rows = db.execute(
        select(Pickup, donor.c.name, recipient.c.name)
        .join(donor, donor.c.id == Pickup.donor_org_id)
        .join(recipient, recipient.c.id == Pickup.recipient_org_id)
        .order_by(Pickup.created_at.desc())
        .limit(limit)
    ).all()

    events: List[Dict] = []
    for listing, org_name in listing_rows:
        events.append({
            "kind": "listing",
            "at": (listing.created_at or datetime.min).isoformat(),
            "title": listing.title,
            "status": listing.status,
            "donor": org_name,
            "recipient": None,
            "quantity": _round(listing.quantity, 2),
            "unit": listing.unit,
        })
    for pickup, donor_name, recipient_name in pickup_rows:
        events.append({
            "kind": "pickup",
            "at": (pickup.created_at or datetime.min).isoformat(),
            "title": pickup.listing.title if pickup.listing else "Pickup",
            "status": pickup.status,
            "donor": donor_name,
            "recipient": recipient_name,
            "quantity": _round(pickup.collected_quantity, 2),
            "unit": pickup.listing.unit if pickup.listing else "",
        })

    events.sort(key=lambda row: row["at"], reverse=True)

    matches_made = db.execute(select(func.count(ListingMatch.id))).scalar_one()
    return {"items": events[:limit], "matches_made": int(matches_made)}
