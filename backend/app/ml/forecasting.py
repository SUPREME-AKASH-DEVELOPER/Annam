"""Demand forecasting.

Three backends behind one interface:

  naive    seasonal naive by weekday. Used when history is too short for
           anything else, which is the honest answer for a new shop.
  ridge    ridge regression on lag, rolling and calendar features. The
           default. Pure scikit learn, so it installs anywhere and trains
           in milliseconds per product.
  prophet  optional. Used only when the package is installed.
  lstm     optional. Used only when TensorFlow is installed and the series
           is long enough to justify it.

Every result carries the backend that produced it and an honest backtest
error, so a dashboard never shows a number without its uncertainty.
"""
from __future__ import annotations

import logging
import warnings
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)

MODEL_VERSION = "forecast-v1.2"
_Z80 = 1.2816  # 80 percent prediction interval

# How fast the interval widens with the horizon.
#
# A pure random walk would use sqrt(step), which is exponent 0.5. Measured
# across six demand regimes that over covered badly: the nominal 80 percent
# band caught 93 percent of actuals, which makes the forecast look more
# uncertain than it is and trains people to ignore the band.
#
# A sweep over both the exponent and an overall scale found that
# exponent 0.25 with scale 0.80 lands at 80.8 percent measured coverage,
# which is the number the label claims. The scale is needed because the
# backtest residual standard deviation is itself an over estimate: it is
# measured across folds that include the model's worst days.
#
# Rerun scripts/evaluate_models.py after changing anything that affects
# residuals, and expect intermittent demand to over cover: a band around a
# near zero forecast catches almost every actual zero.
_STEP_GROWTH = 0.25
_INTERVAL_SCALE = 0.80

# How much better a simple baseline must be before it replaces ridge.
BASELINE_WIN_MARGIN = 0.85

# How much better the LSTM must be before auto mode prefers it to ridge.
# A wide margin on purpose: the two models measure themselves on holdouts
# built differently, ridge by rolling origin and the LSTM on a final slice,
# so a narrow win is not evidence of a better model, and the LSTM costs
# seconds per product where ridge costs milliseconds.
LSTM_WIN_MARGIN = 0.90

# Ridge needs enough rows to see a weekly cycle plus its own lags.
RIDGE_MIN_DAYS = 21
LSTM_MIN_DAYS = 120
MAX_LAG = 14


@dataclass
class ForecastPoint:
    target_date: date
    predicted: float
    lower: float
    upper: float

    def as_dict(self) -> dict:
        return {
            "target_date": self.target_date.isoformat(),
            "predicted": round(self.predicted, 2),
            "lower": round(self.lower, 2),
            "upper": round(self.upper, 2),
        }


@dataclass
class ForecastResult:
    points: List[ForecastPoint]
    backend: str
    model_version: str = MODEL_VERSION
    mae: Optional[float] = None
    mape: Optional[float] = None
    smape: Optional[float] = None
    history_days: int = 0
    notes: List[str] = field(default_factory=list)

    @property
    def total(self) -> float:
        return float(sum(p.predicted for p in self.points))

    def demand_until(self, horizon_date: date) -> float:
        """Cumulative predicted demand up to and including horizon_date."""
        return float(sum(p.predicted for p in self.points if p.target_date <= horizon_date))

    def as_dict(self) -> dict:
        return {
            "backend": self.backend,
            "model_version": self.model_version,
            "history_days": self.history_days,
            "mae": None if self.mae is None else round(self.mae, 3),
            "mape": None if self.mape is None else round(self.mape, 2),
            "smape": None if self.smape is None else round(self.smape, 2),
            "total": round(self.total, 2),
            "notes": self.notes,
            "points": [p.as_dict() for p in self.points],
        }


# ---------------------------------------------------------------- utilities

