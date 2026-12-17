"""The numpy ridge and the scikit-learn pipeline must stay the same model.

Serverless hosting cannot carry scipy and scikit-learn, so `_fit_ridge`
falls back to `_NumpyRidge`. That fallback is only honest if it computes
what the pipeline computes. These tests fit both on the same data and
compare, and they are skipped rather than failed where scikit-learn is not
installed, which is exactly the environment the fallback exists for.
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pytest

from app.ml.forecasting import (
    RIDGE_ALPHA, _build_matrix, _NumpyRidge, forecast_demand, to_series,
)

sklearn = pytest.importorskip("sklearn", reason="parity is only checkable with sklearn present")


def _sklearn_pipeline(matrix, targets):
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    model = Pipeline([
        ("scale", StandardScaler()),
        ("ridge", Ridge(alpha=RIDGE_ALPHA, random_state=None)),
    ])
    model.fit(matrix, targets)
    return model


def _history(days: int = 120):
    today = dt.date.today()
    rows = []
    for index in range(days, 0, -1):
        day = today - dt.timedelta(days=index)
        value = 20.0 + (6.0 if day.weekday() >= 5 else 0.0) + 1.5 * ((index % 3) - 1)
        rows.append((day, max(0.0, value)))
    return rows


def _design():
    days, values = to_series(_history())
    return _build_matrix(days, values)


def test_coefficients_match_sklearn():
    matrix, targets = _design()
    ours = _NumpyRidge(matrix, targets)
    theirs = _sklearn_pipeline(matrix, targets)

    np.testing.assert_allclose(ours.mean_, theirs.named_steps["scale"].mean_, rtol=1e-10)
    np.testing.assert_allclose(ours.coef_, theirs.named_steps["ridge"].coef_, rtol=1e-6, atol=1e-9)
    assert ours.intercept_ == pytest.approx(
        float(theirs.named_steps["ridge"].intercept_), rel=1e-9
    )


def test_predictions_match_sklearn():
    matrix, targets = _design()
    ours = _NumpyRidge(matrix, targets)
    theirs = _sklearn_pipeline(matrix, targets)
    np.testing.assert_allclose(
        ours.predict(matrix), theirs.predict(matrix), rtol=1e-6, atol=1e-9
    )


def test_a_constant_column_is_left_alone_not_divided_by_zero():
    """StandardScaler keeps a zero variance column; dividing would give inf."""
    matrix = np.column_stack([
        np.linspace(0.0, 10.0, 40),
        np.full(40, 3.0),          # constant: standard deviation is zero
    ])
    targets = np.linspace(1.0, 5.0, 40)

    ours = _NumpyRidge(matrix, targets)
    theirs = _sklearn_pipeline(matrix, targets)

    assert np.isfinite(ours.predict(matrix)).all()
    np.testing.assert_allclose(
        ours.predict(matrix), theirs.predict(matrix), rtol=1e-6, atol=1e-9
    )


def test_the_whole_forecast_is_unchanged_without_sklearn(monkeypatch):
    """Hide sklearn from the importer and the forecast must still be ridge,
    with the same numbers to four decimal places."""
    with_sklearn = forecast_demand(_history(), horizon=7)

    import builtins
    real_import = builtins.__import__

    def no_sklearn(name, *args, **kwargs):
        if name.startswith("sklearn"):
            raise ImportError("hidden by the test")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_sklearn)
    without_sklearn = forecast_demand(_history(), horizon=7)
    monkeypatch.undo()

    assert without_sklearn.backend == with_sklearn.backend
    assert len(without_sklearn.points) == len(with_sklearn.points)
    for ours, theirs in zip(without_sklearn.points, with_sklearn.points):
        assert ours.predicted == pytest.approx(theirs.predicted, abs=1e-4)
        assert ours.lower == pytest.approx(theirs.lower, abs=1e-4)
        assert ours.upper == pytest.approx(theirs.upper, abs=1e-4)
    if with_sklearn.mae is not None:
        assert without_sklearn.mae == pytest.approx(with_sklearn.mae, abs=1e-4)
