"""Orchestration between the database and the models.

The routers stay thin and the model code stays pure. Everything that has to
know about both lives here: pulling history, running a forecast, scoring
every batch, writing the results back, and raising the alerts that follow.

The same functions serve the on demand endpoints and the nightly batch, so
a scheduled run and a button press can never drift apart.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.i18n import band_label, t
from app.db.base import utcnow
from app.ml.discount import suggest_discount
from app.ml.forecasting import ForecastResult, forecast_demand
from app.ml.matching import MatchListing, MatchRecipient, MatchResult, rank_matches
from app.ml.reorder import recommend_reorder
from app.ml.risk import RiskAssessment, build_explanation, score_batch
from app.models.enums import (
    AlertKind, AlertSeverity, BatchStatus, Channel, ListingStatus, MatchStatus,
    OrgKind, RiskBand,
)
from app.models.inventory import (
    DemandForecast, InventoryBatch, Product, ReorderRecommendation, SalesRecord,
    WasteRiskScore,
)
from app.models.organization import Organization
from app.models.surplus import DiscountSuggestion, ListingMatch, SurplusListing
from app.services import notifications
from app.services.taxonomy import get_category

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------ history

def sales_history(db: Session, product_id: int, lookback_days: int = 365
                  ) -> List[Tuple[date, float]]:
    """Daily units sold, used as the demand signal.

    Donated units are added back: a loaf that was given away was a loaf the
    shop had, and removing it would teach the model to under order the very
    products it is trying to rescue.
    """
    since = date.today() - timedelta(days=lookback_days)
    rows = db.execute(
        select(SalesRecord.record_date, SalesRecord.quantity_sold,
               SalesRecord.quantity_donated)
        .where(SalesRecord.product_id == product_id, SalesRecord.record_date >= since)
        .order_by(SalesRecord.record_date)
    ).all()
    return [(row[0], float(row[1] or 0.0) + float(row[2] or 0.0)) for row in rows]


def daily_mean(history: Sequence[Tuple[date, float]], window: int = 28) -> Optional[float]:
    if not history:
        return None
    recent = history[-window:]
    return sum(value for _, value in recent) / max(1, len(recent))


# ----------------------------------------------------------------- forecasts

def forecast_for_product(db: Session, product: Product, horizon: Optional[int] = None,
                         persist: bool = True,
                         backend: Optional[str] = None) -> ForecastResult:
    horizon = horizon or settings.forecast_horizon_days
    history = sales_history(db, product.id)
    result = forecast_demand(history, horizon=horizon, backend=backend)

    if persist:
        generated = utcnow()
        for point in result.points:
            existing = db.execute(
                select(DemandForecast).where(
                    DemandForecast.product_id == product.id,
                    DemandForecast.target_date == point.target_date,
                )
            ).scalar_one_or_none()
            if existing is None:
                existing = DemandForecast(
                    organization_id=product.organization_id, product_id=product.id,
                    target_date=point.target_date,
                )
                db.add(existing)
            existing.predicted_demand = point.predicted
            existing.lower_bound = point.lower
            existing.upper_bound = point.upper
            existing.backend = result.backend
            existing.model_version = result.model_version
            existing.backtest_mape = result.mape
            existing.backtest_mae = result.mae
            existing.generated_at = generated
        db.flush()
    return result


# --------------------------------------------------------------- risk scores

def score_batch_row(db: Session, batch: InventoryBatch, product: Product,
                    forecast: Optional[ForecastResult] = None,
                    today: Optional[date] = None,
                    persist: bool = True) -> RiskAssessment:
    today = today or date.today()
    if forecast is None:
        forecast = forecast_for_product(db, product, persist=False)

    history = sales_history(db, product.id, lookback_days=60)
    assessment = score_batch(
        category=product.category,
        days_to_expiry=(batch.best_before - today).days,
        stock_on_hand=float(batch.quantity),
        forecast=forecast, best_before=batch.best_before,
        unit_price=float(product.unit_price or 0.0),
        historical_daily_mean=daily_mean(history),
    )

    if persist:
        db.add(WasteRiskScore(
            organization_id=batch.organization_id, batch_id=batch.id,
            product_id=product.id, score=assessment.score, band=assessment.band,
            days_to_expiry=assessment.days_to_expiry,
            stock_on_hand=assessment.stock_on_hand,
            forecast_demand=assessment.forecast_demand,
            projected_surplus=assessment.projected_surplus,
            components=dict(assessment.components,
                            recommended_action=assessment.recommended_action,
                            forecast_backend=forecast.backend),
            explanation=assessment.explanation,
            model_version=assessment.model_version, scored_at=utcnow(),
        ))
        db.flush()
    return assessment


def explain_score(score: WasteRiskScore, category: str) -> str:
    """The stored score, written out in the language of this request."""
    components = score.components or {}
    return build_explanation(
        category=category,
        stock_on_hand=score.stock_on_hand,
        projected_surplus=score.projected_surplus,
        forecast_demand=score.forecast_demand,
        days_to_expiry=score.days_to_expiry,
        band=score.band,
        backend=str(components.get("forecast_backend", "ridge")),
    )


def latest_scores(db: Session, organization_id: int) -> Dict[int, WasteRiskScore]:
    """The most recent score per batch, as one query rather than N."""
    newest = (
        select(WasteRiskScore.batch_id,
               func.max(WasteRiskScore.scored_at).label("scored_at"))
        .where(WasteRiskScore.organization_id == organization_id)
        .group_by(WasteRiskScore.batch_id)
        .subquery()
    )
    rows = db.execute(
        select(WasteRiskScore).join(
            newest,
            (WasteRiskScore.batch_id == newest.c.batch_id)
            & (WasteRiskScore.scored_at == newest.c.scored_at),
        )
    ).scalars().all()
    return {row.batch_id: row for row in rows}


def score_organization(db: Session, organization_id: int,
                       persist: bool = True,
                       today: Optional[date] = None
                       ) -> List[Tuple[InventoryBatch, Product, RiskAssessment]]:
    """Score every active batch, reusing one forecast per product."""
    today = today or date.today()
    rows = db.execute(
        select(InventoryBatch, Product)
        .join(Product, Product.id == InventoryBatch.product_id)
        .where(InventoryBatch.organization_id == organization_id,
               InventoryBatch.status == BatchStatus.ACTIVE.value,
               InventoryBatch.quantity > 0)
        .order_by(InventoryBatch.best_before)
    ).all()

    cache: Dict[int, ForecastResult] = {}
    results = []
    for batch, product in rows:
        if product.id not in cache:
            cache[product.id] = forecast_for_product(db, product, persist=persist)
        assessment = score_batch_row(
            db, batch, product, forecast=cache[product.id], today=today, persist=persist
        )
        results.append((batch, product, assessment))

    results.sort(key=lambda item: -item[2].score)
    return results


# -------------------------------------------------------------------- alerts

def raise_expiry_alerts(db: Session, organization_id: int,
                        today: Optional[date] = None) -> List[dict]:
    """Alert on items crossing a days to expiry threshold, once each."""
    today = today or date.today()
    thresholds = sorted(settings.expiry_alert_days, reverse=True)
    horizon = max(thresholds) if thresholds else 3

    rows = db.execute(
        select(InventoryBatch, Product)
        .join(Product, Product.id == InventoryBatch.product_id)
        .where(InventoryBatch.organization_id == organization_id,
               InventoryBatch.status == BatchStatus.ACTIVE.value,
               InventoryBatch.quantity > 0,
               InventoryBatch.best_before <= today + timedelta(days=horizon))
        .order_by(InventoryBatch.best_before)
    ).all()

    raised = []
    for batch, product in rows:
        days = (batch.best_before - today).days
        matched = [t for t in thresholds if days <= t]
        if not matched:
            continue
        threshold = min(matched)
        severity = (
            AlertSeverity.CRITICAL.value if days <= 0
            else AlertSeverity.WARNING.value if days <= 1
            else AlertSeverity.INFO.value
        )
        when = (
            t("alert.expiry.when_today") if days == 0
            else t("alert.expiry.when_tomorrow") if days == 1
            else t("alert.expiry.when_days", days=days) if days > 0
            else t("alert.expiry.when_past")
        )
        alert = notifications.notify(
            db, organization_id=organization_id, kind=AlertKind.EXPIRY.value,
            severity=severity,
            title=t("alert.expiry.title", product=product.name, when=when),
            body=t("alert.expiry.body", quantity=f"{batch.quantity:g}",
                   unit=batch.unit, product=product.name,
                   date=batch.best_before.isoformat()),
            entity_type="inventory_batch", entity_id=batch.id,
            action_url=f"/inventory?batch={batch.id}",
            dedupe_key=f"expiry:{batch.id}:{threshold}",
        )
        if alert is not None:
            raised.append({
                "batch_id": batch.id, "product": product.name, "days_to_expiry": days,
                "severity": severity, "alert_id": alert.id,
            })
    return raised


def raise_risk_alerts(db: Session, organization_id: int,
                      assessments: Sequence[Tuple[InventoryBatch, Product, RiskAssessment]]
                      ) -> List[dict]:
    raised = []
    stamp = date.today().isoformat()
    for batch, product, assessment in assessments:
        if assessment.band not in (RiskBand.HIGH.value, RiskBand.CRITICAL.value):
            continue
        alert = notifications.notify(
            db, organization_id=organization_id, kind=AlertKind.HIGH_RISK.value,
            severity=(AlertSeverity.CRITICAL.value
                      if assessment.band == RiskBand.CRITICAL.value
                      else AlertSeverity.WARNING.value),
            title=t("alert.risk.title", product=product.name,
                    band=band_label(assessment.band)),
            body=assessment.explanation,
            entity_type="inventory_batch", entity_id=batch.id,
            action_url=f"/inventory?batch={batch.id}",
            dedupe_key=f"risk:{batch.id}:{assessment.band}:{stamp}",
        )
        if alert is not None:
            raised.append({"batch_id": batch.id, "score": assessment.score,
                           "alert_id": alert.id})
    return raised


# ----------------------------------------------------------------- reordering

def build_reorder_plan(db: Session, organization_id: int,
                       persist: bool = True) -> List[dict]:
    organization = db.get(Organization, organization_id)
    products = db.execute(
        select(Product).where(Product.organization_id == organization_id,
                              Product.is_active == 1)
    ).scalars().all()

    plan = []
    for product in products:
        forecast = forecast_for_product(db, product, persist=False)
        stock = db.execute(
            select(func.coalesce(func.sum(InventoryBatch.quantity), 0.0))
            .where(InventoryBatch.product_id == product.id,
                   InventoryBatch.status == BatchStatus.ACTIVE.value)
        ).scalar_one()

        recent = db.execute(
            select(func.coalesce(func.avg(InventoryBatch.initial_quantity), 0.0))
            .where(InventoryBatch.product_id == product.id)
        ).scalar_one()

        advice = recommend_reorder(
            forecast=forecast, current_stock=float(stock), category=product.category,
            shelf_life_days=product.shelf_life_days,
            unit_cost=float(product.unit_cost or 0.0),
            previous_order_quantity=float(recent or 0.0),
            storage_capacity=(
                float(organization.storage_capacity_units)
                if organization and organization.storage_capacity_units else None
            ),
        )
        if persist:
            db.add(ReorderRecommendation(
                organization_id=organization_id, product_id=product.id,
                current_stock=advice.current_stock,
                forecast_demand=advice.forecast_demand,
                safety_stock=advice.safety_stock,
                recommended_quantity=advice.recommended_quantity,
                previous_order_quantity=advice.previous_order_quantity,
                expected_saving_inr=advice.expected_saving_inr,
                expected_waste_avoided_kg=(
                    advice.expected_waste_avoided_units * float(product.unit_weight_kg or 1.0)
                ),
                rationale=advice.rationale, horizon_days=advice.cover_days,
                generated_at=utcnow(),
            ))
        entry = advice.as_dict()
        entry.update({"product_id": product.id, "product_name": product.name,
                      "unit": product.unit, "category": product.category})
        plan.append(entry)

    if persist:
        db.flush()
    plan.sort(key=lambda item: -item["expected_saving_inr"])
    return plan


# ------------------------------------------------------------------ markdowns

def suggest_markdown(db: Session, batch: InventoryBatch, product: Product,
                     assessment: RiskAssessment, persist: bool = True):
    hours = max(
        0.0,
        (datetime.combine(batch.best_before, time(21, 0)) - datetime.now()).total_seconds() / 3600.0,
    )
    history = sales_history(db, product.id, lookback_days=60)
    result = suggest_discount(
        risk_score=assessment.score, hours_to_expiry=hours,
        unit_price=float(product.unit_price or 0.0),
        unit_cost=float(product.unit_cost or 0.0),
        stock_on_hand=float(batch.quantity),
        baseline_demand=(daily_mean(history) or 0.0),
        category=product.category,
    )
    if persist and result.applied:
        db.add(DiscountSuggestion(
            organization_id=batch.organization_id, batch_id=batch.id,
            risk_score=assessment.score, hours_to_expiry=hours,
            original_price=result.original_price,
            suggested_price=result.suggested_price,
            discount_pct=result.discount_pct * 100,
            expected_units_sold=result.expected_units_sold,
            expected_revenue=result.expected_revenue,
            revenue_vs_donating=result.revenue_gain,
            rationale=result.rationale, generated_at=utcnow(),
        ))
        db.flush()
    return result


# ------------------------------------------------------------------- matching

def _recipient_from_org(org: Organization) -> MatchRecipient:
    return MatchRecipient(
        org_id=org.id, name=org.name, latitude=org.latitude, longitude=org.longitude,
        accepted_categories=org.accepted_categories or [],
        daily_capacity_meals=org.daily_capacity_meals or 0,
        has_cold_storage=bool(org.has_cold_storage),
        has_own_transport=bool(org.has_own_transport),
        service_radius_km=float(org.service_radius_km or 10.0),
        reliability_score=float(org.reliability_score or 0.8),
        operating_hours=org.operating_hours or None,
        is_active=bool(org.is_active),
    )


def match_listing(db: Session, listing: SurplusListing, persist: bool = True,
                  limit: Optional[int] = None):
    """Shortlist recipients for one listing and store the result."""
    spec = get_category(listing.category)
    candidate = MatchListing(
        category=listing.category, quantity=float(listing.quantity),
        weight_kg=float(listing.weight_kg or 0.0),
        latitude=listing.latitude, longitude=listing.longitude,
        pickup_start=listing.pickup_start, pickup_end=listing.pickup_end,
        requires_cold_chain=bool(listing.requires_cold_chain),
        is_cooked=bool(listing.is_cooked), donor_org_id=listing.organization_id,
        contains_meat=(listing.category == "meat_seafood"),
    )

    recipients = db.execute(
        select(Organization).where(Organization.kind == OrgKind.NGO.value,
                                   Organization.is_active.is_(True))
    ).scalars().all()

    matches, rejections = rank_matches(
        candidate, [_recipient_from_org(o) for o in recipients], limit=limit
    )

    if persist:
        db.query(ListingMatch).filter(
            ListingMatch.listing_id == listing.id,
            ListingMatch.status == MatchStatus.SUGGESTED.value,
        ).delete(synchronize_session=False)
        for rank, match in enumerate(matches, start=1):
            db.add(ListingMatch(
                listing_id=listing.id, recipient_org_id=match.recipient.org_id,
                score=match.score, rank=rank, distance_km=match.distance_km,
                components=match.components, explanation=match.explanation,
                status=MatchStatus.SUGGESTED.value, created_at=utcnow(),
            ))
        db.flush()
    return matches, rejections


def notify_matched_recipients(db: Session, listing: SurplusListing,
                              matches: Sequence[MatchResult]) -> int:
    donor = db.get(Organization, listing.organization_id)
    donor_name = donor.name if donor else "A nearby business"
    sent = 0
    for match in matches:
        alert = notifications.notify(
            db, organization_id=match.recipient.org_id,
            kind=AlertKind.NEW_DONATION_NEARBY.value,
            severity=AlertSeverity.INFO.value,
            title=t("alert.match.title", title=listing.title,
                    km=f"{match.distance_km:.1f}"),
            body=t("alert.match.body", donor=donor_name,
                   quantity=f"{listing.quantity:g}", unit=listing.unit,
                   title=listing.title,
                   start=listing.pickup_start.strftime("%H:%M"),
                   end=listing.pickup_end.strftime("%H:%M"),
                   address=listing.pickup_address),
            entity_type="surplus_listing", entity_id=listing.id,
            action_url=f"/feed?listing={listing.id}",
            channels=[Channel.IN_APP.value, Channel.EMAIL.value,
                      Channel.WEB_PUSH.value, Channel.TELEGRAM.value],
            dedupe_key=f"listing:{listing.id}:org:{match.recipient.org_id}",
        )
        if alert is not None:
            sent += 1
    return sent


# -------------------------------------------------------------- nightly batch

def expire_stale_listings(db: Session, now: Optional[datetime] = None) -> int:
    now = now or datetime.now()
    stale = db.execute(
        select(SurplusListing).where(
            SurplusListing.status.in_(
                [ListingStatus.PUBLISHED.value, ListingStatus.DRAFT.value]
            ),
            SurplusListing.pickup_end < now,
        )
    ).scalars().all()
    for listing in stale:
        listing.status = ListingStatus.EXPIRED.value
    db.flush()
    return len(stale)


def nightly_run(db: Session, organization_ids: Optional[Iterable[int]] = None) -> dict:
    """One pass over every business: forecast, score, alert, advise.

    This is what the scheduler calls. It is also exposed as an endpoint so a
    demo can trigger it on stage without waiting for 02:00.
    """
    started = utcnow()
    if organization_ids is None:
        organization_ids = db.execute(
            select(Organization.id).where(Organization.kind == OrgKind.BUSINESS.value,
                                          Organization.is_active.is_(True))
        ).scalars().all()

    report = {
        "started_at": started.isoformat(), "organizations": 0, "batches_scored": 0,
        "high_risk": 0, "expiry_alerts": 0, "risk_alerts": 0,
        "reorder_recommendations": 0, "listings_expired": 0, "errors": [],
    }

    for organization_id in organization_ids:
        try:
            assessments = score_organization(db, organization_id, persist=True)
            report["organizations"] += 1
            report["batches_scored"] += len(assessments)
            report["high_risk"] += sum(
                1 for _, _, a in assessments
                if a.band in (RiskBand.HIGH.value, RiskBand.CRITICAL.value)
            )
            report["expiry_alerts"] += len(raise_expiry_alerts(db, organization_id))
            report["risk_alerts"] += len(raise_risk_alerts(db, organization_id, assessments))
            report["reorder_recommendations"] += len(
                build_reorder_plan(db, organization_id, persist=True)
            )
        except Exception as exc:  # one bad tenant must not stop the rest
            logger.exception("Nightly run failed for organisation %s", organization_id)
            report["errors"].append({"organization_id": organization_id,
                                     "error": str(exc)[:300]})

    report["listings_expired"] = expire_stale_listings(db)
    report["finished_at"] = utcnow().isoformat()
    report["duration_seconds"] = round(
        (utcnow() - started).total_seconds(), 2
    )
    return report
