"""Matching surplus to the organisation best placed to use it.

Two stages, in this order:

  1. Hard filters. A cold chain item never goes to a kitchen without a
     fridge, a vegetarian only kitchen never receives meat, and nothing is
     offered outside either side's travel radius. These are safety and
     consent rules, so no score can override them.

  2. A weighted score over five readable factors, every one of which is
     returned with the match so a coordinator can see why.

Distance uses Haversine over OpenStreetMap coordinates, so there is no
billed maps API anywhere in the path.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Dict, List, Optional, Sequence

from app.core.config import settings
from app.core.i18n import category_label, t
from app.services.geo import haversine_km, road_distance_km, travel_minutes
from app.services.taxonomy import get_category

MODEL_VERSION = "match-v1.2"

WEIGHTS = {
    "proximity": 0.32,
    "category_fit": 0.22,
    "capacity_fit": 0.18,
    "window_fit": 0.13,
    "reliability": 0.10,
    "logistics": 0.05,
}

NEAR_KM = 3.0  # inside this, proximity is effectively perfect
CLOSED_WINDOW_PENALTY = 0.70  # applied when opening hours miss the window entirely


@dataclass
class MatchListing:
    category: str
    quantity: float
    weight_kg: float
    latitude: Optional[float]
    longitude: Optional[float]
    pickup_start: datetime
    pickup_end: datetime
    requires_cold_chain: bool = False
    is_cooked: bool = False
    donor_org_id: Optional[int] = None
    contains_meat: bool = False


@dataclass
class MatchRecipient:
    org_id: int
    name: str
    latitude: Optional[float]
    longitude: Optional[float]
    accepted_categories: Sequence[str] = field(default_factory=list)
    daily_capacity_meals: int = 0
    has_cold_storage: bool = False
    has_own_transport: bool = False
    service_radius_km: float = 10.0
    reliability_score: float = 0.8
    operating_hours: Optional[Dict[str, Sequence[str]]] = None
    is_active: bool = True
    vegetarian_only: bool = False


@dataclass
class MatchResult:
    recipient: MatchRecipient
    score: float
    distance_km: float
    road_km: float
    eta_minutes: int
    components: Dict[str, float]
    explanation: str
    model_version: str = MODEL_VERSION

    def as_dict(self) -> dict:
        return {
            "recipient_org_id": self.recipient.org_id,
            "recipient_name": self.recipient.name,
            "latitude": self.recipient.latitude,
            "longitude": self.recipient.longitude,
            "score": round(self.score, 1),
            "distance_km": round(self.distance_km, 2),
            "road_km": round(self.road_km, 2),
            "eta_minutes": self.eta_minutes,
            "components": {k: round(v, 4) for k, v in self.components.items()},
            "explanation": self.explanation,
            "model_version": self.model_version,
        }


@dataclass
class MatchRejection:
    recipient_org_id: int
    recipient_name: str
    reason: str


def _parse_hhmm(value: str) -> Optional[time]:
    try:
        hour, minute = str(value).split(":")[:2]
        return time(int(hour), int(minute))
    except (ValueError, TypeError):
        return None


def _window_overlap(listing: MatchListing,
                    hours: Optional[Dict[str, Sequence[str]]]) -> float:
    """Fraction of the pickup window that falls inside opening hours."""
    if not hours:
        return 0.75  # unknown hours are neither a bonus nor a blocker
    weekday = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"][listing.pickup_start.weekday()]
    span = hours.get(weekday) or hours.get("default") or hours.get("all")
    if not span or len(span) < 2:
        return 0.0
    opens, closes = _parse_hhmm(span[0]), _parse_hhmm(span[1])
    if opens is None or closes is None:
        return 0.75

    day = listing.pickup_start.date()
    open_at = datetime.combine(day, opens)
    close_at = datetime.combine(day, closes)
    if close_at <= open_at:  # window crosses midnight
        close_at = datetime.combine(day, time(23, 59))

    start = max(listing.pickup_start, open_at)
    end = min(listing.pickup_end, close_at)
    overlap = (end - start).total_seconds()
    total = (listing.pickup_end - listing.pickup_start).total_seconds()
    if total <= 0:
        return 1.0 if overlap >= 0 else 0.0
    return max(0.0, min(1.0, overlap / total))


def _capacity_fit(meals: float, capacity: int) -> float:
    """Best when the donation is a meaningful share of what they serve daily."""
    if capacity <= 0:
        return 0.5  # unknown capacity, neither rewarded nor punished
    ratio = meals / float(capacity)
    if ratio <= 0:
        return 0.0
    if ratio < 0.05:
        return 0.55          # a token amount, worth a trip but not ideal
    if ratio <= 1.0:
        return 1.0           # they can use all of it today
    return max(0.25, 1.0 / ratio)  # more than they can hold


def _proximity(distance_km: float, radius_km: float) -> float:
    if distance_km <= NEAR_KM:
        return 1.0
    if distance_km >= radius_km:
        return 0.0
    return 1.0 - (distance_km - NEAR_KM) / max(0.1, radius_km - NEAR_KM)


def _hard_filter(listing: MatchListing, recipient: MatchRecipient,
                 distance_km: Optional[float], max_radius_km: float) -> Optional[str]:
    if not recipient.is_active:
        return t("match.reject.inactive")
    if recipient.org_id == listing.donor_org_id:
        return t("match.reject.same_org")
    if distance_km is None:
        return t("match.reject.no_location")
    radius = min(max_radius_km, max(recipient.service_radius_km, 1.0))
    if distance_km > radius:
        return t("match.reject.too_far", km=f"{distance_km:.1f}",
                 radius=f"{radius:.0f}")
    if listing.requires_cold_chain and not recipient.has_cold_storage:
        return t("match.reject.no_cold")
    accepted = [str(c).lower() for c in (recipient.accepted_categories or [])]
    if accepted and listing.category.lower() not in accepted:
        return t("match.reject.category",
                 label=category_label(get_category(listing.category).key))
    if recipient.vegetarian_only and (listing.contains_meat
                                      or listing.category == "meat_seafood"):
        return t("match.reject.vegetarian")
    return None


def score_match(listing: MatchListing, recipient: MatchRecipient,
                kg_per_meal: Optional[float] = None,
                max_radius_km: Optional[float] = None):
    """Return a MatchResult, or a MatchRejection explaining the hard filter."""
    kg_per_meal = kg_per_meal or settings.kg_per_meal
    max_radius_km = max_radius_km or settings.match_max_radius_km

    distance = haversine_km(
        listing.latitude, listing.longitude, recipient.latitude, recipient.longitude
    )
    blocked = _hard_filter(listing, recipient, distance, max_radius_km)
    if blocked:
        return MatchRejection(recipient.org_id, recipient.name, blocked)

    radius = min(max_radius_km, max(recipient.service_radius_km, 1.0))
    meals = (listing.weight_kg or 0.0) / max(0.01, kg_per_meal)

    accepted = [str(c).lower() for c in (recipient.accepted_categories or [])]
    components = {
        "proximity": _proximity(distance, radius),
        # An explicit match beats a general "we take anything".
        "category_fit": 1.0 if accepted else 0.75,
        "capacity_fit": _capacity_fit(meals, recipient.daily_capacity_meals),
        "window_fit": _window_overlap(listing, recipient.operating_hours),
        "reliability": max(0.0, min(1.0, recipient.reliability_score)),
        "logistics": 1.0 if recipient.has_own_transport else 0.55,
    }
    if listing.is_cooked and not recipient.has_cold_storage:
        # Cooked food must be served quickly, so distance matters more.
        components["proximity"] *= 0.85

    score = 100.0 * sum(WEIGHTS[k] * v for k, v in components.items())

    # A recipient who is shut for the entire window is not a near miss on one
    # factor, it is a trip that cannot happen. A weight of 0.13 does not say
    # that loudly enough, so the whole score is damped.
    if components["window_fit"] <= 0.01:
        score *= CLOSED_WINDOW_PENALTY
        components["closed_window_penalty"] = CLOSED_WINDOW_PENALTY
    road = road_distance_km(
        listing.latitude, listing.longitude, recipient.latitude, recipient.longitude
    ) or distance
    eta = travel_minutes(road, stops=1)

    return MatchResult(
        recipient=recipient, score=round(score, 1), distance_km=distance,
        road_km=road, eta_minutes=eta, components=components,
        explanation=_explain(recipient, distance, meals, components),
    )


def _explain(recipient: MatchRecipient, distance_km: float, meals: float,
             components: Dict[str, float]) -> str:
    bits = [t("match.distance", km=f"{distance_km:.1f}")]
    if recipient.daily_capacity_meals:
        key = ("match.capacity_small" if meals < 1
               else "match.capacity_fits" if meals <= recipient.daily_capacity_meals
               else "match.capacity_partial")
        bits.append(t(key, capacity=recipient.daily_capacity_meals,
                      meals=f"{meals:.0f}"))
    if recipient.accepted_categories:
        bits.append(t("match.accepts"))
    if components["window_fit"] >= 0.99:
        bits.append(t("match.open_whole"))
    elif components["window_fit"] <= 0.01:
        bits.append(t("match.closed"))
    bits.append(t("match.own_transport") if recipient.has_own_transport
                else t("match.needs_volunteer"))
    return ". ".join(bit[0].upper() + bit[1:] if bit else bit for bit in bits) + "."


def rank_matches(listing: MatchListing, recipients: Sequence[MatchRecipient],
                 limit: Optional[int] = None, min_score: Optional[float] = None):
    """Score every recipient and return the shortlist plus the rejections."""
    limit = limit or settings.match_shortlist_size
    min_score = settings.match_min_score if min_score is None else min_score

    matches: List[MatchResult] = []
    rejections: List[MatchRejection] = []
    for recipient in recipients:
        outcome = score_match(listing, recipient)
        if isinstance(outcome, MatchRejection):
            rejections.append(outcome)
        elif outcome.score >= min_score:
            matches.append(outcome)
        else:
            rejections.append(MatchRejection(
                recipient.org_id, recipient.name,
                t("match.reject.low_score", score=f"{outcome.score:.0f}",
                  threshold=f"{min_score:.0f}"),
            ))

    matches.sort(key=lambda m: (-m.score, m.distance_km))
    return matches[:limit], rejections
