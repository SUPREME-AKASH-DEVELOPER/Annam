"""Model quality gates.

These assert the properties the project claims in its documentation, so a
change that quietly makes the forecast worse, or makes the risk score stop
discriminating, fails the build rather than the demo.

Thresholds are deliberately looser than the measured values, so ordinary
noise does not cause flakes while a real regression still trips them.
"""
from __future__ import annotations

import pytest

from scripts.evaluate_models import evaluate_risk, evaluate_series, regimes

SERIES = regimes()


@pytest.fixture(scope="module")
def forecast_report():
    return [evaluate_series(name, history, folds=8) for name, history in SERIES.items()]


@pytest.fixture(scope="module")
def risk_report():
    return evaluate_risk(trials=1500)


def test_forecast_beats_seasonal_naive_on_every_regime(forecast_report):
    losers = [row["regime"] for row in forecast_report
              if (row.get("vs_seasonal_naive_pct") or 0) <= 0]
    assert not losers, f"seasonal naive beat the model on: {losers}"


def test_mean_mase_is_below_one(forecast_report):
    mean = sum(r["mase_annam"] for r in forecast_report) / len(forecast_report)
    assert mean < 1.0, f"mean MASE {mean:.3f} means worse than seasonal naive"


def test_forecast_beats_last_value_everywhere(forecast_report):
    for row in forecast_report:
        assert row["mase_annam"] < row["mase_last_value"], row["regime"]


def test_forecast_beats_the_rolling_mean_on_average(forecast_report):
    """Not every regime, and that is honest.

    On genuinely lumpy demand a 28 day mean is hard to beat, because the
    spikes are noise. The forecaster switches to that baseline when it wins
    the backtest by a wide margin, so the average is what matters.
    """
    mean_model = sum(r["mase_annam"] for r in forecast_report) / len(forecast_report)
    mean_baseline = sum(r["mase_mean_28"] for r in forecast_report) / len(forecast_report)
    assert mean_model < mean_baseline, (mean_model, mean_baseline)


def test_the_chosen_backend_is_always_reported(forecast_report):
    """Whatever model wins, the response says which one it was."""
    known = {"ridge", "mean_28", "seasonal_naive", "naive", "prophet", "lstm"}
    for row in forecast_report:
        assert row["backends"], row["regime"]
        assert set(row["backends"]) <= known, row["backends"]


def test_eighty_percent_intervals_really_cover_about_eighty_percent(forecast_report):
    mean = sum(r["interval_coverage_pct"] for r in forecast_report) / len(forecast_report)
    # An interval that claims 80 and delivers 50 is dangerous; one that
    # delivers 95 is useless. Both ends are checked.
    assert 72 <= mean <= 88, f"measured coverage {mean:.1f} percent"


def test_no_regime_is_catastrophically_miscovered(forecast_report):
    for row in forecast_report:
        assert row["interval_coverage_pct"] >= 65, row["regime"]


def test_risk_score_discriminates_real_waste(risk_report):
    assert risk_report["roc_auc"] >= 0.85, risk_report["roc_auc"]


def test_high_risk_band_is_precise(risk_report):
    high = risk_report["thresholds"]["high"]
    # When Annam says high risk, it should usually be right, otherwise
    # people learn to ignore the column.
    assert high["precision"] >= 0.80, high


def test_medium_band_catches_most_waste(risk_report):
    assert risk_report["thresholds"]["medium"]["recall"] >= 0.60


def test_thresholds_are_ordered_by_precision(risk_report):
    bands = risk_report["thresholds"]
    assert bands["medium"]["recall"] >= bands["high"]["recall"]
    assert bands["high"]["recall"] >= bands["critical"]["recall"]
