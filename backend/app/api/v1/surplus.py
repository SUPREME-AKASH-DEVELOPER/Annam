"""The redistribution marketplace: listings, matches and the live feed."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Sequence

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    Pagination, get_current_organization, get_current_user, require_business,
    require_ngo,
)
from app.core.config import settings
from app.db.base import utcnow
from app.db.session import get_db
from app.models.enums import (
    AlertKind, BatchStatus, ListingStatus, MatchStatus, OrgKind, PickupStatus,
)
from app.models.inventory import InventoryBatch, Product
from app.models.organization import Organization, User
from app.models.surplus import ListingMatch, Pickup, SurplusListing
from app.schemas.common import Message
from app.schemas.surplus import ListingIn, ListingOut, MatchOut
from app.services import engine
from app.services.geo import bounding_box, haversine_km
from app.services.taxonomy import get_category
from app.services.units import to_kg
from app.services.realtime import broadcast


def _pickup_address(payload: ListingIn, organization: Organization) -> str:
    """The typed address, or the shop's own when the field was left blank."""
    typed = (payload.pickup_address or "").strip()
    if typed:
        return typed
    own = ", ".join(part for part in (organization.address, organization.city) if part)
    return own or organization.name


def _refuse_past_date(payload: ListingIn) -> None:
    """Food past its best before date never goes to a kitchen that feeds people.

    It belongs in the recovery cascade (animals, compost, biogas), so the
    listing is refused with a message that says where to send it instead.
    """
    if payload.best_before < date.today():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "This food is past its best before date, so it cannot be offered "
                "to people. Send it through the recovery cascade instead."
            ),
        )

router = APIRouter(prefix="/surplus", tags=["surplus"])


def _donor_names(db: Session, listings: Sequence[SurplusListing]) -> Dict[int, str]:
    """One query for every donor name, instead of one query per listing."""
    ids = {listing.organization_id for listing in listings}
    if not ids:
        return {}
    rows = db.execute(
        select(Organization.id, Organization.name).where(Organization.id.in_(ids))
    ).all()
    return {row[0]: row[1] for row in rows}


def _matches_for(db: Session, listings: Sequence[SurplusListing]
                 ) -> Dict[int, List[MatchOut]]:
    """One query for every shortlist, instead of one query per listing."""
    ids = [listing.id for listing in listings]
    if not ids:
        return {}
    rows = db.execute(
        select(ListingMatch, Organization.name,
               Organization.latitude, Organization.longitude)
        .join(Organization, Organization.id == ListingMatch.recipient_org_id)
        .where(ListingMatch.listing_id.in_(ids))
        .order_by(ListingMatch.listing_id, ListingMatch.rank)
    ).all()
    grouped: Dict[int, List[MatchOut]] = {}
    for match, name, latitude, longitude in rows:
        grouped.setdefault(match.listing_id, []).append(MatchOut(
            recipient_org_id=match.recipient_org_id, recipient_name=name,
            latitude=latitude, longitude=longitude,
            score=match.score, distance_km=match.distance_km,
            explanation=match.explanation, status=match.status,
            components={k: v for k, v in (match.components or {}).items()
                        if isinstance(v, (int, float))},
        ))
    return grouped


def _build_listing(listing: SurplusListing, donor_name: Optional[str],
                   viewer_org: Optional[Organization],
                   matches: Optional[List[MatchOut]] = None) -> ListingOut:
    """Build the response explicitly.

    The ORM object carries a `matches` relationship of ListingMatch rows,
    which is not the shape the API returns, so the response is assembled
    field by field rather than inferred from the model.
    """
    distance = None
    if viewer_org is not None and viewer_org.has_coordinates:
        straight = haversine_km(viewer_org.latitude, viewer_org.longitude,
                                listing.latitude, listing.longitude)
        distance = round(straight, 2) if straight is not None else None

    return ListingOut(
        id=listing.id, organization_id=listing.organization_id,
        donor_name=donor_name,
        title=listing.title, description=listing.description,
        category=listing.category, quantity=listing.quantity, unit=listing.unit,
        weight_kg=listing.weight_kg, best_before=listing.best_before,
        pickup_start=listing.pickup_start, pickup_end=listing.pickup_end,
        pickup_address=listing.pickup_address,
        latitude=listing.latitude, longitude=listing.longitude,
        requires_cold_chain=bool(listing.requires_cold_chain),
        is_cooked=bool(listing.is_cooked), status=listing.status,
        created_at=listing.created_at, distance_km=distance,
        meals=round((listing.weight_kg or 0.0) / max(0.01, settings.kg_per_meal), 1),
        matches=matches or [],
    )