def to_series(history: Sequence[Tuple[date, float]]
              ) -> Tuple[List[date], np.ndarray]:
    """Sort, de duplicate and gap fill a history into a daily series.

    Missing days are real information: a day with no sales row is a day with
    zero sales, not a day to be skipped. Skipping them would shift every lag.
    """
    if not history:
        return [], np.asarray([], dtype=float)

    merged: Dict[date, float] = {}
    for day, value in history:
        if day is None:
            continue
        merged[day] = merged.get(day, 0.0) + float(value or 0.0)

    start, end = min(merged), max(merged)
    days: List[date] = []
    values: List[float] = []
    cursor = start
    while cursor <= end:
        days.append(cursor)
        values.append(float(merged.get(cursor, 0.0)))
        cursor += timedelta(days=1)
    return days, np.asarray(values, dtype=float)


def _error_metrics(actual: np.ndarray, predicted: np.ndarray) -> Dict[str, Optional[float]]:
    if actual.size == 0:
        return {"mae": None, "mape": None, "smape": None}
    errors = np.abs(actual - predicted)
    mae = float(np.mean(errors))

    # MAPE is undefined at zero demand, which is common for daily retail.
    # It is reported only over the non zero actuals, and sMAPE alongside it.
    nonzero = actual > 1e-9
    mape = (
        float(np.mean(errors[nonzero] / actual[nonzero]) * 100.0)
        if nonzero.any() else None
    )
    denominator = (np.abs(actual) + np.abs(predicted)) / 2.0
    valid = denominator > 1e-9
    smape = (
        float(np.mean(errors[valid] / denominator[valid]) * 100.0) if valid.any() else None
    )
    return {"mae": mae, "mape": mape, "smape": smape}


def _weekday_profile(days: Sequence[date], values: np.ndarray) -> Dict[int, float]:
    """Mean demand per weekday, falling back to the overall mean."""
    overall = float(values.mean()) if values.size else 0.0
    buckets: Dict[int, List[float]] = {}
    for day, value in zip(days, values):
        buckets.setdefault(day.weekday(), []).append(float(value))
    return {
        weekday: (float(np.mean(bucket)) if bucket else overall)
        for weekday, bucket in buckets.items()
    }


# ------------------------------------------------------------ naive backend

def _forecast_naive(days: List[date], values: np.ndarray, horizon: int) -> ForecastResult:
    if values.size == 0:
        today = date.today()
        return ForecastResult(
            points=[
                ForecastPoint(today + timedelta(days=i + 1), 0.0, 0.0, 0.0)
                for i in range(horizon)
            ],
            backend="naive",
            history_days=0,
            notes=["No sales history yet, so demand is assumed to be zero."],
        )

    profile = _weekday_profile(days, values)
    overall = float(values.mean())

    # Backtest: predict each day from the profile of the days before it.
    predictions, actuals = [], []
    for index in range(max(1, len(values) - 28), len(values)):
        past_profile = _weekday_profile(days[:index], values[:index])
        predictions.append(past_profile.get(days[index].weekday(), float(values[:index].mean())))
        actuals.append(values[index])
    metrics = _error_metrics(np.asarray(actuals), np.asarray(predictions))

    residual_std = float(np.std(np.asarray(actuals) - np.asarray(predictions))) if actuals else 0.0
    last_day = days[-1]
    points = []
    for step in range(1, horizon + 1):
        target = last_day + timedelta(days=step)
        mean = max(0.0, profile.get(target.weekday(), overall))
        margin = _Z80 * residual_std
        points.append(ForecastPoint(target, mean, max(0.0, mean - margin), mean + margin))

    return ForecastResult(
        points=points, backend="naive", history_days=len(values),
        notes=["Seasonal naive by weekday: too little history for a learned model."],
        **metrics,
    )


# ------------------------------------------------------------ ridge backend

def _design_row(window: np.ndarray, target: date, position: float) -> List[float]:
    """Features for one day, built only from days strictly before it."""
    lag1 = float(window[-1])
    lag7 = float(window[-7]) if window.size >= 7 else lag1
    lag14 = float(window[-14]) if window.size >= 14 else lag7
    roll7 = float(window[-7:].mean())
    roll28 = float(window[-28:].mean())
    roll7_std = float(window[-7:].std())
    weekday = target.weekday()
    row = [
        lag1, lag7, lag14, roll7, roll28, roll7_std, position,
        1.0 if weekday >= 5 else 0.0,
        float(np.sin(2 * np.pi * weekday / 7)),
        float(np.cos(2 * np.pi * weekday / 7)),
        float(np.sin(2 * np.pi * target.day / 30.4)),
        float(np.cos(2 * np.pi * target.day / 30.4)),
    ]
    row.extend(1.0 if weekday == d else 0.0 for d in range(6))
    return row


