"""Seed Annam with a believable Pune food rescue network.

Running this gives every screen real data on first load: a bakery with four
months of sales history, stock at every level of risk, NGOs with different
capabilities, a working donation already booked, eight weeks of impact, and
partners for all four rungs of the recovery cascade.

    python -m scripts.seed              # build it
    python -m scripts.seed --reset      # drop everything first

Demo sign ins are printed at the end.
"""
from __future__ import annotations

import argparse
import math
import random
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.base import Base, utcnow  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.models.enums import (  # noqa: E402
    BatchStatus, InventorySource, ListingStatus, OrgKind, PickupStatus,
    RecoveryTier, UserRole,
)
from app.models.inventory import InventoryBatch, Product, SalesRecord  # noqa: E402
from app.models.organization import Organization, User  # noqa: E402
from app.models.recovery import ImpactLedgerEntry, RecoveryRecord  # noqa: E402
from app.models.surplus import Pickup, SurplusListing  # noqa: E402
from app.services import engine as annam_engine  # noqa: E402
from app.services.impact import value_of  # noqa: E402
from app.services.taxonomy import get_category  # noqa: E402

RNG = random.Random(20261112)
TODAY = date.today()
PASSWORD = "Annam@2026"

ALL_DAY = {d: ["08:00", "21:00"] for d in
           ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]}
DAYTIME = {d: ["09:00", "18:00"] for d in
           ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]}
EVENING = {d: ["16:00", "23:00"] for d in
           ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]}


# ---------------------------------------------------------------- the cast

BUSINESSES = [
    # name, subtype, lat, lon, area, storage units
    ("Sharma Bakery", "bakery", 18.5204, 73.8567, "MG Road, Pune", 600),
    ("FreshMart Supermarket", "supermarket", 18.5679, 73.9143, "Viman Nagar, Pune", 4000),
    ("Spice Route Restaurant", "restaurant", 18.5089, 73.8278, "Kothrud, Pune", 400),
    ("Campus Canteen", "canteen", 18.5362, 73.8156, "Shivajinagar, Pune", 300),
    ("City Bakery", "bakery", 18.4958, 73.8685, "Swargate, Pune", 500),
    ("Hotel Sunshine", "hotel", 18.5590, 73.7868, "Baner, Pune", 900),
    ("GreenGrocer", "grocery", 18.5018, 73.8636, "Camp, Pune", 700),
]

NGOS = [
    # name, subtype, lat, lon, capacity, cold, transport, radius, categories, hours
    ("Hope Foundation", "ngo", 18.5380, 73.8650, 240, False, True, 12,
     ["bakery", "fruits_veg", "cooked_meals", "grains_staples"], ALL_DAY),
    ("Annapurna Community Kitchen", "community_kitchen", 18.4800, 73.9100, 600,
     False, False, 15, ["cooked_meals", "bakery", "grains_staples"], EVENING),
    ("City Food Bank", "food_bank", 18.5600, 73.8900, 1200, True, True, 25,
     [], DAYTIME),
    ("Seva Trust", "ngo", 18.5100, 73.8400, 180, False, False, 10,
     ["bakery", "dairy", "fruits_veg"], ALL_DAY),
    ("Green Hands Collective", "ngo", 18.5950, 73.7600, 150, True, True, 18,
     ["fruits_veg", "dairy", "packaged"], DAYTIME),
]

PARTNERS = [
    ("Kothrud Gaushala", "animal_shelter", 18.5020, 73.8070, "Kothrud, Pune"),
    ("Hadapsar Animal Care", "animal_shelter", 18.5089, 73.9260, "Hadapsar, Pune"),
    ("Pune Compost Yard", "compost_yard", 18.6100, 73.8200, "Pimple Saudagar, Pune"),
    ("Baner Biogas Plant", "biogas_plant", 18.5630, 73.7760, "Baner, Pune"),
]