def _listing_out(db: Session, listing: SurplusListing,
                 viewer_org: Optional[Organization] = None,
                 with_matches: bool = False) -> ListingOut:
    """Single listing convenience wrapper over the batch helpers."""
    donor = db.get(Organization, listing.organization_id)
    matches = _matches_for(db, [listing]).get(listing.id, []) if with_matches else []
    return _build_listing(listing, donor.name if donor else None, viewer_org, matches)


def _listings_out(db: Session, listings: Sequence[SurplusListing],
                  viewer_org: Optional[Organization] = None,
                  with_matches: bool = False) -> List[ListingOut]:
    """Serialise many listings in a fixed number of queries."""
    donors = _donor_names(db, listings)
    matches = _matches_for(db, listings) if with_matches else {}
    return [
        _build_listing(listing, donors.get(listing.organization_id), viewer_org,
                       matches.get(listing.id, []))
        for listing in listings
    ]


@router.post("/listings", response_model=ListingOut,
             status_code=status.HTTP_201_CREATED,
             summary="Publish surplus food and get matched NGOs back")
async def create_listing(payload: ListingIn, db: Session = Depends(get_db),
                         organization: Organization = Depends(require_business),
                         notify: bool = Query(default=True)):
    _refuse_past_date(payload)
    batch: Optional[InventoryBatch] = None
    product: Optional[Product] = None

    if payload.batch_id is not None:
        batch = db.get(InventoryBatch, payload.batch_id)
        if batch is None or batch.organization_id != organization.id:
            raise HTTPException(status_code=404, detail="That batch does not exist.")
        product = db.get(Product, batch.product_id)
        if payload.quantity > batch.quantity:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"You have {batch.quantity:g} {batch.unit} left in that batch, "
                    f"so {payload.quantity:g} cannot be listed."
                ),
            )
    elif payload.product_id is not None:
        product = db.get(Product, payload.product_id)
        if product is None or product.organization_id != organization.id:
            raise HTTPException(status_code=404, detail="That product does not exist.")

    category = payload.category or (product.category if product else None) or "other"
    spec = get_category(category)
    weight = payload.weight_kg
    if weight is None:
        # The unit typed on the form wins: 5 gm is 0.005 kg, never 5 kg.
        weight = to_kg(payload.quantity, payload.unit)
    if weight is None:
        weight = (product.weight_kg(payload.quantity) if product
                  else float(payload.quantity))

    listing = SurplusListing(
        organization_id=organization.id,
        batch_id=batch.id if batch else None,
        product_id=product.id if product else None,
        title=payload.title.strip(), description=payload.description,
        category=category, quantity=payload.quantity,
        unit=payload.unit or (product.unit if product else "pcs"),
        weight_kg=round(float(weight), 3), best_before=payload.best_before,
        requires_cold_chain=(payload.requires_cold_chain
                             if payload.requires_cold_chain is not None
                             else spec.requires_cold_chain),
        is_cooked=(payload.is_cooked if payload.is_cooked is not None
                   else spec.is_cooked),
        allergens=payload.allergens,
        pickup_start=payload.pickup_start, pickup_end=payload.pickup_end,
        pickup_address=_pickup_address(payload, organization),
        latitude=payload.latitude if payload.latitude is not None else organization.latitude,
        longitude=(payload.longitude if payload.longitude is not None
                   else organization.longitude),
        status=ListingStatus.PUBLISHED.value,
        notify_channels=[c.value for c in payload.notify_channels],
        published_at=utcnow(),
    )
    db.add(listing)
    db.flush()

    if batch is not None:
        batch.quantity = max(0.0, batch.quantity - payload.quantity)
        if batch.quantity <= 0:
            batch.status = BatchStatus.LISTED.value
        db.flush()

    matches, _ = engine.match_listing(db, listing, persist=True)
    if notify and matches:
        engine.notify_matched_recipients(db, listing, matches)

    db.commit()
    db.refresh(listing)

    await broadcast({
        "type": "listing.published",
        "listing": {
            "id": listing.id, "title": listing.title, "category": listing.category,
            "quantity": listing.quantity, "unit": listing.unit,
            "weight_kg": listing.weight_kg,
            "latitude": listing.latitude, "longitude": listing.longitude,
            "donor_name": organization.name,
            "pickup_start": listing.pickup_start.isoformat(),
            "pickup_end": listing.pickup_end.isoformat(),
            "best_before": listing.best_before.isoformat(),
        },
    })
    return _listing_out(db, listing, organization, with_matches=True)


