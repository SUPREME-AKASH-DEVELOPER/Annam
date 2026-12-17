"""Translation coverage and behaviour.

A missing key would show English text inside a Hindi interface, which is the
exact failure this suite exists to prevent.
"""
from __future__ import annotations

import datetime as dt

import pytest

from app.core.i18n import (
    DEFAULT_LANGUAGE, MESSAGES, SUPPORTED, band_label, category_label,
    get_language, missing_keys, normalise, set_language, t,
)
from app.ml.discount import suggest_discount
from app.ml.forecasting import ForecastPoint, ForecastResult
from app.ml.matching import MatchListing, MatchRecipient, MatchRejection, score_match
from app.ml.reorder import recommend_reorder
from app.ml.risk import score_batch
from app.services import recovery as cascade
from app.services.taxonomy import CATEGORIES

TODAY = dt.date.today()


@pytest.fixture(autouse=True)
def _reset_language():
    set_language(DEFAULT_LANGUAGE)
    yield
    set_language(DEFAULT_LANGUAGE)


def flat_forecast(value: float = 20.0, days: int = 7) -> ForecastResult:
    return ForecastResult(
        points=[ForecastPoint(TODAY + dt.timedelta(days=i), value, value, value)
                for i in range(days)],
        backend="ridge", mae=2.0, mape=6.0, history_days=90,
    )


def test_every_language_defines_every_key():
    assert missing_keys() == {language: [] for language in SUPPORTED
                              if language != DEFAULT_LANGUAGE}


def test_no_language_invents_keys_english_does_not_have():
    english = set(MESSAGES[DEFAULT_LANGUAGE])
    for language, table in MESSAGES.items():
        extra = set(table) - english
        assert not extra, f"{language} has keys English does not: {sorted(extra)}"


def test_every_taxonomy_category_has_a_label_in_every_language():
    for language in SUPPORTED:
        set_language(language)
        for key in CATEGORIES:
            label = category_label(key)
            assert label and not label.startswith("category."), (language, key)


def test_every_animal_safety_flag_has_a_message_in_every_language():
    for language in SUPPORTED:
        set_language(language)
        messages = cascade.animal_blocking_checks()
        assert set(messages) == set(cascade.ANIMAL_BLOCKING_FLAGS)
        for flag, message in messages.items():
            assert message and not message.startswith("check."), (language, flag)


@pytest.mark.parametrize("header,expected", [
    ("hi", "hi"), ("hi-IN", "hi"), ("en-GB", "en"),
    ("hi-IN,hi;q=0.9,en;q=0.8", "hi"),
    ("fr-FR,fr;q=0.9", "en"), ("", "en"), (None, "en"),
    ("xx,hi", "hi"),
])
def test_accept_language_parsing(header, expected):
    assert normalise(header) == expected


def test_language_is_isolated_per_context():
    set_language("hi")
    assert get_language() == "hi"
    set_language("en")
    assert get_language() == "en"


def test_unknown_key_returns_the_key_rather_than_raising():
    assert t("definitely.not.a.key") == "definitely.not.a.key"


def test_bad_placeholder_returns_the_template_rather_than_raising():
    # The template wants {days}; omitting it must not take down a request.
    assert t("days.in") == MESSAGES["en"]["days.in"]


@pytest.mark.parametrize("language", SUPPORTED)
def test_risk_explanation_is_produced_in_each_language(language):
    set_language(language)
    assessment = score_batch(
        category="bakery", days_to_expiry=1, stock_on_hand=92,
        forecast=flat_forecast(), best_before=TODAY + dt.timedelta(days=1),
        unit_price=60,
    )
    assert assessment.explanation
    assert band_label(assessment.band) in assessment.explanation


def test_hindi_risk_explanation_contains_no_english_vocabulary():
    set_language("hi")
    assessment = score_batch(
        category="bakery", days_to_expiry=1, stock_on_hand=92,
        forecast=flat_forecast(), best_before=TODAY + dt.timedelta(days=1),
    )
    for word in ("percent", "Risk is", "bakery", "tomorrow"):
        assert word not in assessment.explanation


@pytest.mark.parametrize("language", SUPPORTED)
def test_reorder_rationale_is_produced_in_each_language(language):
    set_language(language)
    advice = recommend_reorder(
        forecast=flat_forecast(), current_stock=12, category="bakery",
        shelf_life_days=1, unit_cost=28, previous_order_quantity=50,
    )
    assert advice.rationale
    assert category_label("bakery") in advice.rationale


@pytest.mark.parametrize("language", SUPPORTED)
def test_cascade_reason_is_produced_in_each_language(language):
    set_language(language)
    decision = cascade.assess(
        category="bakery", condition="stale", weight_kg=10, days_past_expiry=2,
        safety_checks={"mould_visible": True},
    )
    assert decision.tier == "compost"
    assert decision.reason == t("recovery.compost")
    animal = next(r for r in decision.rejected_tiers if r["tier"] == "animal")
    assert animal["reason"] == t("check.mould_visible")


@pytest.mark.parametrize("language", SUPPORTED)
def test_cascade_reference_is_translated(language):
    set_language(language)
    rows = cascade.cascade_reference()
    assert [row["tier"] for row in rows] == [
        "human", "animal", "compost", "biogas", "landfill"
    ]
    for row in rows:
        assert row["label"] == t(f"tier.{row['tier']}")
        assert row["description"] and not row["description"].startswith("tier.")