def _build_matrix(days: List[date], values: np.ndarray
                  ) -> Tuple[np.ndarray, np.ndarray]:
    rows, targets = [], []
    span = max(1, len(values) - MAX_LAG)
    for index in range(MAX_LAG, len(values)):
        rows.append(_design_row(values[:index], days[index], (index - MAX_LAG) / span))
        targets.append(values[index])
    return np.asarray(rows, dtype=float), np.asarray(targets, dtype=float)


RIDGE_ALPHA = 1.0


class _NumpyRidge:
    """Standardise, then ridge, in closed form.

    This is the same model as the scikit-learn pipeline below, written in
    numpy alone. scikit-learn drags in scipy, and the two unzip to 126 MB,
    which does not fit beside everything else in a serverless function with
    a 250 MB budget. Both steps have a closed form, so the arithmetic here
    is not an approximation of the pipeline, it is the same arithmetic:

      * StandardScaler subtracts the column mean and divides by the column
        standard deviation, population flavour, leaving a constant column
        alone rather than dividing by zero.
      * Ridge with fit_intercept minimises ``|y - Xw|^2 + alpha * |w|^2``,
        which is the normal equation ``(X'X + alpha I) w = X'y`` on centred
        data, with the intercept falling out as the mean of y.

    test_forecasting_ridge_parity asserts the coefficients and predictions
    match scikit-learn wherever scikit-learn is installed, so the two cannot
    drift apart unnoticed.
    """

    __slots__ = ("mean_", "scale_", "coef_", "intercept_")

    def __init__(self, matrix: np.ndarray, targets: np.ndarray,
                 alpha: float = RIDGE_ALPHA) -> None:
        matrix = np.asarray(matrix, dtype=float)
        targets = np.asarray(targets, dtype=float)

        self.mean_ = matrix.mean(axis=0)
        scale = matrix.std(axis=0)
        scale[scale < 1e-12] = 1.0
        self.scale_ = scale

        scaled = (matrix - self.mean_) / scale
        self.intercept_ = float(targets.mean())

        # Apple's Accelerate BLAS reports floating point flags left over from
        # earlier work on every matmul, so a perfectly ordinary fit prints
        # overflow and divide by zero warnings that describe nothing. The
        # same warnings come out of scikit-learn's own predict on this
        # machine. Silence them here and check the result instead, which is
        # the thing that actually matters.
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            gram = scaled.T @ scaled
            gram[np.diag_indices_from(gram)] += alpha
            moment = scaled.T @ (targets - self.intercept_)
            try:
                self.coef_ = np.linalg.solve(gram, moment)
            except np.linalg.LinAlgError:
                # alpha > 0 makes the gram matrix invertible, so this is
                # close to unreachable. The pseudo inverse keeps a pathological
                # product from taking the whole forecast down with it.
                self.coef_ = np.linalg.pinv(gram) @ moment

        if not np.isfinite(self.coef_).all():
            raise ValueError("ridge fit did not converge to finite coefficients")

    def predict(self, matrix: np.ndarray) -> np.ndarray:
        scaled = (np.asarray(matrix, dtype=float) - self.mean_) / self.scale_
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            return scaled @ self.coef_ + self.intercept_


def _fit_ridge(matrix: np.ndarray, targets: np.ndarray):
    """Fit the ridge model, preferring scikit-learn when it is installed."""
    try:
        from sklearn.linear_model import Ridge
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import StandardScaler
    except ImportError:
        return _NumpyRidge(matrix, targets, alpha=RIDGE_ALPHA)

    model = Pipeline([
        ("scale", StandardScaler()),
        ("ridge", Ridge(alpha=RIDGE_ALPHA, random_state=None)),
    ])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model.fit(matrix, targets)
    return model


# ------------------------------------------------- automatic model choice

