"""The models, tested as pure functions."""
from __future__ import annotations

import datetime as dt

import pytest

from app.ml.discount import suggest_discount
from app.ml.forecasting import ForecastPoint, ForecastResult, forecast_demand, to_series
from app.ml.matching import MatchListing, MatchRecipient, MatchRejection, rank_matches, score_match
from app.ml.reorder import recommend_reorder
from app.ml.risk import band_for, score_batch
from app.services import recovery as cascade
from app.services.csv_import import parse_csv
from app.services.geo import haversine_km
from app.services.impact import LedgerRow, summarise, value_of, weekly_series
from app.services.routing import RouteStop, plan_route
from app.services.taxonomy import classify, get_category

TODAY = dt.date.today()


def steady_history(days: int = 120, mean: float = 20.0, weekend_lift: float = 6.0):
    """Deterministic history: no randomness, so no flaky assertions."""
    rows = []
    for index in range(days, 0, -1):
        day = TODAY - dt.timedelta(days=index)
        value = mean + (weekend_lift if day.weekday() >= 5 else 0.0)
        value += 1.5 * ((index % 3) - 1)  # small repeatable wobble
        rows.append((day, max(0.0, value)))
    return rows


def flat_forecast(value: float, days: int = 7) -> ForecastResult:
    return ForecastResult(
        points=[ForecastPoint(TODAY + dt.timedelta(days=i), value, value, value)
                for i in range(days)],
        backend="test", mae=1.0, mape=5.0, history_days=90,
    )


# ------------------------------------------------------------- forecasting

def test_series_fills_missing_days_with_zero():
    history = [(TODAY - dt.timedelta(days=4), 10.0), (TODAY, 12.0)]
    days, values = to_series(history)
    assert len(days) == 5
    assert list(values) == [10.0, 0.0, 0.0, 0.0, 12.0]


def test_duplicate_days_are_summed():
    history = [(TODAY, 5.0), (TODAY, 7.0)]
    _, values = to_series(history)
    assert list(values) == [12.0]


def test_ridge_learns_the_weekly_shape():
    result = forecast_demand(steady_history(), horizon=7)
    assert result.backend == "ridge"
    assert result.mape is not None and result.mape < 20
    weekend = [p.predicted for p in result.points if p.target_date.weekday() >= 5]
    weekday = [p.predicted for p in result.points if p.target_date.weekday() < 5]
    assert min(weekend) > max(weekday), "weekend demand should be higher"


def test_intervals_widen_with_the_horizon():
    result = forecast_demand(steady_history(), horizon=7)
    spreads = [p.upper - p.lower for p in result.points]
    assert spreads[-1] >= spreads[0]


def test_short_history_falls_back_to_naive():
    result = forecast_demand(steady_history(days=5), horizon=3)
    assert result.backend == "naive"
    assert any("history" in note for note in result.notes)


def test_no_history_predicts_zero_without_crashing():
    result = forecast_demand([], horizon=3)
    assert result.backend == "naive"
    assert result.total == 0.0
    assert len(result.points) == 3


def test_forecast_is_never_negative():
    falling = [(TODAY - dt.timedelta(days=i), max(0.0, i - 60.0)) for i in range(90, 0, -1)]
    result = forecast_demand(falling, horizon=14)
    assert all(p.predicted >= 0 for p in result.points)
    assert all(p.lower >= 0 for p in result.points)


# -------------------------------------------------------------------- risk

def test_risk_rises_as_the_date_approaches():
    scores = [
        score_batch(category="bakery", days_to_expiry=days, stock_on_hand=100,
                    forecast=flat_forecast(10), unit_price=50).score
        for days in (4, 3, 2, 1)
    ]
    assert scores == sorted(scores), f"risk should not fall as expiry nears: {scores}"


def test_risk_rises_with_surplus():
    low = score_batch(category="bakery", days_to_expiry=2, stock_on_hand=25,
                      forecast=flat_forecast(10)).score
    high = score_batch(category="bakery", days_to_expiry=2, stock_on_hand=200,
                       forecast=flat_forecast(10)).score
    assert high > low


def test_stock_that_will_sell_is_not_flagged():
    assessment = score_batch(category="bakery", days_to_expiry=2, stock_on_hand=10,
                             forecast=flat_forecast(40))
    assert assessment.projected_surplus == 0
    assert assessment.band == "low"
    assert "sells all" in assessment.explanation


def test_long_dated_stock_is_not_called_surplus():
    """A 210 day shelf life must not look like surplus to a 7 day forecast."""
    assessment = score_batch(category="grains_staples", days_to_expiry=210,
                             stock_on_hand=4, forecast=flat_forecast(0.4))
    assert assessment.projected_surplus == 0
    assert assessment.score < 10


