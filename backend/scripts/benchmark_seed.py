"""Build a large dataset so performance work is measured, not guessed.

    DATABASE_URL=sqlite:///./annam_bench.db python -m scripts.benchmark_seed

Always point DATABASE_URL at a throwaway database. The script assumes it
owns every row it finds, so running it over the demo data would collide
with it.

Writes through SQLAlchemy Core bulk inserts, which is the only way to put
a few hundred thousand rows into SQLite in a sensible time.
"""
from __future__ import annotations

import argparse
import random
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import insert, select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.base import Base, utcnow  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.models.enums import (  # noqa: E402
    BatchStatus, ListingStatus, OrgKind, PickupStatus, RecoveryTier, UserRole,
)
from app.models.inventory import InventoryBatch, Product, SalesRecord  # noqa: E402
from app.models.organization import Organization, User  # noqa: E402
from app.models.recovery import ImpactLedgerEntry  # noqa: E402
from app.models.surplus import ListingMatch, Pickup, SurplusListing  # noqa: E402
from app.services.impact import value_of  # noqa: E402
from app.services.taxonomy import CATEGORIES, get_category  # noqa: E402

RNG = random.Random(4242)
TODAY = date.today()
ALL_DAY = {d: ["06:00", "23:00"] for d in
           ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]}
CATEGORY_KEYS = [k for k in CATEGORIES if k != "other"]


def chunked(rows, size=5000):
    for index in range(0, len(rows), size):
        yield rows[index:index + size]