# name, category, unit, unit_weight_kg, shelf_life, cost, price, base demand, weekend lift
CATALOGUE = [
    ("Bread loaves", "bakery", "pcs", 0.40, 2, 26, 45, 20.0, 7.0),
    ("Amul Taaza Milk 1 L", "dairy", "L", 1.00, 4, 58, 72, 14.0, 3.0),
    ("Paneer 200 g", "dairy", "pcs", 0.20, 5, 70, 95, 6.0, 2.5),
    ("Curd 400 g", "dairy", "pcs", 0.40, 7, 28, 45, 9.0, 2.0),
    ("Basmati Rice 25 kg", "grains_staples", "bag", 25.0, 240, 1450, 1800, 0.4, 0.2),
    ("Butter croissants", "bakery", "pcs", 0.09, 2, 18, 40, 16.0, 9.0),
    ("Chocolate cake slices", "bakery", "pcs", 0.12, 3, 32, 70, 11.0, 6.0),
    ("Veg puffs", "bakery", "pcs", 0.10, 1, 12, 25, 24.0, 8.0),
    ("Tomatoes", "fruits_veg", "kg", 1.00, 5, 22, 40, 7.0, 2.0),
    ("Bananas", "fruits_veg", "dozen", 1.20, 4, 35, 60, 5.0, 2.0),
]


def weekday_multiplier(day: date, weekend_lift: float, base: float) -> float:
    if base <= 0:
        return 1.0
    return 1.0 + (weekend_lift / base if day.weekday() >= 5 else 0.0)


def reset_database() -> None:
    Base.metadata.drop_all(bind=engine)
    print("Dropped every table.")