def test_expired_stock_is_critical_and_routed_to_recovery():
    assessment = score_batch(category="dairy", days_to_expiry=-1, stock_on_hand=8,
                             forecast=flat_forecast(5))
    assert assessment.score == 100
    assert assessment.band == "critical"
    assert assessment.recommended_action == "assess_recovery"


def test_empty_batch_scores_zero():
    assessment = score_batch(category="dairy", days_to_expiry=1, stock_on_hand=0,
                             forecast=flat_forecast(5))
    assert assessment.score == 0


def test_perishable_outranks_durable_on_equal_pressure():
    perishable = score_batch(category="dairy", days_to_expiry=1, stock_on_hand=100,
                             forecast=flat_forecast(5)).score
    durable = score_batch(category="packaged", days_to_expiry=1, stock_on_hand=100,
                          forecast=flat_forecast(5)).score
    assert perishable > durable


def test_bands_follow_thresholds():
    assert band_for(95) == "critical"
    assert band_for(75) == "high"
    assert band_for(50) == "medium"
    assert band_for(10) == "low"


# ---------------------------------------------------------------- markdown

@pytest.mark.parametrize("risk,hours,price,cost,stock,baseline", [
    (90, 4, 60, 30, 40, 8), (75, 20, 60, 30, 20, 6), (50, 70, 45, 25, 12, 5),
    (95, 2, 200, 150, 30, 10), (60, 40, 30, 28, 15, 3),
])
def test_markdown_never_loses_money_against_full_price(risk, hours, price, cost,
                                                       stock, baseline):
    result = suggest_discount(
        risk_score=risk, hours_to_expiry=hours, unit_price=price, unit_cost=cost,
        stock_on_hand=stock, baseline_demand=baseline, category="bakery",
    )
    if result.applied:
        assert result.expected_revenue >= result.revenue_without_discount - 1e-6


def test_markdown_respects_the_cost_floor():
    result = suggest_discount(
        risk_score=95, hours_to_expiry=2, unit_price=40, unit_cost=38,
        stock_on_hand=10, baseline_demand=2, category="fruits_veg",
    )
    if result.applied:
        assert result.suggested_price >= 38 * 0.55 - 1e-6


def test_no_markdown_once_the_date_has_passed():
    result = suggest_discount(
        risk_score=100, hours_to_expiry=0, unit_price=60, unit_cost=20,
        stock_on_hand=10, baseline_demand=2, category="bakery",
    )
    assert not result.applied
    assert "recovery" in result.rationale


def test_low_risk_is_left_at_full_price():
    result = suggest_discount(
        risk_score=10, hours_to_expiry=400, unit_price=60, unit_cost=20,
        stock_on_hand=10, baseline_demand=9, category="packaged",
    )
    assert result.discount_pct == 0


# ----------------------------------------------------------------- reorder

def test_reorder_cuts_an_over_order():
    advice = recommend_reorder(
        forecast=flat_forecast(31), current_stock=12, category="bakery",
        shelf_life_days=1, unit_cost=28, previous_order_quantity=50,
    )
    assert advice.recommended_quantity < 50
    assert advice.expected_saving_inr > 0
    assert "not 50" in advice.rationale


def test_reorder_respects_storage_capacity():
    advice = recommend_reorder(
        forecast=flat_forecast(500), current_stock=0, category="grains_staples",
        shelf_life_days=200, storage_capacity=120,
    )
    assert advice.recommended_quantity <= 120


def test_perishables_get_a_thinner_buffer():
    perishable = recommend_reorder(forecast=flat_forecast(20), current_stock=0,
                                   category="cooked_meals", shelf_life_days=1)
    durable = recommend_reorder(forecast=flat_forecast(20), current_stock=0,
                                category="grains_staples", shelf_life_days=200)
    assert perishable.service_level <= durable.service_level


# ---------------------------------------------------------------- matching

def _listing(**kwargs) -> MatchListing:
    start = dt.datetime.combine(TODAY, dt.time(12, 0))
    base = dict(category="bakery", quantity=20, weight_kg=10.0, latitude=18.52,
                longitude=73.85, pickup_start=start,
                pickup_end=start + dt.timedelta(hours=2), donor_org_id=1)
    base.update(kwargs)
    return MatchListing(**base)


def _recipient(**kwargs) -> MatchRecipient:
    base = dict(org_id=2, name="Test NGO", latitude=18.53, longitude=73.86,
                accepted_categories=["bakery"], daily_capacity_meals=100,
                has_own_transport=True, service_radius_km=15,
                operating_hours={d: ["00:00", "23:59"] for d in
                                 ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]})
    base.update(kwargs)
    return MatchRecipient(**base)