@router.post("/listings/preview-matches", summary="Score NGOs before publishing")
def preview_matches(payload: ListingIn, db: Session = Depends(get_db),
                    organization: Organization = Depends(require_business)):
    _refuse_past_date(payload)
    spec = get_category(payload.category or "other")
    draft = SurplusListing(
        organization_id=organization.id, title=payload.title,
        category=payload.category or "other", quantity=payload.quantity,
        unit=payload.unit,
        weight_kg=(payload.weight_kg
                   or to_kg(payload.quantity, payload.unit)
                   or payload.quantity),
        best_before=payload.best_before, pickup_start=payload.pickup_start,
        pickup_end=payload.pickup_end,
        pickup_address=_pickup_address(payload, organization),
        latitude=(payload.latitude if payload.latitude is not None
                  else organization.latitude),
        longitude=(payload.longitude if payload.longitude is not None
                   else organization.longitude),
        requires_cold_chain=(payload.requires_cold_chain
                             if payload.requires_cold_chain is not None
                             else spec.requires_cold_chain),
        is_cooked=(payload.is_cooked if payload.is_cooked is not None
                   else spec.is_cooked),
        status=ListingStatus.DRAFT.value,
    )
    draft.id = 0
    matches, rejections = engine.match_listing(db, draft, persist=False)
    return {
        "matches": [m.as_dict() for m in matches],
        "not_matched": [
            {"recipient_org_id": r.recipient_org_id, "name": r.recipient_name,
             "reason": r.reason}
            for r in rejections
        ],
    }


@router.get("/listings", response_model=List[ListingOut],
            summary="Your own listings")
def my_listings(db: Session = Depends(get_db),
                organization: Organization = Depends(require_business),
                status_filter: Optional[ListingStatus] = Query(default=None, alias="status"),
                page: Pagination = Depends()):
    query = select(SurplusListing).where(
        SurplusListing.organization_id == organization.id
    )
    if status_filter is not None:
        query = query.where(SurplusListing.status == status_filter.value)
    rows = db.execute(
        query.order_by(SurplusListing.created_at.desc())
        .limit(page.limit).offset(page.offset)
    ).scalars().all()
    return _listings_out(db, rows, organization, with_matches=True)


@router.get("/listings/{listing_id}", response_model=ListingOut)
def get_listing(listing_id: int, db: Session = Depends(get_db),
                organization: Organization = Depends(get_current_organization)):
    listing = db.get(SurplusListing, listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="That listing does not exist.")
    is_owner = listing.organization_id == organization.id
    if not is_owner and listing.status not in (
        ListingStatus.PUBLISHED.value, ListingStatus.RESERVED.value,
        ListingStatus.COLLECTED.value,
    ):
        raise HTTPException(status_code=404, detail="That listing does not exist.")
    return _listing_out(db, listing, organization, with_matches=is_owner)


