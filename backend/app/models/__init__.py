"""Importing this package registers every table on the shared metadata."""
from app.db.base import Base
from app.models.enums import (  # noqa: F401
    AlertKind, AlertSeverity, BatchStatus, Channel, FoodCondition, InventorySource,
    ListingStatus, MatchStatus, OrgKind, PickupStatus, RecoveryTier, RiskBand, UserRole,
)
from app.models.inventory import (  # noqa: F401
    DemandForecast, InventoryBatch, Product, ReorderRecommendation, SalesRecord,
    WasteRiskScore,
)
from app.models.organization import OneTimeCode, Organization, User  # noqa: F401
from app.models.pos import PosApiKey, PosReceipt  # noqa: F401
from app.models.recovery import Alert, ImpactLedgerEntry, RecoveryRecord  # noqa: F401
from app.models.surplus import (  # noqa: F401
    DiscountSuggestion, ListingMatch, Pickup, SurplusListing, VolunteerRoute,
)

__all__ = [
    "Base", "Organization", "User", "OneTimeCode", "Product", "InventoryBatch",
    "SalesRecord", "DemandForecast", "WasteRiskScore", "ReorderRecommendation",
    "SurplusListing", "ListingMatch", "Pickup", "VolunteerRoute", "DiscountSuggestion",
    "RecoveryRecord", "Alert", "ImpactLedgerEntry", "PosApiKey", "PosReceipt",
]
