"""Dashboards for both sides, and the impact ledger behind them."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Sequence

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization, get_current_user
from app.core.config import settings
from app.services.geo import haversine_km
from app.db.session import get_db
from app.models.enums import (
    BatchStatus, ListingStatus, OrgKind, PickupStatus, RecoveryTier, RiskBand,
)
from app.models.inventory import InventoryBatch, Product, WasteRiskScore
from app.models.organization import Organization, User
from app.models.recovery import ImpactLedgerEntry, RecoveryRecord
from app.models.surplus import Pickup, SurplusListing
from app.core.i18n import category_label, t
from app.services import engine, impact
from app.services.taxonomy import get_category

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _ledger_rows(db: Session, organization_id: Optional[int],
                 since: Optional[date] = None) -> List[impact.LedgerRow]:
    query = select(ImpactLedgerEntry, Organization.name).join(
        Organization, Organization.id == ImpactLedgerEntry.organization_id,
        isouter=True,
    )
    if organization_id is not None:
        query = query.where(ImpactLedgerEntry.organization_id == organization_id)
    if since is not None:
        query = query.where(ImpactLedgerEntry.entry_date >= since)
    rows = db.execute(query).all()
    return [
        impact.LedgerRow(
            entry_date=entry.entry_date, tier=entry.tier, category=entry.category,
            weight_kg=entry.weight_kg, meals=entry.meals,
            co2e_avoided_kg=entry.co2e_avoided_kg,
            water_litres_saved=entry.water_litres_saved, value_inr=entry.value_inr,
            is_sale=entry.is_sale, organization_id=entry.organization_id,
            organization_name=name,
        )
        for entry, name in rows
    ]


# ---------------------------------------------------------------- aggregates
#
# These read the impact ledger with SQL aggregation rather than loading rows
# into Python. At 24,500 ledger rows the Python version answered the
# leaderboard in 3.6 seconds; grouping in the database answers it in
# milliseconds, and the cost no longer grows with the size of the ledger.

def _ledger_filter(query, organization_id: Optional[int], since: date,
                   until: Optional[date] = None):
    if organization_id is not None:
        query = query.where(ImpactLedgerEntry.organization_id == organization_id)
    query = query.where(ImpactLedgerEntry.entry_date >= since)
    if until is not None:
        query = query.where(ImpactLedgerEntry.entry_date <= until)
    return query


def _totals(db: Session, organization_id: Optional[int], since: date) -> dict:
    row = db.execute(_ledger_filter(
        select(
            func.coalesce(func.sum(ImpactLedgerEntry.weight_kg), 0.0),
            func.coalesce(func.sum(ImpactLedgerEntry.meals), 0.0),
            func.coalesce(func.sum(ImpactLedgerEntry.co2e_avoided_kg), 0.0),
            func.coalesce(func.sum(ImpactLedgerEntry.water_litres_saved), 0.0),
            func.coalesce(func.sum(ImpactLedgerEntry.value_inr), 0.0),
            func.count(ImpactLedgerEntry.id),
        ), organization_id, since)).one()
    return {
        "weight_kg": float(row[0]), "meals": float(row[1]),
        "co2e_avoided_kg": float(row[2]), "water_litres_saved": float(row[3]),
        "value_inr": float(row[4]), "entries": int(row[5]),
    }


def _sum_by(db: Session, column, organization_id: Optional[int],
            since: date) -> List[tuple]:
    rows = db.execute(_ledger_filter(
        select(column, func.coalesce(func.sum(ImpactLedgerEntry.weight_kg), 0.0))
        .group_by(column), organization_id, since)).all()
    return [(row[0], float(row[1])) for row in rows
            if row[0] is not None and float(row[1]) > 0]


def _daily_rollup(db: Session, organization_id: Optional[int],
                  since: date) -> List[tuple]:
    """One row per day per tier. At most a few hundred rows for any window."""
    rows = db.execute(_ledger_filter(
        select(
            ImpactLedgerEntry.entry_date, ImpactLedgerEntry.tier,
            func.coalesce(func.sum(ImpactLedgerEntry.weight_kg), 0.0),
            func.coalesce(func.sum(ImpactLedgerEntry.meals), 0.0),
            func.coalesce(func.sum(ImpactLedgerEntry.co2e_avoided_kg), 0.0),
        ).group_by(ImpactLedgerEntry.entry_date, ImpactLedgerEntry.tier),
        organization_id, since)).all()
    return [(r[0], r[1], float(r[2]), float(r[3]), float(r[4])) for r in rows]


def _weekly_from_rollup(rollup: Sequence[tuple], weeks: int,
                        today: date) -> List[dict]:
    """Bucket the daily rollup into ISO weeks, keeping empty weeks."""
    start_of_week = today - timedelta(days=today.weekday())
    buckets: Dict[date, Dict[str, float]] = {
        start_of_week - timedelta(weeks=index): {
            "rescued_kg": 0.0, "wasted_kg": 0.0, "meals": 0.0, "co2e_avoided_kg": 0.0,
        }
        for index in range(weeks - 1, -1, -1)
    }
    for entry_date, tier, weight, meals, co2e in rollup:
        week = entry_date - timedelta(days=entry_date.weekday())
        bucket = buckets.get(week)
        if bucket is None:
            continue
        if tier == RecoveryTier.LANDFILL.value:
            bucket["wasted_kg"] += weight
        else:
            bucket["rescued_kg"] += weight
            bucket["meals"] += meals
            bucket["co2e_avoided_kg"] += co2e

    return [
        {
            "week_start": week.isoformat(), "label": f"W{index}",
            "rescued_kg": round(values["rescued_kg"], 2),
            "wasted_kg": round(values["wasted_kg"], 2),
            "meals": round(values["meals"]),
            "co2e_avoided_kg": round(values["co2e_avoided_kg"], 2),
        }
        for index, (week, values) in enumerate(sorted(buckets.items()), start=1)
    ]


def _streak_from_rollup(rollup: Sequence[tuple], today: date) -> int:
    landfill_days = {
        entry_date for entry_date, tier, weight, _, _ in rollup
        if tier == RecoveryTier.LANDFILL.value and weight > 0
    }
    streak, cursor = 0, today
    while cursor not in landfill_days and streak < 365:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def _category_list(pairs: Sequence[tuple]) -> List[dict]:
    return [
        {"category": key, "label": category_label(get_category(key).key),
         "weight_kg": round(value, 2)}
        for key, value in sorted(pairs, key=lambda kv: -kv[1])
    ]


def _tier_list(pairs: Sequence[tuple]) -> List[dict]:
    return [{"tier": key, "weight_kg": round(value, 2)}
            for key, value in sorted(pairs, key=lambda kv: -kv[1])]


def _badge_summary(totals: dict, by_tier: Sequence[tuple]) -> impact.ImpactSummary:
    summary = impact.ImpactSummary(
        weight_kg=totals["weight_kg"], meals=totals["meals"],
        co2e_avoided_kg=totals["co2e_avoided_kg"],
        water_litres_saved=totals["water_litres_saved"],
        value_inr=totals["value_inr"], entries=totals["entries"],
    )
    summary.by_tier = dict(by_tier)
    return summary


def _upcoming_rows(db: Session, pickups: Sequence[Pickup]) -> List[dict]:
    """Two queries for the whole list, rather than four per row."""
    if not pickups:
        return []
    donor_ids = {p.donor_org_id for p in pickups}
    listing_ids = {p.listing_id for p in pickups}
    donors = {
        row[0]: row[1] for row in db.execute(
            select(Organization.id, Organization.name)
            .where(Organization.id.in_(donor_ids))
        ).all()
    }
    titles = {
        row[0]: row[1] for row in db.execute(
            select(SurplusListing.id, SurplusListing.title)
            .where(SurplusListing.id.in_(listing_ids))
        ).all()
    }
    return [
        {
            "id": p.id, "listing_id": p.listing_id,
            "scheduled_start": p.scheduled_start.isoformat(),
            "scheduled_end": p.scheduled_end.isoformat(),
            "status": p.status,
            "donor": donors.get(p.donor_org_id),
            "title": titles.get(p.listing_id),
        }
        for p in pickups
    ]


@router.get("/business", summary="Everything the business overview screen needs")
def business_dashboard(db: Session = Depends(get_db),
                       organization: Organization = Depends(get_current_organization),
                       days: int = Query(default=30, ge=1, le=365)):
    today = date.today()
    since = today - timedelta(days=days)
    # The weekly chart always covers eight weeks, so the ledger has to be read
    # over at least that long. Reading only `days` left the first columns
    # empty and made it look as though nothing had been rescued back then.
    chart_since = min(since, today - timedelta(weeks=8))

    scores = engine.latest_scores(db, organization.id)
    batches = db.execute(
        select(InventoryBatch, Product)
        .join(Product, Product.id == InventoryBatch.product_id)
        .where(InventoryBatch.organization_id == organization.id,
               InventoryBatch.status == BatchStatus.ACTIVE.value,
               InventoryBatch.quantity > 0)
    ).all()

    at_risk, expiring_today, expiring_soon = 0, 0, 0
    surplus_kg = 0.0
    risk_rows = []
    for batch, product in batches:
        days_left = (batch.best_before - today).days
        if days_left <= 0:
            expiring_today += 1
        if 0 <= days_left <= 2:
            expiring_soon += 1
        score = scores.get(batch.id)
        if score is None:
            continue
        if score.band in (RiskBand.HIGH.value, RiskBand.CRITICAL.value):
            at_risk += 1
            surplus_kg += score.projected_surplus * float(product.unit_weight_kg or 1.0)
        risk_rows.append({
            "batch_id": batch.id, "product": product.name, "unit": batch.unit,
            "quantity": batch.quantity, "days_to_expiry": days_left,
            "score": score.score, "band": score.band,
            "explanation": engine.explain_score(score, product.category),
            "projected_surplus": round(score.projected_surplus, 2),
            "recommended_action": (score.components or {}).get(
                "recommended_action", "monitor"),
        })
    risk_rows.sort(key=lambda r: -r["score"])

    totals = _totals(db, organization.id, since)
    rollup = _daily_rollup(db, organization.id, chart_since)
    by_tier = _sum_by(db, ImpactLedgerEntry.tier, organization.id, since)
    by_category = _sum_by(db, ImpactLedgerEntry.category, organization.id, since)

    donated_kg = dict(by_tier).get(RecoveryTier.HUMAN.value, 0.0)
    money_saved = totals["value_inr"]

    listings_live = db.execute(
        select(func.count(SurplusListing.id)).where(
            SurplusListing.organization_id == organization.id,
            SurplusListing.status == ListingStatus.PUBLISHED.value,
        )
    ).scalar_one()
    pickups_today = db.execute(
        select(func.count(Pickup.id)).where(
            Pickup.donor_org_id == organization.id,
            Pickup.scheduled_start >= datetime.combine(today, datetime.min.time()),
            Pickup.scheduled_start < datetime.combine(today + timedelta(days=1),
                                                      datetime.min.time()),
        )
    ).scalar_one()

    return {
        "organization": {"id": organization.id, "name": organization.name,
                         "kind": organization.kind, "city": organization.city},
        "kpis": {
            "at_high_risk": at_risk,
            "expiring_today": expiring_today,
            "expiring_within_2_days": expiring_soon,
            "surplus_kg_projected": round(surplus_kg, 1),
            "donated_kg": round(donated_kg, 1),
            "meals": round(totals["meals"]),
            "co2e_avoided_kg": round(totals["co2e_avoided_kg"], 1),
            "money_saved_inr": round(money_saved),
            "live_listings": listings_live,
            "pickups_today": pickups_today,
        },
        "risk_table": risk_rows[:25],
        "weekly": _weekly_from_rollup(rollup, weeks=8, today=today),
        "by_category": _category_list(by_category),
        "by_tier": _tier_list(by_tier),
        "window_days": days,
    }


def _available_near(db: Session, organization: Organization) -> int:
    radius = organization.service_radius_km or settings.match_max_radius_km
    rows = db.execute(
        select(SurplusListing.latitude, SurplusListing.longitude).where(
            SurplusListing.status == ListingStatus.PUBLISHED.value,
            SurplusListing.pickup_end >= datetime.now(),
        )
    ).all()
    if not organization.has_coordinates:
        return len(rows)
    count = 0
    for latitude, longitude in rows:
        distance = haversine_km(organization.latitude, organization.longitude,
                                latitude, longitude)
        if distance is None or distance <= radius:
            count += 1
    return count


@router.get("/ngo", summary="Everything the NGO workspace needs")
def ngo_dashboard(db: Session = Depends(get_db),
                  organization: Organization = Depends(get_current_organization),
                  days: int = Query(default=30, ge=1, le=365)):
    today = date.today()
    since = today - timedelta(days=days)
    chart_since = min(since, today - timedelta(weeks=8))

    pickups = db.execute(
        select(Pickup).where(Pickup.recipient_org_id == organization.id)
    ).scalars().all()
    completed = [p for p in pickups if p.status == PickupStatus.COMPLETED.value]
    upcoming = [
        p for p in pickups
        if p.status in (PickupStatus.SCHEDULED.value, PickupStatus.IN_TRANSIT.value)
        and p.scheduled_end >= datetime.now()
    ]
    upcoming.sort(key=lambda p: p.scheduled_start)

    totals = _totals(db, organization.id, since)
    rollup = _daily_rollup(db, organization.id, chart_since)
    by_category = _sum_by(db, ImpactLedgerEntry.category, organization.id, since)

    available = _available_near(db, organization)

    return {
        "organization": {"id": organization.id, "name": organization.name,
                         "daily_capacity_meals": organization.daily_capacity_meals,
                         "reliability_score": organization.reliability_score},
        "kpis": {
            "meals_served": round(totals["meals"]),
            "food_received_kg": round(totals["weight_kg"], 1),
            "co2e_avoided_kg": round(totals["co2e_avoided_kg"], 1),
            "pickups_completed": len(completed),
            "pickups_upcoming": len(upcoming),
            "listings_available_now": available,
        },
        "upcoming_pickups": _upcoming_rows(db, upcoming[:10]),
        "weekly": _weekly_from_rollup(rollup, weeks=8, today=today),
        "by_category": _category_list(by_category),
        "window_days": days,
    }


@router.get("/impact", summary="The sustainability dashboard")
def impact_dashboard(db: Session = Depends(get_db),
                     organization: Organization = Depends(get_current_organization),
                     days: int = Query(default=90, ge=7, le=730),
                     platform_wide: bool = Query(default=False)):
    today = date.today()
    since = today - timedelta(days=days)
    scope_id = None if platform_wide else organization.id
    totals = _totals(db, scope_id, since)
    rollup = _daily_rollup(db, scope_id, since)
    by_tier = _sum_by(db, ImpactLedgerEntry.tier, scope_id, since)
    by_category = _sum_by(db, ImpactLedgerEntry.category, scope_id, since)
    streak = _streak_from_rollup(rollup, today)
    summary = _badge_summary(totals, by_tier)

    recovery_rows = db.execute(
        select(RecoveryRecord).where(
            RecoveryRecord.organization_id == organization.id,
            RecoveryRecord.recorded_on >= since,
        )
    ).scalars().all()

    return {
        "scope": "platform" if platform_wide else "organization",
        "window_days": days,
        "totals": {
            "weight_kg": round(totals["weight_kg"], 2),
            "meals": round(totals["meals"]),
            "co2e_avoided_kg": round(totals["co2e_avoided_kg"], 2),
            "water_litres_saved": round(totals["water_litres_saved"]),
            "value_inr": round(totals["value_inr"], 2),
            "entries": totals["entries"],
            "by_tier": {k: round(v, 2) for k, v in by_tier},
            "by_category": {k: round(v, 2) for k, v in by_category},
        },
        "equivalents": {
            "meals": round(totals["meals"]),
            "car_km_equivalent": round(totals["co2e_avoided_kg"] / 0.12),
            "households_water_days": round(totals["water_litres_saved"] / 400),
            "trees_year_equivalent": round(totals["co2e_avoided_kg"] / 21, 1),
        },
        "weekly": _weekly_from_rollup(rollup, weeks=min(26, days // 7 + 1), today=today),
        "by_tier": _tier_list(by_tier),
        "by_category": _category_list(by_category),
        "recovery": {
            "records": len(recovery_rows),
            "compost_kg": round(sum(r.compost_kg for r in recovery_rows), 2),
            "biogas_m3": round(sum(r.biogas_m3 for r in recovery_rows), 2),
            "energy_kwh": round(sum(r.energy_kwh for r in recovery_rows), 2),
        },
        "zero_waste_streak_days": streak,
        "badges": impact.badges(summary, {"zero_waste_streak_days": streak}),
        "assumptions": {
            "kg_per_meal": settings.kg_per_meal,
            "note": t("impact.assumption"),
        },
    }


@router.get("/leaderboard", summary="Who is rescuing the most, this month")
def leaderboard(db: Session = Depends(get_db),
                organization: Organization = Depends(get_current_organization),
                days: int = Query(default=30, ge=1, le=365),
                limit: int = Query(default=10, ge=1, le=50)):
    """Ranked entirely in SQL.

    The previous version loaded every ledger row for every organisation into
    Python and ranked them twice. On 24,500 rows that took 3.6 seconds.
    """
    since = date.today() - timedelta(days=days)

    totals = (
        select(
            ImpactLedgerEntry.organization_id.label("organization_id"),
            func.coalesce(func.sum(ImpactLedgerEntry.weight_kg), 0.0).label("weight_kg"),
            func.coalesce(func.sum(ImpactLedgerEntry.meals), 0.0).label("meals"),
            func.coalesce(func.sum(ImpactLedgerEntry.co2e_avoided_kg), 0.0)
            .label("co2e_avoided_kg"),
        )
        .join(Organization, Organization.id == ImpactLedgerEntry.organization_id)
        .where(ImpactLedgerEntry.entry_date >= since,
               ImpactLedgerEntry.tier != RecoveryTier.LANDFILL.value,
               Organization.kind == OrgKind.BUSINESS.value)
        .group_by(ImpactLedgerEntry.organization_id)
        .subquery()
    )

    rows = db.execute(
        select(totals.c.organization_id, Organization.name, totals.c.weight_kg,
               totals.c.meals, totals.c.co2e_avoided_kg)
        .join(Organization, Organization.id == totals.c.organization_id)
        .order_by(totals.c.weight_kg.desc())
        .limit(limit)
    ).all()

    def shape(row, rank: int) -> dict:
        return {
            "rank": rank, "organization_id": row[0], "name": row[1],
            "weight_kg": round(float(row[2]), 2), "meals": round(float(row[3])),
            "co2e_avoided_kg": round(float(row[4]), 2),
            "tier": {1: "gold", 2: "silver", 3: "bronze"}.get(rank, "member"),
        }

    table = [shape(row, rank) for rank, row in enumerate(rows, start=1)]

    # Your own position, found by counting the organisations above you rather
    # than ranking the whole platform again.
    mine = next((row for row in table if row["organization_id"] == organization.id), None)
    if mine is None:
        own = db.execute(
            select(totals.c.weight_kg, totals.c.meals, totals.c.co2e_avoided_kg)
            .where(totals.c.organization_id == organization.id)
        ).first()
        if own is not None:
            ahead = db.execute(
                select(func.count()).select_from(totals)
                .where(totals.c.weight_kg > own[0])
            ).scalar_one()
            mine = shape(
                (organization.id, organization.name, own[0], own[1], own[2]),
                int(ahead) + 1,
            )

    return {"window_days": days, "leaderboard": table, "you": mine}


@router.get("/certificate", summary="Data for the CSR certificate PDF")
def certificate(db: Session = Depends(get_db),
                organization: Organization = Depends(get_current_organization),
                days: int = Query(default=30, ge=1, le=366)):
    today = date.today()
    since = today - timedelta(days=days)
    totals = _totals(db, organization.id, since)
    return {
        "organization": organization.name,
        "period": {"from": since.isoformat(), "to": today.isoformat()},
        "weight_kg": round(totals["weight_kg"], 1),
        "meals": round(totals["meals"]),
        "co2e_avoided_kg": round(totals["co2e_avoided_kg"], 1),
        "water_litres_saved": round(totals["water_litres_saved"]),
        "value_inr": round(totals["value_inr"]),
        "issued_on": today.isoformat(),
        "statement": t(
            "certificate.statement", organisation=organization.name,
            kg=f"{totals['weight_kg']:.0f}",
            start=since.strftime("%d %B %Y"), end=today.strftime("%d %B %Y"),
            meals=f"{totals['meals']:.0f}",
            co2e=f"{totals['co2e_avoided_kg']:.0f}",
        ),
    }