def bulk(session, model, rows):
    if not rows:
        return
    for part in chunked(rows):
        session.execute(insert(model.__table__), part)
    session.flush()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--businesses", type=int, default=40)
    parser.add_argument("--ngos", type=int, default=25)
    parser.add_argument("--products-per-business", type=int, default=20)
    parser.add_argument("--history-days", type=int, default=150)
    parser.add_argument("--ledger-days", type=int, default=120)
    args = parser.parse_args()

    started = time.perf_counter()
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        password = hash_password("Benchmark@2026")

        orgs = []
        for index in range(args.businesses):
            orgs.append(dict(
                name=f"Benchmark Business {index:03d}", kind=OrgKind.BUSINESS.value,
                subtype="supermarket", city="Pune",
                latitude=18.45 + RNG.uniform(0, 0.25), longitude=73.78 + RNG.uniform(0, 0.25),
                accepted_categories=[], daily_capacity_meals=0, has_cold_storage=True,
                has_own_transport=True, service_radius_km=15.0, operating_hours=ALL_DAY,
                storage_capacity_units=5000, reliability_score=0.9,
                is_active=True, is_verified=True,
                created_at=utcnow(), updated_at=utcnow(),
            ))
        for index in range(args.ngos):
            orgs.append(dict(
                name=f"Benchmark Kitchen {index:03d}", kind=OrgKind.NGO.value,
                subtype="ngo", city="Pune",
                latitude=18.45 + RNG.uniform(0, 0.25), longitude=73.78 + RNG.uniform(0, 0.25),
                accepted_categories=RNG.sample(CATEGORY_KEYS, RNG.randint(2, 5)),
                daily_capacity_meals=RNG.randint(80, 900),
                has_cold_storage=RNG.random() < 0.5, has_own_transport=RNG.random() < 0.6,
                service_radius_km=float(RNG.randint(8, 25)), operating_hours=ALL_DAY,
                storage_capacity_units=0, reliability_score=round(RNG.uniform(0.7, 0.98), 2),
                is_active=True, is_verified=True,
                created_at=utcnow(), updated_at=utcnow(),
            ))
        bulk(session, Organization, orgs)

        all_orgs = session.execute(
            select(Organization.id, Organization.kind, Organization.name)
            .where(Organization.name.like("Benchmark %"))
        ).all()
        business_ids = [o.id for o in all_orgs if o.kind == OrgKind.BUSINESS.value]
        ngo_ids = [o.id for o in all_orgs if o.kind == OrgKind.NGO.value]
        if not business_ids or not ngo_ids:
            raise SystemExit("No benchmark organisations were created.")

        bulk(session, User, [
            dict(email=f"bench{index}@benchmarkco.in", password_hash=password,
                 full_name=f"Benchmark User {index}", role=UserRole.OWNER.value,
                 organization_id=org_id, is_active=True,
                 notification_preferences={}, created_at=utcnow(), updated_at=utcnow())
            for index, org_id in enumerate(business_ids + ngo_ids)
        ])

        products = []
        for org_id in business_ids:
            for index in range(args.products_per_business):
                category = CATEGORY_KEYS[index % len(CATEGORY_KEYS)]
                spec = get_category(category)
                products.append(dict(
                    organization_id=org_id, name=f"Item {index:03d} org{org_id}",
                    category=category, unit="pcs", unit_weight_kg=0.5,
                    shelf_life_days=spec.default_shelf_life_days, storage=spec.storage,
                    unit_cost=30.0, unit_price=60.0, is_active=1,
                    created_at=utcnow(), updated_at=utcnow(),
                ))
        bulk(session, Product, products)

        product_rows = session.execute(
            select(Product.id, Product.organization_id, Product.category)
            .where(Product.organization_id.in_(business_ids))
        ).all()
        print(f"  organisations {len(orgs)}, products {len(product_rows)}")

        sales = []
        for product in product_rows:
            base = RNG.uniform(5, 40)
            for offset in range(args.history_days, 0, -1):
                day = TODAY - timedelta(days=offset)
                lift = 1.25 if day.weekday() >= 5 else 1.0
                sold = max(0.0, round(RNG.gauss(base * lift, base * 0.18), 1))
                sales.append(dict(
                    organization_id=product.organization_id, product_id=product.id,
                    record_date=day, quantity_sold=sold, quantity_wasted=0.0,
                    quantity_donated=0.0, revenue=sold * 60.0, is_holiday=0,
                ))
        bulk(session, SalesRecord, sales)
        print(f"  sales rows {len(sales)}")

        batches = []
        for product in product_rows:
            for _ in range(RNG.randint(1, 3)):
                quantity = float(RNG.randint(10, 200))
                batches.append(dict(
                    organization_id=product.organization_id, product_id=product.id,
                    quantity=quantity, initial_quantity=quantity, unit="pcs",
                    received_on=TODAY - timedelta(days=RNG.randint(0, 5)),
                    best_before=TODAY + timedelta(days=RNG.randint(0, 40)),
                    source="csv", status=BatchStatus.ACTIVE.value,
                    created_at=utcnow(), updated_at=utcnow(),
                ))
        bulk(session, InventoryBatch, batches)
        print(f"  batches {len(batches)}")

        ledger = []
        for offset in range(args.ledger_days, 0, -1):
            day = TODAY - timedelta(days=offset)
            for org_id in business_ids:
              for _ in range(RNG.randint(0, 6)):
                category = RNG.choice(CATEGORY_KEYS)
                tier = RNG.choices(
                    [RecoveryTier.HUMAN.value, RecoveryTier.ANIMAL.value,
                     RecoveryTier.COMPOST.value, RecoveryTier.BIOGAS.value,
                     RecoveryTier.LANDFILL.value], [70, 12, 8, 6, 4])[0]
                weight = round(RNG.uniform(2, 40), 2)
                values = value_of(weight, category, tier=tier)
                counterparty = RNG.choice(ngo_ids)
                common = dict(
                    entry_date=day, tier=tier, category=category,
                    weight_kg=values.weight_kg, meals=values.meals,
                    co2e_avoided_kg=values.co2e_avoided_kg,
                    water_litres_saved=values.water_litres_saved,
                    value_inr=values.value_inr, source_type="pickup",
                    is_sale=False, created_at=utcnow(),
                )
                ledger.append(dict(organization_id=org_id,
                                   counterparty_org_id=counterparty, **common))
                if tier == RecoveryTier.HUMAN.value:
                    ledger.append(dict(organization_id=counterparty,
                                       counterparty_org_id=org_id, **common))
        bulk(session, ImpactLedgerEntry, ledger)
        print(f"  ledger rows {len(ledger)}")

        now = datetime.now()
        listings = []
        for org_id in business_ids:
            for index in range(8):
                start = now + timedelta(hours=RNG.randint(1, 20))
                listings.append(dict(
                    organization_id=org_id, title=f"Surplus {index} org{org_id}",
                    category=RNG.choice(CATEGORY_KEYS), quantity=float(RNG.randint(5, 60)),
                    unit="pcs", weight_kg=float(RNG.randint(3, 40)),
                    best_before=TODAY + timedelta(days=RNG.randint(0, 3)),
                    requires_cold_chain=False, is_cooked=False, allergens=[],
                    pickup_start=start, pickup_end=start + timedelta(hours=3),
                    pickup_address="Benchmark Road, Pune",
                    latitude=18.45 + RNG.uniform(0, 0.25),
                    longitude=73.78 + RNG.uniform(0, 0.25),
                    status=ListingStatus.PUBLISHED.value, notify_channels=[],
                    published_at=utcnow(), created_at=utcnow(), updated_at=utcnow(),
                ))
        bulk(session, SurplusListing, listings)

        listing_rows = session.execute(
            select(SurplusListing.id, SurplusListing.organization_id,
                   SurplusListing.pickup_start, SurplusListing.pickup_end)
            .where(SurplusListing.organization_id.in_(business_ids))
        ).all()
        bulk(session, ListingMatch, [
            dict(listing_id=listing.id, recipient_org_id=RNG.choice(ngo_ids),
                 score=round(RNG.uniform(40, 99), 1), rank=rank + 1,
                 distance_km=round(RNG.uniform(0.5, 20), 2), components={},
                 explanation="Benchmark match.", status="suggested",
                 created_at=utcnow())
            for listing in listing_rows for rank in range(5)
        ])
        bulk(session, Pickup, [
            dict(listing_id=listing.id, donor_org_id=listing.organization_id,
                 recipient_org_id=RNG.choice(ngo_ids),
                 scheduled_start=listing.pickup_start, scheduled_end=listing.pickup_end,
                 status=PickupStatus.SCHEDULED.value, custody_log=[],
                 created_at=utcnow(), updated_at=utcnow())
            for listing in listing_rows[::2]
        ])
        print(f"  listings {len(listing_rows)}, matches {len(listing_rows) * 5}")

        session.commit()
    finally:
        session.close()

    print(f"  built in {time.perf_counter() - started:.1f}s")


if __name__ == "__main__":
    main()