@pytest.mark.parametrize("language", SUPPORTED)
def test_match_rejection_is_translated(language):
    set_language(language)
    start = dt.datetime.combine(TODAY, dt.time(12, 0))
    listing = MatchListing(
        category="dairy", quantity=10, weight_kg=10, latitude=18.52,
        longitude=73.85, pickup_start=start, pickup_end=start + dt.timedelta(hours=2),
        requires_cold_chain=True, donor_org_id=1,
    )
    recipient = MatchRecipient(
        org_id=2, name="Test", latitude=18.53, longitude=73.86,
        has_cold_storage=False, service_radius_km=15,
    )
    outcome = score_match(listing, recipient)
    assert isinstance(outcome, MatchRejection)
    assert outcome.reason == t("match.reject.no_cold")


@pytest.mark.parametrize("language", SUPPORTED)
def test_markdown_rationale_is_translated(language):
    set_language(language)
    result = suggest_discount(
        risk_score=88, hours_to_expiry=6, unit_price=60, unit_cost=30,
        stock_on_hand=20, baseline_demand=4, category="bakery",
    )
    assert result.applied
    assert result.rationale
    if language == "hi":
        assert "Mark down" not in result.rationale


def test_api_honours_the_accept_language_header(client, business):
    created = client.post("/api/v1/inventory/batches", headers=business["headers"], json={
        "product": {"name": "Hindi Bread", "category": "bakery", "unit_price": 60},
        "quantity": 400,
        "best_before": (TODAY + dt.timedelta(days=1)).isoformat(),
    })
    assert created.status_code == 201

    english = client.get("/api/v1/recovery/cascade", headers=business["headers"])
    hindi = client.get("/api/v1/recovery/cascade",
                       headers={**business["headers"], "Accept-Language": "hi-IN"})
    assert english.json()["tiers"][0]["label"] == "People"
    assert hindi.json()["tiers"][0]["label"] == "लोग"
    assert hindi.headers["Content-Language"] == "hi"


def test_api_lang_query_parameter_beats_the_header(client, business):
    response = client.get(
        "/api/v1/recovery/cascade?lang=hi",
        headers={**business["headers"], "Accept-Language": "en-GB"},
    )
    assert response.json()["tiers"][0]["label"] == "लोग"


def test_language_does_not_leak_between_requests(client, business):
    client.get("/api/v1/recovery/cascade?lang=hi", headers=business["headers"])
    response = client.get("/api/v1/recovery/cascade", headers=business["headers"])
    assert response.json()["tiers"][0]["label"] == "People"
    assert response.headers["Content-Language"] == "en"


# --------------------------------------------- no English leaks in Hindi mode

ENGLISH_GIVEAWAYS = (
    "percent", "Risk is", "forecast expects", "Mark down", "Order ",
    "rescued", "meals", "kg of food", "Emissions are counted",
    "First rescue", "Zero waste", "Full cascade", "bread and bakery",
    "People", "Animals", "Compost", "Biogas", "Landfill",
)


def _walk(value):
    """Yield every string in a nested response body."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item)


def _english_leaks(payload, allow=()):
    leaks = []
    for text in _walk(payload):
        if text in allow:
            continue
        for giveaway in ENGLISH_GIVEAWAYS:
            if giveaway in text:
                leaks.append((giveaway, text[:120]))
    return leaks


def test_hindi_impact_dashboard_has_no_english_prose(client, business):
    headers = {**business["headers"], "Accept-Language": "hi"}
    body = client.get("/api/v1/analytics/impact", headers=headers).json()
    # Keys and tier identifiers are machine values, not prose.
    payload = {
        "note": body["assumptions"]["note"],
        "badges": [{"label": b["label"], "description": b["description"]}
                   for b in body["badges"]],
        "categories": [row["label"] for row in body["by_category"]],
    }
    assert _english_leaks(payload) == []


def test_hindi_certificate_has_no_english_prose(client, business):
    headers = {**business["headers"], "Accept-Language": "hi"}
    body = client.get("/api/v1/analytics/certificate", headers=headers).json()
    assert _english_leaks({"statement": body["statement"]}) == []


def test_hindi_cascade_has_no_english_prose(client, business):
    headers = {**business["headers"], "Accept-Language": "hi"}
    body = client.get("/api/v1/recovery/cascade", headers=headers).json()
    payload = {
        "labels": [row["label"] for row in body["tiers"]],
        "descriptions": [row["description"] for row in body["tiers"]],
        "rules": body["safety_rules"],
        "checks": list(body["animal_blocking_checks"].values()),
    }
    assert _english_leaks(payload) == []


def test_hindi_business_dashboard_explanations_have_no_english_prose(client, business):
    headers = {**business["headers"], "Accept-Language": "hi"}
    client.post("/api/v1/inventory/batches", headers=business["headers"], json={
        "product": {"name": "Leak Test Bread", "category": "bakery", "unit_price": 60},
        "quantity": 500,
        "best_before": (TODAY + dt.timedelta(days=1)).isoformat(),
    })
    client.post("/api/v1/jobs/nightly", headers=business["headers"])
    body = client.get("/api/v1/analytics/business", headers=headers).json()
    payload = {
        "explanations": [row["explanation"] for row in body["risk_table"]],
        "categories": [row["label"] for row in body["by_category"]],
    }
    assert _english_leaks(payload) == []