def test_cold_chain_is_a_hard_filter():
    outcome = score_match(_listing(category="dairy", requires_cold_chain=True),
                          _recipient(has_cold_storage=False))
    assert isinstance(outcome, MatchRejection)
    assert "cold storage" in outcome.reason


def test_recipient_outside_radius_is_rejected():
    outcome = score_match(_listing(), _recipient(latitude=19.9, longitude=74.9))
    assert isinstance(outcome, MatchRejection)
    assert "radius" in outcome.reason


def test_category_the_recipient_refuses_is_rejected():
    outcome = score_match(_listing(category="meat_seafood"),
                          _recipient(accepted_categories=["bakery"]))
    assert isinstance(outcome, MatchRejection)


def test_vegetarian_kitchen_never_receives_meat():
    outcome = score_match(_listing(category="meat_seafood", contains_meat=True),
                          _recipient(accepted_categories=[], vegetarian_only=True))
    assert isinstance(outcome, MatchRejection)
    assert "vegetarian" in outcome.reason


def test_donor_is_never_matched_to_itself():
    outcome = score_match(_listing(donor_org_id=2), _recipient(org_id=2))
    assert isinstance(outcome, MatchRejection)


def test_closer_recipient_outranks_a_distant_one():
    near = _recipient(org_id=2, name="Near", latitude=18.525, longitude=73.855)
    far = _recipient(org_id=3, name="Far", latitude=18.62, longitude=73.95)
    matches, _ = rank_matches(_listing(), [near, far])
    assert matches[0].recipient.name == "Near"


def test_closed_recipient_is_damped_below_an_open_one():
    morning = {d: ["06:00", "08:00"] for d in
               ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]}
    closed = _recipient(org_id=2, name="Closed", latitude=18.521, longitude=73.851,
                        operating_hours=morning)
    open_far = _recipient(org_id=3, name="Open", latitude=18.56, longitude=73.89)
    matches, _ = rank_matches(_listing(), [closed, open_far], min_score=0)
    assert matches[0].recipient.name == "Open"


# ---------------------------------------------------------------- cascade

def test_edible_food_goes_to_people():
    decision = cascade.assess(category="bakery", condition="fresh", weight_kg=10)
    assert decision.tier == "human"
    assert decision.meals > 0


def test_mouldy_food_never_reaches_an_animal():
    decision = cascade.assess(category="bakery", condition="stale", weight_kg=10,
                              days_past_expiry=2,
                              safety_checks={"mould_visible": True})
    assert decision.tier != "animal"
    assert any(r["tier"] == "animal" for r in decision.rejected_tiers)


@pytest.mark.parametrize("flag", sorted(cascade.ANIMAL_BLOCKING_FLAGS))
def test_every_animal_safety_flag_blocks_animal_feed(flag):
    decision = cascade.assess(category="bakery", condition="past_best_before",
                              weight_kg=5, days_past_expiry=1,
                              safety_checks={flag: True})
    assert decision.tier != "animal", f"{flag} should block animal feed"


@pytest.mark.parametrize("condition", ["spoiled", "contaminated"])
def test_spoiled_and_contaminated_never_reach_animals(condition):
    decision = cascade.assess(category="fruits_veg", condition=condition,
                              weight_kg=5, days_past_expiry=2)
    assert decision.tier in ("compost", "biogas", "landfill")


def test_day_old_bread_can_feed_animals():
    decision = cascade.assess(category="bakery", condition="past_best_before",
                              weight_kg=10, days_past_expiry=1)
    assert decision.tier == "animal"


def test_spoiled_dairy_goes_to_biogas_not_compost():
    decision = cascade.assess(category="dairy", condition="spoiled", weight_kg=20)
    assert decision.tier == "biogas"
    assert decision.biogas_m3 > 0 and decision.energy_kwh > 0


def test_chemical_contamination_ends_in_landfill_and_is_logged():
    decision = cascade.assess(category="packaged", condition="contaminated",
                              weight_kg=4,
                              safety_checks={"chemical_contact": True,
                                             "non_organic_packaging": True})
    assert decision.tier == "landfill"
    assert decision.co2e_avoided_kg == 0


def test_only_the_human_tier_claims_production_emissions():
    human = cascade.assess(category="meat_seafood", condition="fresh", weight_kg=10)
    biogas = cascade.assess(category="meat_seafood", condition="spoiled", weight_kg=10)
    assert human.co2e_avoided_kg > biogas.co2e_avoided_kg * 3


# ----------------------------------------------------------------- routing

def test_two_opt_is_never_worse_than_the_listing_order():
    stops = [
        RouteStop(1, "A", 18.50, 73.80), RouteStop(2, "B", 18.60, 73.95),
        RouteStop(3, "C", 18.51, 73.81), RouteStop(4, "D", 18.59, 73.94),
        RouteStop(5, "E", 18.52, 73.82),
    ]
    plan = plan_route(18.52, 73.85, stops)
    assert plan.total_distance_km <= plan.naive_distance_km + 1e-6
    assert plan.stops[0]["label"] == "Start"
    assert len(plan.stops) == 6