def build(session) -> dict:
    # ------------------------------------------------------------ tenants
    organizations = {}

    for name, subtype, lat, lon, area, capacity in BUSINESSES:
        org = Organization(
            name=name, kind=OrgKind.BUSINESS.value, subtype=subtype,
            address=area, city="Pune", pincode="411001",
            latitude=lat, longitude=lon,
            phone=f"+9120{RNG.randint(10000000, 99999999)}",
            storage_capacity_units=capacity, operating_hours=ALL_DAY,
            reliability_score=round(RNG.uniform(0.78, 0.97), 2),
            is_verified=True, fssai_licence=f"1{RNG.randint(10**10, 10**11 - 1)}",
        )
        session.add(org)
        organizations[name] = org

    for (name, subtype, lat, lon, capacity, cold, transport, radius,
         categories, hours) in NGOS:
        org = Organization(
            name=name, kind=OrgKind.NGO.value, subtype=subtype,
            address=f"{name}, Pune", city="Pune", latitude=lat, longitude=lon,
            phone=f"+9120{RNG.randint(10000000, 99999999)}",
            accepted_categories=categories, daily_capacity_meals=capacity,
            has_cold_storage=cold, has_own_transport=transport,
            service_radius_km=radius, operating_hours=hours,
            reliability_score=round(RNG.uniform(0.80, 0.96), 2), is_verified=True,
        )
        session.add(org)
        organizations[name] = org

    for name, subtype, lat, lon, area in PARTNERS:
        org = Organization(
            name=name, kind=OrgKind.RECOVERY_PARTNER.value, subtype=subtype,
            address=area, city="Pune", latitude=lat, longitude=lon,
            phone=f"+9120{RNG.randint(10000000, 99999999)}",
            operating_hours=DAYTIME, is_verified=True,
        )
        session.add(org)
        organizations[name] = org

    session.flush()

    # -------------------------------------------------------------- people
    accounts = [
        ("akash@sharmabakery.in", "Akash Sharma", UserRole.OWNER.value, "Sharma Bakery"),
        ("staff@sharmabakery.in", "Priya Patil", UserRole.STAFF.value, "Sharma Bakery"),
        ("manager@freshmart.in", "Rohan Mehta", UserRole.OWNER.value,
         "FreshMart Supermarket"),
        ("coordinator@hopefoundation.org", "Meera Joshi",
         UserRole.NGO_COORDINATOR.value, "Hope Foundation"),
        ("ravi@hopefoundation.org", "Ravi Kumar", UserRole.VOLUNTEER.value,
         "Hope Foundation"),
        ("kitchen@annapurna.org", "Sunita Rao", UserRole.NGO_COORDINATOR.value,
         "Annapurna Community Kitchen"),
    ]
    for email, full_name, role, org_name in accounts:
        session.add(User(
            email=email, password_hash=hash_password(PASSWORD), full_name=full_name,
            role=role, organization_id=organizations[org_name].id,
            phone=f"+9198{RNG.randint(10000000, 99999999)}",
            notification_preferences={"email": True, "web_push": True,
                                      "telegram": False},
        ))

    # The platform administrator belongs to no tenant. That is the point:
    # the console reads across organisations, so an admin that sat inside
    # one of them would blur the boundary the rest of the API enforces.
    session.add(User(
        email="admin@annam.in", password_hash=hash_password(PASSWORD),
        full_name="Annam Admin", role=UserRole.ADMIN.value,
        organization_id=None,
        phone=f"+9198{RNG.randint(10000000, 99999999)}",
        notification_preferences={"email": True, "web_push": True,
                                  "telegram": False},
    ))
    session.flush()

    # ----------------------------------------------- catalogue and history
    bakery = organizations["Sharma Bakery"]
    products = {}
    for (name, category, unit, weight, shelf_life, cost, price,
         base, weekend_lift) in CATALOGUE:
        spec = get_category(category)
        product = Product(
            organization_id=bakery.id, name=name, category=category, unit=unit,
            unit_weight_kg=weight, shelf_life_days=shelf_life, storage=spec.storage,
            unit_cost=cost, unit_price=price,
            sku=f"SB-{abs(hash(name)) % 9000 + 1000}",
        )
        session.add(product)
        products[name] = (product, base, weekend_lift)
    session.flush()

    history_days = 150
    for name, (product, base, weekend_lift) in products.items():
        for offset in range(history_days, 0, -1):
            day = TODAY - timedelta(days=offset)
            seasonal = weekday_multiplier(day, weekend_lift, base)
            trend = 1.0 + 0.0012 * (history_days - offset)
            festival = 1.35 if day.month == 11 and day.day in (1, 2, 3) else 1.0
            expected = base * seasonal * trend * festival
            sold = max(0.0, RNG.gauss(expected, max(0.6, expected * 0.16)))
            sold = round(sold, 1) if base < 2 else float(round(sold))

            spoil_rate = 0.07 if get_category(product.category).perishability_weight > 0.7 else 0.02
            wasted = round(max(0.0, RNG.gauss(expected * spoil_rate, expected * 0.03)), 1)
            donated = round(wasted * 0.55, 1)
            wasted = round(wasted - donated, 1)

            session.add(SalesRecord(
                organization_id=bakery.id, product_id=product.id, record_date=day,
                quantity_sold=sold, quantity_wasted=wasted,
                quantity_donated=donated,
                revenue=round(sold * product.unit_price, 2),
                is_holiday=1 if festival > 1 else 0,
                footfall=int(RNG.gauss(320, 60)),
            ))
    session.flush()

    # ------------------------------------------------- stock on hand today
    # Chosen so the dashboard shows the full range from critical to low.
    # Several lines are deliberately over ordered, because that is the
    # situation Annam exists to catch.
    stock_plan = [
        ("Bread loaves", 92, 1),
        ("Amul Taaza Milk 1 L", 78, 2),
        ("Veg puffs", 44, 0),
        ("Butter croissants", 70, 1),
        ("Chocolate cake slices", 38, 2),
        ("Paneer 200 g", 34, 3),
        ("Tomatoes", 31, 3),
        ("Bananas", 16, 2),
        ("Curd 400 g", 26, 6),
        ("Basmati Rice 25 kg", 4, 210),
    ]
    for name, quantity, days_left in stock_plan:
        product, _, _ = products[name]
        session.add(InventoryBatch(
            organization_id=bakery.id, product_id=product.id,
            quantity=quantity, initial_quantity=quantity, unit=product.unit,
            received_on=TODAY - timedelta(days=max(0, product.shelf_life_days - days_left)),
            best_before=TODAY + timedelta(days=days_left),
            storage_location=RNG.choice(["Front shelf", "Cold room", "Back rack"]),
            source=RNG.choice([InventorySource.MANUAL.value, InventorySource.SCAN.value,
                               InventorySource.CSV.value]),
            status=BatchStatus.ACTIVE.value,
        ))
    session.flush()

    # ------------------------------------------- eight weeks of real impact
    donor_names = [b[0] for b in BUSINESSES]
    ngo_names = [n[0] for n in NGOS]
    tiers = [RecoveryTier.HUMAN.value] * 24 + [RecoveryTier.ANIMAL.value] * 4 + \
            [RecoveryTier.COMPOST.value] * 3 + [RecoveryTier.BIOGAS.value] * 2 + \
            [RecoveryTier.LANDFILL.value]

    for offset in range(56, 0, -1):
        day = TODAY - timedelta(days=offset)
        # The whole point of the product is that waste falls over time.
        improvement = 1.0 - 0.006 * (56 - offset)
        for donor_name in donor_names:
            if RNG.random() > 0.62:
                continue
            donor = organizations[donor_name]
            recipient = organizations[RNG.choice(ngo_names)]
            category = RNG.choice(
                ["bakery", "dairy", "fruits_veg", "cooked_meals", "grains_staples"]
            )
            weight = round(max(1.0, RNG.gauss(22, 9) * improvement), 2)
            tier = RNG.choice(tiers)
            values = value_of(weight, category, tier=tier)

            session.add(ImpactLedgerEntry(
                organization_id=donor.id, counterparty_org_id=recipient.id,
                entry_date=day, tier=tier, category=category,
                weight_kg=values.weight_kg, meals=values.meals,
                co2e_avoided_kg=values.co2e_avoided_kg,
                water_litres_saved=values.water_litres_saved,
                value_inr=values.value_inr, source_type="pickup",
                created_at=utcnow(),
            ))
            if tier == RecoveryTier.HUMAN.value:
                session.add(ImpactLedgerEntry(
                    organization_id=recipient.id, counterparty_org_id=donor.id,
                    entry_date=day, tier=tier, category=category,
                    weight_kg=values.weight_kg, meals=values.meals,
                    co2e_avoided_kg=values.co2e_avoided_kg,
                    water_litres_saved=values.water_litres_saved,
                    value_inr=values.value_inr, source_type="pickup",
                    created_at=utcnow(),
                ))
    session.flush()

    # ------------------------------------------------ recovery cascade log
    cascade_examples = [
        ("Kothrud Gaushala", RecoveryTier.ANIMAL.value, "past_best_before",
         12.0, "bakery", "Day old bread, sound and unspoiled."),
        ("Pune Compost Yard", RecoveryTier.COMPOST.value, "spoiled",
         9.5, "fruits_veg", "Mould seen, so it never went near an animal."),
        ("Baner Biogas Plant", RecoveryTier.BIOGAS.value, "spoiled",
         18.0, "dairy", "Soured milk, digested into gas instead of binned."),
    ]
    for partner_name, tier, condition, weight, category, reason in cascade_examples:
        spec = get_category(category)
        session.add(RecoveryRecord(
            organization_id=bakery.id, partner_org_id=organizations[partner_name].id,
            tier=tier, condition=condition, quantity=weight, weight_kg=weight,
            reason=reason, rejected_tiers=[{"tier": "human", "reason": "past its date"}],
            safety_checks={"mould_visible": condition == "spoiled"},
            compost_kg=weight * spec.compost_yield_ratio if tier == "compost" else 0.0,
            biogas_m3=weight * spec.biogas_m3_per_kg if tier == "biogas" else 0.0,
            energy_kwh=(weight * spec.biogas_m3_per_kg * 6.0) if tier == "biogas" else 0.0,
            co2e_avoided_kg=value_of(weight, category, tier=tier).co2e_avoided_kg,
            recorded_on=TODAY - timedelta(days=RNG.randint(1, 20)),
        ))

    # ------------------------------------------------------- live listings
    tonight = datetime.combine(TODAY, time(18, 0))
    live = [
        ("Sharma Bakery", "20 bread loaves", "bakery", 20, "pcs", 8.0, 1,
         tonight, tonight + timedelta(hours=2)),
        ("Spice Route Restaurant", "15 kg veg biryani", "cooked_meals", 15, "kg",
         15.0, 0, tonight + timedelta(hours=3), tonight + timedelta(hours=4)),
        ("FreshMart Supermarket", "30 litres milk", "dairy", 30, "L", 30.0, 2,
         tonight + timedelta(hours=14), tonight + timedelta(hours=16)),
        ("GreenGrocer", "12 kg mixed fruit", "fruits_veg", 12, "kg", 12.0, 1,
         tonight + timedelta(hours=1), tonight + timedelta(hours=3)),
        ("Hotel Sunshine", "25 portions dal and rice", "cooked_meals", 25, "pcs",
         12.5, 0, tonight + timedelta(hours=2), tonight + timedelta(hours=4)),
        ("Sharma Bakery", "24 butter croissants", "bakery", 24, "pcs", 2.2, 1,
         tonight + timedelta(hours=1), tonight + timedelta(hours=3)),
        ("City Bakery", "18 cake slices", "bakery", 18, "pcs", 2.2, 2,
         tonight + timedelta(hours=2), tonight + timedelta(hours=5)),
    ]
    listings = []
    for (donor_name, title, category, quantity, unit, weight, days_left,
         start, end) in live:
        donor = organizations[donor_name]
        spec = get_category(category)
        listing = SurplusListing(
            organization_id=donor.id, title=title, category=category,
            description=f"Surplus from {donor_name}, in good condition.",
            quantity=quantity, unit=unit, weight_kg=weight,
            best_before=TODAY + timedelta(days=days_left),
            requires_cold_chain=spec.requires_cold_chain, is_cooked=spec.is_cooked,
            pickup_start=start, pickup_end=end,
            pickup_address=f"{donor.name}, {donor.address}",
            latitude=donor.latitude, longitude=donor.longitude,
            status=ListingStatus.PUBLISHED.value,
            notify_channels=["email", "web_push"], published_at=utcnow(),
        )
        session.add(listing)
        listings.append(listing)
    session.flush()

    # One already booked, so the pickups screen is not empty on first load.
    booked = listings[0]
    hope = organizations["Hope Foundation"]
    booked.status = ListingStatus.RESERVED.value
    session.add(Pickup(
        listing_id=booked.id, donor_org_id=booked.organization_id,
        recipient_org_id=hope.id, scheduled_start=booked.pickup_start,
        scheduled_end=booked.pickup_end, status=PickupStatus.SCHEDULED.value,
        custody_log=[{"at": utcnow().isoformat(), "event": "booked",
                      "by": "Meera Joshi", "organisation": hope.name}],
    ))
    session.flush()

    # Shortlist every live listing, so the match column is populated.
    for listing in listings:
        annam_engine.match_listing(session, listing, persist=True)

    return organizations


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the Annam demo data.")
    parser.add_argument("--reset", action="store_true",
                        help="Drop every table before seeding.")
    parser.add_argument("--skip-scoring", action="store_true",
                        help="Do not run the nightly batch after seeding.")
    args = parser.parse_args()

    if args.reset:
        reset_database()
    Base.metadata.create_all(bind=engine)

    session = SessionLocal()
    try:
        existing = session.execute(select(Organization).limit(1)).scalar_one_or_none()
        if existing is not None and not args.reset:
            print("Data is already present. Run with --reset to rebuild it.")
            return

        organizations = build(session)
        session.commit()
        print(f"Created {len(organizations)} organisations.")

        if not args.skip_scoring:
            print("Running the nightly batch: forecasting, scoring and alerts ...")
            report = annam_engine.nightly_run(session)
            session.commit()
            print(
                f"  scored {report['batches_scored']} batches, "
                f"{report['high_risk']} at high risk, "
                f"{report['expiry_alerts']} expiry alerts, "
                f"{report['reorder_recommendations']} reorder tips, "
                f"in {report['duration_seconds']}s"
            )
            if report["errors"]:
                print("  the batch reported errors:")
                for failure in report["errors"]:
                    print(f"    organisation {failure['organization_id']}: "
                          f"{failure['error']}")
                raise SystemExit(
                    "Seeding stopped: the nightly batch did not run cleanly."
                )
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    print("\n  Annam is seeded. Sign in with:")
    print(f"    Business  akash@sharmabakery.in            {PASSWORD}")
    print(f"    NGO       coordinator@hopefoundation.org   {PASSWORD}")
    print(f"    Admin     admin@annam.in                   {PASSWORD}")


if __name__ == "__main__":
    main()