@router.post("/listings/{listing_id}/withdraw", response_model=Message)
def withdraw_listing(listing_id: int, db: Session = Depends(get_db),
                     organization: Organization = Depends(require_business)):
    listing = db.get(SurplusListing, listing_id)
    if listing is None or listing.organization_id != organization.id:
        raise HTTPException(status_code=404, detail="That listing does not exist.")
    if listing.status == ListingStatus.COLLECTED.value:
        raise HTTPException(status_code=409,
                            detail="That food has already been collected.")
    listing.status = ListingStatus.WITHDRAWN.value
    db.flush()
    return Message(detail="Listing withdrawn.")


@router.post("/listings/{listing_id}/rematch", summary="Score the shortlist again")
def rematch(listing_id: int, db: Session = Depends(get_db),
            organization: Organization = Depends(require_business)):
    listing = db.get(SurplusListing, listing_id)
    if listing is None or listing.organization_id != organization.id:
        raise HTTPException(status_code=404, detail="That listing does not exist.")
    matches, rejections = engine.match_listing(db, listing, persist=True)
    return {
        "matches": [m.as_dict() for m in matches],
        "not_matched": [
            {"recipient_org_id": r.recipient_org_id, "name": r.recipient_name,
             "reason": r.reason} for r in rejections
        ],
    }


# ------------------------------------------------------------- the NGO feed

@router.get("/feed", response_model=List[ListingOut],
            summary="Live donations near you, nearest first")
def live_feed(db: Session = Depends(get_db),
              organization: Organization = Depends(require_ngo),
              radius_km: Optional[float] = Query(default=None, gt=0, le=200),
              category: Optional[str] = Query(default=None, max_length=48),
              only_matched: bool = Query(
                  default=False,
                  description="Only listings where Annam shortlisted you",
              ),
              page: Pagination = Depends()):
    radius = radius_km or organization.service_radius_km or settings.match_max_radius_km
    now = datetime.now()

    query = select(SurplusListing).where(
        SurplusListing.status == ListingStatus.PUBLISHED.value,
        SurplusListing.pickup_end >= now,
    )
    if category:
        query = query.where(SurplusListing.category == category)
    if only_matched:
        query = query.join(
            ListingMatch, ListingMatch.listing_id == SurplusListing.id
        ).where(ListingMatch.recipient_org_id == organization.id)

    # A bounding box is a cheap, index friendly prefilter. Without it the feed
    # loaded every published listing on the platform and measured each one in
    # Python, which took half a second once there were a few hundred.
    if organization.has_coordinates:
        min_lat, max_lat, min_lon, max_lon = bounding_box(
            organization.latitude, organization.longitude, radius
        )
        query = query.where(
            SurplusListing.latitude.between(min_lat, max_lat),
            SurplusListing.longitude.between(min_lon, max_lon),
        )

    # Only the three columns needed to measure distance are read first. The
    # box is square and the radius is a circle, so the corners are trimmed
    # here, and then only the rows on the requested page are hydrated. Reading
    # every full row to return fifty of them was most of the cost of this
    # endpoint.
    candidates = db.execute(
        query.with_only_columns(
            SurplusListing.id, SurplusListing.latitude, SurplusListing.longitude
        ).order_by(SurplusListing.pickup_start)
    ).all()

    within = []
    for listing_id, latitude, longitude in candidates:
        distance = haversine_km(
            organization.latitude, organization.longitude, latitude, longitude
        )
        if distance is not None and distance > radius:
            continue
        within.append((distance if distance is not None else 9e9, listing_id))

    within.sort(key=lambda pair: pair[0])
    page_ids = [listing_id for _, listing_id in
                within[page.offset:page.offset + page.limit]]
    if not page_ids:
        return []

    order = {listing_id: index for index, listing_id in enumerate(page_ids)}
    rows = db.execute(
        select(SurplusListing).where(SurplusListing.id.in_(page_ids))
    ).scalars().all()
    rows.sort(key=lambda listing: order[listing.id])
    return _listings_out(db, rows, organization)