def test_route_warns_when_the_load_exceeds_the_vehicle():
    stops = [RouteStop(1, "A", 18.5, 73.8, weight_kg=150),
             RouteStop(2, "B", 18.6, 73.9, weight_kg=150)]
    plan = plan_route(18.52, 73.85, stops, vehicle_capacity_kg=200)
    assert any("two trips" in w for w in plan.warnings)


def test_stops_without_coordinates_are_reported_not_dropped_silently():
    stops = [RouteStop(1, "A", 18.5, 73.8), RouteStop(2, "B", None, None)]
    plan = plan_route(18.52, 73.85, stops)
    assert any("no map location" in w for w in plan.warnings)


# --------------------------------------------------------------------- CSV

def test_csv_accepts_messy_real_world_input():
    from datetime import date, timedelta

    soon = date.today() + timedelta(days=3)
    later = date.today() + timedelta(days=4)
    content = (
        "Item Name;QTY;Expiry Date;Rate;Dept\n"
        f"Bread loaves;50;{soon:%d/%m/%Y};Rs 60;bakery\n"
        f"Amul Milk;20 L;{later:%d-%m-%Y};72;dairy\n"
    ).encode()
    preview = parse_csv(content)
    assert len(preview.rows) == 2
    assert preview.rows[0].unit_price == 60


def test_csv_reports_each_bad_row_with_its_line_number():
    from datetime import date, timedelta

    bb = (date.today() + timedelta(days=10)).isoformat()
    content = (
        "name,quantity,best_before\n"
        f"Good,5,{bb}\n"
        f"Bad quantity,abc,{bb}\n"
        "Bad date,5,not-a-date\n"
        f",5,{bb}\n"
    ).encode()
    preview = parse_csv(content)
    assert len(preview.rows) == 1
    assert {e.line for e in preview.errors} == {3, 4, 5}


def test_csv_without_required_columns_is_rejected():
    preview = parse_csv(b"foo,bar\n1,2\n")
    assert not preview.rows
    assert "Missing required column" in preview.errors[0].reason


def test_csv_rejects_received_after_best_before():
    content = (b"name,quantity,best_before,received_on\n"
               b"Odd,5,2026-01-01,2026-06-01\n")
    preview = parse_csv(content)
    assert not preview.rows


# ------------------------------------------------------------------ impact

def test_only_food_eaten_by_people_counts_as_meals():
    assert value_of(10, "bakery", tier="human").meals > 0
    for tier in ("animal", "compost", "biogas", "landfill"):
        assert value_of(10, "bakery", tier=tier).meals == 0


def test_landfill_claims_nothing():
    values = value_of(10, "bakery", tier="landfill")
    assert values.co2e_avoided_kg == 0
    assert values.water_litres_saved == 0


def test_weekly_series_keeps_empty_weeks():
    rows = [LedgerRow(TODAY, "human", "bakery", 10, 20, 16, 100, 600)]
    series = weekly_series(rows, weeks=8)
    assert len(series) == 8
    assert series[-1]["rescued_kg"] == 10
    assert series[0]["rescued_kg"] == 0


def test_summary_splits_rescued_from_landfill():
    rows = [
        LedgerRow(TODAY, "human", "bakery", 10, 20, 16, 100, 600),
        LedgerRow(TODAY, "landfill", "bakery", 5, 0, 0, 0, 0),
    ]
    series = weekly_series(rows, weeks=2)
    assert series[-1]["rescued_kg"] == 10
    assert series[-1]["wasted_kg"] == 5


# ---------------------------------------------------------------- taxonomy

@pytest.mark.parametrize("name,expected", [
    ("Amul Taaza Milk 1 L", "dairy"),
    ("Bread loaves", "bakery"),
    ("Veg Biryani tray", "cooked_meals"),
    ("Basmati Rice 25 kg", "grains_staples"),
    ("Ice cream tub", "frozen"),
    ("Something unheard of", "other"),
])
def test_classification(name, expected):
    assert classify(name) == expected


def test_unknown_category_falls_back_without_raising():
    assert get_category("not-a-category").key == "other"
    assert get_category(None).key == "other"


def test_haversine_matches_a_known_distance():
    # Pune to Mumbai is about 120 km as the crow flies.
    assert 118 < haversine_km(18.5204, 73.8567, 19.0760, 72.8777) < 122


def test_haversine_returns_none_without_coordinates():
    assert haversine_km(None, 73.8, 18.5, 73.9) is None