def _mean_window(values: np.ndarray, window: int = 28) -> float:
    return float(values[-window:].mean()) if values.size else 0.0


def _baseline_predictions(days: List[date], values: np.ndarray,
                          position: int) -> Dict[str, float]:
    """What each simple baseline would predict for `position`, using only
    the values before it."""
    history = values[:position]
    if history.size == 0:
        return {"mean_28": 0.0, "seasonal_naive": 0.0}
    weekday_index = position - 7
    seasonal = (float(values[weekday_index]) if weekday_index >= 0
                else float(history.mean()))
    return {"mean_28": _mean_window(history), "seasonal_naive": seasonal}


def _forecast_from_baseline(name: str, days: List[date], values: np.ndarray,
                            horizon: int, errors: Dict[str, List[float]],
                            actuals: List[float], notes: List[str]
                            ) -> ForecastResult:
    """Dress a winning baseline up as a full result, honestly labelled."""
    predictions = []
    if name == "mean_28":
        level = _mean_window(values)
        predictions = [level] * horizon
    else:
        profile = _weekday_profile(days, values)
        overall = float(values.mean())
        predictions = [
            profile.get((days[-1] + timedelta(days=step)).weekday(), overall)
            for step in range(1, horizon + 1)
        ]

    residual_std = (
        float(np.std(np.asarray(actuals) - np.asarray(errors[name + "_raw"])))
        if errors.get(name + "_raw") else float(values.std())
    )
    metrics = _error_metrics(
        np.asarray(actuals), np.asarray(errors.get(name + "_raw", []))
    ) if errors.get(name + "_raw") else {"mae": None, "mape": None, "smape": None}

    points = []
    for step, mean in enumerate(predictions, start=1):
        mean = max(0.0, float(mean))
        margin = _Z80 * _INTERVAL_SCALE * residual_std * float(step ** _STEP_GROWTH)
        points.append(ForecastPoint(
            days[-1] + timedelta(days=step), mean,
            max(0.0, mean - margin), mean + margin,
        ))

    return ForecastResult(
        points=points, backend=name, history_days=len(values),
        notes=notes, **metrics,
    )


