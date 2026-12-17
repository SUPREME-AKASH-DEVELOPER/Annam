"""String enums used across the schema.

They are stored as plain strings so that the same models run on SQLite and
PostgreSQL and so that adding a value never needs a type migration.
"""
from __future__ import annotations

from enum import Enum


class StrEnum(str, Enum):
    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return str(self.value)


class OrgKind(StrEnum):
    BUSINESS = "business"            # bakery, supermarket, restaurant, canteen
    NGO = "ngo"                      # NGO, community kitchen, food bank
    RECOVERY_PARTNER = "recovery"    # gaushala, compost yard, biogas plant


class UserRole(StrEnum):
    OWNER = "owner"
    STAFF = "staff"
    NGO_COORDINATOR = "ngo_coordinator"
    VOLUNTEER = "volunteer"
    ADMIN = "admin"


class InventorySource(StrEnum):
    MANUAL = "manual"
    CSV = "csv"
    SCAN = "scan"
    POS = "pos"


class BatchStatus(StrEnum):
    ACTIVE = "active"
    SOLD = "sold"
    LISTED = "listed"
    DONATED = "donated"
    RECOVERED = "recovered"
    DISCARDED = "discarded"


class RiskBand(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ListingStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    RESERVED = "reserved"
    COLLECTED = "collected"
    EXPIRED = "expired"
    WITHDRAWN = "withdrawn"


class MatchStatus(StrEnum):
    SUGGESTED = "suggested"
    OFFERED = "offered"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    EXPIRED = "expired"


class PickupStatus(StrEnum):
    SCHEDULED = "scheduled"
    IN_TRANSIT = "in_transit"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


class RecoveryTier(StrEnum):
    """The cascade, best use first. Landfill is the explicit last resort."""
    HUMAN = "human"
    ANIMAL = "animal"
    COMPOST = "compost"
    BIOGAS = "biogas"
    LANDFILL = "landfill"


class FoodCondition(StrEnum):
    FRESH = "fresh"
    NEAR_EXPIRY = "near_expiry"
    PAST_BEST_BEFORE = "past_best_before"
    STALE = "stale"
    SPOILED = "spoiled"
    CONTAMINATED = "contaminated"


class AlertKind(StrEnum):
    EXPIRY = "expiry"
    HIGH_RISK = "high_risk"
    REORDER = "reorder"
    MATCH_FOUND = "match_found"
    PICKUP_CONFIRMED = "pickup_confirmed"
    PICKUP_REMINDER = "pickup_reminder"
    NEW_DONATION_NEARBY = "new_donation_nearby"
    IMPACT_DIGEST = "impact_digest"
    RECOVERY_SUGGESTED = "recovery_suggested"


class AlertSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class Channel(StrEnum):
    EMAIL = "email"
    WEB_PUSH = "web_push"
    TELEGRAM = "telegram"
    IN_APP = "in_app"
