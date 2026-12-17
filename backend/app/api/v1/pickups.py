"""Booking, confirming and completing collections, plus volunteer routes."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import List, Optional, Sequence

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import (
    Pagination, get_current_organization, get_current_user, require_ngo,
)
from app.core.config import settings
from app.core.i18n import t
from app.db.base import utcnow
from app.db.session import get_db
from app.models.enums import (
    AlertKind, AlertSeverity, ListingStatus, MatchStatus, PickupStatus, RecoveryTier,
)
from app.models.organization import Organization, User
from app.models.recovery import ImpactLedgerEntry
from app.models.surplus import ListingMatch, Pickup, SurplusListing, VolunteerRoute
from app.schemas.common import Message
from app.schemas.surplus import PickupComplete, PickupIn, PickupOut, RouteRequest
from app.services import notifications
from app.services.geo import haversine_km
from app.services.impact import value_of
from app.services.realtime import broadcast
from app.services.routing import RouteStop, plan_route

router = APIRouter(prefix="/pickups", tags=["pickups"])


def _pickup_context(db: Session, pickups: Sequence[Pickup]) -> tuple:
    """Load every organisation and listing the batch needs, in two queries."""
    org_ids, listing_ids = set(), set()
    for pickup in pickups:
        org_ids.add(pickup.donor_org_id)
        org_ids.add(pickup.recipient_org_id)
        listing_ids.add(pickup.listing_id)

    orgs = {}
    if org_ids:
        orgs = {
            row.id: row for row in db.execute(
                select(Organization).where(Organization.id.in_(org_ids))
            ).scalars().all()
        }
    listings = {}
    if listing_ids:
        listings = {
            row.id: row for row in db.execute(
                select(SurplusListing).where(SurplusListing.id.in_(listing_ids))
            ).scalars().all()
        }
    return orgs, listings


def _build_pickup(pickup: Pickup, orgs: dict, listings: dict) -> PickupOut:
    listing = listings.get(pickup.listing_id)
    donor = orgs.get(pickup.donor_org_id)
    recipient = orgs.get(pickup.recipient_org_id)

    out = PickupOut.model_validate(pickup)
    out.listing_title = listing.title if listing else None
    out.pickup_address = listing.pickup_address if listing else None
    out.donor_name = donor.name if donor else None
    out.recipient_name = recipient.name if recipient else None
    if donor and recipient:
        distance = haversine_km(donor.latitude, donor.longitude,
                                recipient.latitude, recipient.longitude)
        out.distance_km = round(distance, 2) if distance is not None else None
    return out


def _pickup_out(db: Session, pickup: Pickup) -> PickupOut:
    orgs, listings = _pickup_context(db, [pickup])
    return _build_pickup(pickup, orgs, listings)


def _pickups_out(db: Session, pickups: Sequence[Pickup]) -> List[PickupOut]:
    orgs, listings = _pickup_context(db, pickups)
    return [_build_pickup(pickup, orgs, listings) for pickup in pickups]


@router.post("", response_model=PickupOut, status_code=status.HTTP_201_CREATED,
             summary="Book a pickup from the live feed")
async def book_pickup(payload: PickupIn, db: Session = Depends(get_db),
                      organization: Organization = Depends(require_ngo),
                      user: User = Depends(get_current_user)):
    listing = db.get(SurplusListing, payload.listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="That listing does not exist.")
    if listing.status != ListingStatus.PUBLISHED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Someone has already booked this one."
                if listing.status == ListingStatus.RESERVED.value
                else f"This listing is {listing.status} and cannot be booked."
            ),
        )
    if listing.pickup_end < datetime.now():
        listing.status = ListingStatus.EXPIRED.value
        db.flush()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="That pickup window has already closed.")
    if listing.requires_cold_chain and not organization.has_cold_storage:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This item needs cold storage, which is not on your profile.",
        )

    start = payload.scheduled_start or listing.pickup_start
    end = payload.scheduled_end or listing.pickup_end
    if end <= start:
        raise HTTPException(status_code=422, detail="The pickup window is inverted.")
    if start < listing.pickup_start or end > listing.pickup_end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Pick a time inside the donor's window, "
                f"{listing.pickup_start:%d %b %H:%M} to {listing.pickup_end:%H:%M}."
            ),
        )

    volunteer_id = payload.volunteer_user_id
    if volunteer_id is not None:
        volunteer = db.get(User, volunteer_id)
        if volunteer is None or volunteer.organization_id != organization.id:
            raise HTTPException(status_code=404, detail="That volunteer is not in your team.")

    pickup = Pickup(
        listing_id=listing.id, donor_org_id=listing.organization_id,
        recipient_org_id=organization.id, volunteer_user_id=volunteer_id,
        scheduled_start=start, scheduled_end=end,
        status=PickupStatus.SCHEDULED.value, notes=payload.notes,
        custody_log=[{"at": utcnow().isoformat(), "event": "booked",
                      "by": user.full_name, "organisation": organization.name}],
    )
    db.add(pickup)
    listing.status = ListingStatus.RESERVED.value

    match = db.execute(
        select(ListingMatch).where(ListingMatch.listing_id == listing.id,
                                   ListingMatch.recipient_org_id == organization.id)
    ).scalar_one_or_none()
    if match is not None:
        match.status = MatchStatus.ACCEPTED.value
        match.responded_at = utcnow()
    db.flush()

    notifications.notify(
        db, organization_id=listing.organization_id,
        kind=AlertKind.PICKUP_CONFIRMED.value, severity=AlertSeverity.INFO.value,
        title=t("alert.pickup.booked", recipient=organization.name,
                title=listing.title),
        body=t("alert.pickup.booked_body", start=f"{start:%d %b, %H:%M}",
               end=f"{end:%H:%M}", address=listing.pickup_address),
        entity_type="pickup", entity_id=pickup.id,
        action_url=f"/pickups?id={pickup.id}",
    )
    donor = db.get(Organization, listing.organization_id)
    notifications.notify(
        db, organization_id=organization.id,
        kind=AlertKind.PICKUP_CONFIRMED.value, severity=AlertSeverity.INFO.value,
        title=t("alert.pickup.confirmed", title=listing.title,
                donor=donor.name if donor else ""),
        body=t("alert.pickup.confirmed_body", start=f"{start:%d %b, %H:%M}",
               end=f"{end:%H:%M}", address=listing.pickup_address),
        entity_type="pickup", entity_id=pickup.id,
        action_url=f"/pickups?id={pickup.id}",
    )
    db.commit()
    db.refresh(pickup)

    await broadcast({"type": "listing.reserved",
                     "listing_id": listing.id, "pickup_id": pickup.id,
                     "recipient": organization.name})
    return _pickup_out(db, pickup)


@router.get("", response_model=List[PickupOut], summary="Pickups you are part of")
def list_pickups(db: Session = Depends(get_db),
                 organization: Organization = Depends(get_current_organization),
                 status_filter: Optional[PickupStatus] = Query(default=None, alias="status"),
                 upcoming_only: bool = Query(default=False),
                 page: Pagination = Depends()):
    query = select(Pickup).where(
        or_(Pickup.donor_org_id == organization.id,
            Pickup.recipient_org_id == organization.id)
    )
    if status_filter is not None:
        query = query.where(Pickup.status == status_filter.value)
    if upcoming_only:
        query = query.where(Pickup.scheduled_end >= datetime.now())
    rows = db.execute(
        query.order_by(Pickup.scheduled_start).limit(page.limit).offset(page.offset)
    ).scalars().all()
    return _pickups_out(db, rows)


@router.post("/{pickup_id}/status", response_model=PickupOut,
             summary="Move a pickup along: in transit, completed or cancelled")
async def update_status(pickup_id: int, new_status: PickupStatus,
                        payload: Optional[PickupComplete] = None,
                        reason: Optional[str] = Query(default=None, max_length=240),
                        db: Session = Depends(get_db),
                        organization: Organization = Depends(get_current_organization),
                        user: User = Depends(get_current_user)):
    pickup = db.get(Pickup, pickup_id)
    if pickup is None or organization.id not in (pickup.donor_org_id,
                                                 pickup.recipient_org_id):
        raise HTTPException(status_code=404, detail="That pickup does not exist.")
    if pickup.status in (PickupStatus.COMPLETED.value, PickupStatus.CANCELLED.value):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This pickup is already {pickup.status} and cannot change.",
        )

    listing = db.get(SurplusListing, pickup.listing_id)
    pickup.status = new_status.value
    log = list(pickup.custody_log or [])
    log.append({"at": utcnow().isoformat(), "event": new_status.value,
                "by": user.full_name, "organisation": organization.name})
    pickup.custody_log = log

    if new_status == PickupStatus.COMPLETED:
        pickup.completed_at = utcnow()
        quantity = (payload.collected_quantity if payload and payload.collected_quantity
                    is not None else (listing.quantity if listing else 0.0))
        weight = (payload.collected_weight_kg if payload and payload.collected_weight_kg
                  is not None else (listing.weight_kg if listing else 0.0))
        pickup.collected_quantity = quantity
        pickup.collected_weight_kg = weight
        if payload and payload.notes:
            pickup.notes = payload.notes
        if listing is not None:
            listing.status = ListingStatus.COLLECTED.value

            impact = value_of(weight, listing.category, tier=RecoveryTier.HUMAN.value)
            for org_id, counterparty in (
                (pickup.donor_org_id, pickup.recipient_org_id),
                (pickup.recipient_org_id, pickup.donor_org_id),
            ):
                db.add(ImpactLedgerEntry(
                    organization_id=org_id, counterparty_org_id=counterparty,
                    entry_date=date.today(), tier=RecoveryTier.HUMAN.value,
                    category=listing.category, weight_kg=impact.weight_kg,
                    meals=impact.meals, co2e_avoided_kg=impact.co2e_avoided_kg,
                    water_litres_saved=impact.water_litres_saved,
                    value_inr=impact.value_inr, source_type="pickup",
                    source_id=pickup.id, created_at=utcnow(),
                ))

        # Reliability is earned, and the matching engine uses it.
        recipient = db.get(Organization, pickup.recipient_org_id)
        if recipient is not None:
            recipient.reliability_score = min(
                1.0, round(recipient.reliability_score * 0.9 + 0.1, 4)
            )

    elif new_status in (PickupStatus.CANCELLED, PickupStatus.NO_SHOW):
        pickup.cancellation_reason = reason
        if listing is not None and listing.status == ListingStatus.RESERVED.value:
            # Put it back on the feed so someone else can take it.
            listing.status = (
                ListingStatus.PUBLISHED.value if listing.pickup_end >= datetime.now()
                else ListingStatus.EXPIRED.value
            )
        if new_status == PickupStatus.NO_SHOW:
            recipient = db.get(Organization, pickup.recipient_org_id)
            if recipient is not None:
                recipient.reliability_score = max(
                    0.1, round(recipient.reliability_score * 0.85, 4)
                )

    db.flush()
    notifications.notify(
        db,
        organization_id=(pickup.donor_org_id if organization.id == pickup.recipient_org_id
                         else pickup.recipient_org_id),
        kind=AlertKind.PICKUP_CONFIRMED.value,
        severity=(AlertSeverity.WARNING.value
                  if new_status in (PickupStatus.CANCELLED, PickupStatus.NO_SHOW)
                  else AlertSeverity.INFO.value),
        title=t("alert.pickup.status",
                status=new_status.value.replace("_", " "),
                title=listing.title if listing else ""),
        body=reason or t("alert.pickup.updated_by", organisation=organization.name),
        entity_type="pickup", entity_id=pickup.id,
    )
    db.commit()
    db.refresh(pickup)
    await broadcast({"type": f"pickup.{new_status.value}", "pickup_id": pickup.id,
                     "listing_id": pickup.listing_id})
    return _pickup_out(db, pickup)


@router.post("/route", summary="Plan the shortest multi stop collection round")
def plan_pickup_route(payload: RouteRequest, db: Session = Depends(get_db),
                      organization: Organization = Depends(require_ngo),
                      persist: bool = Query(default=False)):
    rows = db.execute(
        select(Pickup, SurplusListing, Organization)
        .join(SurplusListing, SurplusListing.id == Pickup.listing_id)
        .join(Organization, Organization.id == Pickup.donor_org_id)
        .where(Pickup.id.in_(payload.pickup_ids),
               Pickup.recipient_org_id == organization.id)
    ).all()
    if not rows:
        raise HTTPException(status_code=404,
                            detail="None of those pickups belong to you.")

    stops = [
        RouteStop(
            ref_id=pickup.id, label=f"{donor.name}: {listing.title}",
            latitude=listing.latitude if listing.latitude is not None else donor.latitude,
            longitude=(listing.longitude if listing.longitude is not None
                       else donor.longitude),
            weight_kg=float(listing.weight_kg or 0.0),
            window_start=pickup.scheduled_start, window_end=pickup.scheduled_end,
        )
        for pickup, listing, donor in rows
    ]

    start_lat = payload.start_latitude if payload.start_latitude is not None else organization.latitude
    start_lon = payload.start_longitude if payload.start_longitude is not None else organization.longitude
    if start_lat is None or start_lon is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Add a location to your organisation, or send a start point.",
        )

    plan = plan_route(
        start_lat, start_lon, stops, start_label=organization.name,
        return_to_start=payload.return_to_start, depart_at=datetime.now(),
        vehicle_capacity_kg=payload.vehicle_capacity_kg,
    )

    if persist:
        db.add(VolunteerRoute(
            organization_id=organization.id,
            volunteer_user_id=payload.volunteer_user_id,
            route_date=date.today(), stops=plan.stops,
            total_distance_km=plan.total_distance_km,
            naive_distance_km=plan.naive_distance_km,
            estimated_minutes=plan.estimated_minutes,
            total_weight_kg=plan.total_weight_kg, algorithm=plan.algorithm,
            created_at=utcnow(),
        ))
        db.flush()
    return plan.as_dict()