def _forecast_ridge(days: List[date], values: np.ndarray, horizon: int) -> ForecastResult:
    matrix, targets = _build_matrix(days, values)
    if matrix.shape[0] < 7:
        return _forecast_naive(days, values, horizon)

    # Rolling origin backtest: train on the past, score the next unseen day,
    # then widen the window. No future value ever reaches a training set.
    folds = min(14, max(3, matrix.shape[0] // 4))
    split = matrix.shape[0] - folds
    predictions, actuals = [], []
    baseline_predictions: Dict[str, List[float]] = {"mean_28": [], "seasonal_naive": []}
    if split >= 7:
        for offset in range(folds):
            cut = split + offset
            fold_model = _fit_ridge(matrix[:cut], targets[:cut])
            predictions.append(max(0.0, float(fold_model.predict(matrix[cut:cut + 1])[0])))
            actuals.append(float(targets[cut]))
            # The same fold, scored by the simple baselines, so the
            # comparison is like for like.
            position = cut + MAX_LAG
            for name, value in _baseline_predictions(days, values, position).items():
                baseline_predictions[name].append(max(0.0, value))
    metrics = _error_metrics(np.asarray(actuals), np.asarray(predictions))

    # Pick the model by measured error, not by preference. On lumpy demand
    # a 28 day mean genuinely beats a learned model, because the spikes are
    # noise and chasing them makes the forecast worse. Whichever wins the
    # backtest is what the shop sees, and it is named in the response.
    if actuals:
        ridge_mae = float(np.mean(np.abs(np.asarray(actuals) - np.asarray(predictions))))
        for name, preds in baseline_predictions.items():
            if len(preds) != len(actuals):
                continue
            baseline_mae = float(np.mean(np.abs(np.asarray(actuals) - np.asarray(preds))))
            # A wide margin on purpose. The backtest scores one step ahead
            # while the forecast runs seven, so a baseline that edges ridge
            # at one step often loses badly at seven. Requiring it to win by
            # 15 percent was measured to help (mean MASE 0.833 to 0.814);
            # switching on any win made things worse (0.896).
            if baseline_mae < ridge_mae * BASELINE_WIN_MARGIN:
                return _forecast_from_baseline(
                    name, days, values, horizon,
                    {name + "_raw": preds}, actuals,
                    [
                        f"The {name.replace('_', ' ')} baseline beat ridge in "
                        f"backtesting on this product "
                        f"({baseline_mae:.2f} against {ridge_mae:.2f} mean absolute "
                        f"error), so it is used instead."
                    ],
                )

    residual_std = (
        float(np.std(np.asarray(actuals) - np.asarray(predictions)))
        if actuals else float(values.std())
    )

    model = _fit_ridge(matrix, targets)

    # Recursive multi step: each prediction becomes the next step's lag.
    working = list(values)
    span = max(1, len(values) - MAX_LAG)
    points = []
    for step in range(1, horizon + 1):
        target_date = days[-1] + timedelta(days=step)
        position = (len(working) - MAX_LAG + step - 1) / span
        row = _design_row(np.asarray(working, dtype=float), target_date, position)
        mean = max(0.0, float(model.predict(np.asarray([row], dtype=float))[0]))
        # Uncertainty grows with the horizon because errors compound.
        margin = (_Z80 * _INTERVAL_SCALE * residual_std
                  * float(step ** _STEP_GROWTH))
        points.append(ForecastPoint(target_date, mean, max(0.0, mean - margin), mean + margin))
        working.append(mean)

    return ForecastResult(
        points=points, backend="ridge", history_days=len(values),
        notes=[f"Ridge regression on {matrix.shape[1]} lag and calendar features."],
        **metrics,
    )


# --------------------------------------------------- optional heavy backends

def _forecast_prophet(days: List[date], values: np.ndarray, horizon: int
                      ) -> Optional[ForecastResult]:
    try:
        import pandas as pd
        from prophet import Prophet
    except Exception:
        return None
    try:
        frame = pd.DataFrame({"ds": pd.to_datetime(days), "y": values})
        model = Prophet(
            weekly_seasonality=True, yearly_seasonality=len(values) > 540,
            daily_seasonality=False, interval_width=0.8,
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model.fit(frame)
        future = model.make_future_dataframe(periods=horizon)
        forecast = model.predict(future).tail(horizon)
        points = [
            ForecastPoint(
                row.ds.date(), max(0.0, float(row.yhat)),
                max(0.0, float(row.yhat_lower)), max(0.0, float(row.yhat_upper)),
            )
            for row in forecast.itertuples()
        ]
        fitted = model.predict(frame)["yhat"].to_numpy()
        metrics = _error_metrics(values, np.clip(fitted, 0, None))
        return ForecastResult(
            points=points, backend="prophet", history_days=len(values),
            notes=["Prophet additive model. In sample error, not a rolling backtest."],
            **metrics,
        )
    except Exception as exc:  # pragma: no cover - depends on optional package
        logger.warning("Prophet backend failed, falling back to ridge: %s", exc)
        return None


def _forecast_lstm(days: List[date], values: np.ndarray, horizon: int
                   ) -> Optional[ForecastResult]:
    try:
        import tensorflow as tf
    except Exception:
        return None
    if len(values) < LSTM_MIN_DAYS:
        return None
    try:  # pragma: no cover - depends on optional package
        lookback = 28
        scale = float(values.max()) or 1.0
        scaled = values / scale
        windows = np.asarray([scaled[i:i + lookback] for i in range(len(scaled) - lookback)])
        answers = np.asarray([scaled[i + lookback] for i in range(len(scaled) - lookback)])
        windows = windows.reshape((windows.shape[0], lookback, 1))

        split = int(len(windows) * 0.8)
        tf.random.set_seed(42)
        model = tf.keras.Sequential([
            tf.keras.layers.Input(shape=(lookback, 1)),
            tf.keras.layers.LSTM(32),
            tf.keras.layers.Dense(1),
        ])
        model.compile(optimizer="adam", loss="mse")
        model.fit(windows[:split], answers[:split], epochs=40, batch_size=16, verbose=0)

        validated = model.predict(windows[split:], verbose=0).flatten() * scale
        metrics = _error_metrics(answers[split:] * scale, np.clip(validated, 0, None))
        residual_std = float(np.std(answers[split:] * scale - validated)) if split < len(windows) else 0.0

        working = list(scaled)
        points = []
        for step in range(1, horizon + 1):
            window = np.asarray(working[-lookback:]).reshape((1, lookback, 1))
            next_scaled = float(model.predict(window, verbose=0)[0][0])
            working.append(next_scaled)
            mean = max(0.0, next_scaled * scale)
            margin = (_Z80 * _INTERVAL_SCALE * residual_std
                      * float(step ** _STEP_GROWTH))
            points.append(ForecastPoint(
                days[-1] + timedelta(days=step), mean, max(0.0, mean - margin), mean + margin
            ))
        return ForecastResult(
            points=points, backend="lstm", history_days=len(values),
            notes=["Single layer LSTM on a 28 day lookback window."], **metrics,
        )
    except Exception as exc:
        logger.warning("LSTM backend failed, falling back to ridge: %s", exc)
        return None


def _better_of(chosen: ForecastResult,
               challenger: Optional[ForecastResult]) -> ForecastResult:
    """Keep the heavier model only when it measurably earns its place."""
    if challenger is None or challenger.mae is None or chosen.mae is None:
        return chosen
    if challenger.mae < chosen.mae * LSTM_WIN_MARGIN:
        challenger.notes.append(
            f"Chosen over {chosen.backend} on measured error: "
            f"{challenger.mae:.2f} against {chosen.mae:.2f} mean absolute "
            f"error on held out days."
        )
        return challenger
    chosen.notes.append(
        f"The {challenger.backend} backend was tried and did not beat "
        f"{chosen.backend} ({challenger.mae:.2f} against {chosen.mae:.2f} "
        f"mean absolute error), so it was not used."
    )
    return chosen


# -------------------------------------------------------------- entry point

def forecast_demand(history: Sequence[Tuple[date, float]],
                    horizon: Optional[int] = None,
                    backend: Optional[str] = None) -> ForecastResult:
    """Forecast the next `horizon` days of demand for one product."""
    horizon = horizon or settings.forecast_horizon_days
    requested = (backend or settings.forecast_backend or "auto").lower()
    days, values = to_series(history)

    if values.size < settings.forecast_min_history_days or requested == "naive":
        result = _forecast_naive(days, values, horizon)
        if values.size and values.size < settings.forecast_min_history_days:
            result.notes.append(
                f"Only {values.size} days of history. A learned model starts at "
                f"{settings.forecast_min_history_days} days."
            )
        return result

    if requested == "lstm" and values.size >= LSTM_MIN_DAYS:
        result = _forecast_lstm(days, values, horizon)
        if result is not None:
            return result
        logger.info("LSTM unavailable, using ridge instead.")

    if requested == "prophet":
        result = _forecast_prophet(days, values, horizon)
        if result is not None:
            return result
        logger.info("Prophet unavailable, using ridge instead.")

    if values.size >= RIDGE_MIN_DAYS:
        result = _forecast_ridge(days, values, horizon)
        # Auto mode does not assume the heaviest model is the best one.
        # Installing TensorFlow used to switch every product to the LSTM
        # sight unseen, and on steady weekly demand that was worse than
        # ridge and worse than a seasonal naive. Now it has to win.
        if requested == "auto" and values.size >= LSTM_MIN_DAYS:
            result = _better_of(result, _forecast_lstm(days, values, horizon))
        return result

    result = _forecast_naive(days, values, horizon)
    result.notes.append(
        f"Ridge needs {RIDGE_MIN_DAYS} days of history, found {values.size}."
    )
    return result


def available_backends() -> Dict[str, bool]:
    def installed(name: str) -> bool:
        try:
            __import__(name)
            return True
        except Exception:
            return False

    return {
        "naive": True,
        # Ridge no longer depends on scikit-learn being installed: without it
        # the identical model is fitted in numpy, so the answer is always yes.
        "ridge": True,
        "prophet": installed("prophet"),
        "lstm": installed("tensorflow"),
    }
